"""Add native transitions and titles by cloning them from a template timeline.

Importing FCP7 or FCPXML turns most DaVinci transitions into a generic one.
Cloning from a ``.drt`` the user exported keeps the real ones (Push, Camera
Shake, Additive Dissolve...) and titles with their font and style.

Frame numbers are relative to the start of the timeline (``Drt.origin``).
"""

from __future__ import annotations

from .drt import Drt, DrtError, Item, ItemKind, Track
from .titles import set_title

__all__ = ["Template", "add_title", "add_transition"]


class Template:
    """The transitions and titles found in a template timeline, by name."""

    def __init__(self, drt: Drt) -> None:
        self.drt = drt
        self._transitions: dict[str, Item] = {}
        self._titles: dict[str, Item] = {}
        for track in drt.video_tracks:
            for item in track:
                if item.kind == ItemKind.TRANSITION:
                    self._transitions.setdefault(item.name or item.pretty_type or "", item)
                elif item.kind == ItemKind.TITLE:
                    self._titles.setdefault(item.name or "", item)

    @classmethod
    def read(cls, path) -> Template:
        return cls(Drt.read(path))

    @property
    def transitions(self) -> list[str]:
        """Names as DaVinci shows them, for example ``Camera Shake``."""
        return list(self._transitions)

    @property
    def titles(self) -> list[str]:
        return list(self._titles)

    def transition(self, name: str) -> Item:
        """Find a transition by the name DaVinci shows or by its internal type.

        The shown name depends on the language of DaVinci (``Empujar`` or
        ``Push``); the internal type (``Push``) does not.
        """
        wanted = name.lower()
        for item in self._transitions.values():
            if wanted in ((item.name or "").lower(), (item.pretty_type or "").lower()):
                return item
        raise DrtError(f"the template has no transition called {name!r}; it has {self.transitions}")

    def title(self, name: str | None = None) -> Item:
        if name is None and len(self._titles) == 1:
            return next(iter(self._titles.values()))
        if name is None:
            raise DrtError(f"several titles in the template, choose one of {self.titles}")
        return _find(self._titles, name, "title")


def _find(items: dict[str, Item], name: str, what: str) -> Item:
    if name in items:
        return items[name]
    lowered = {key.lower(): value for key, value in items.items()}
    if name.lower() in lowered:
        return lowered[name.lower()]
    raise DrtError(f"the template has no {what} called {name!r}; it has {list(items)}")


def add_transition(
    drt: Drt,
    template: Template,
    name: str,
    cut: int,
    *,
    duration: int = 30,
    centered: bool = True,
    track: str = "V1",
) -> Item:
    """Put a transition at a cut.

    ``cut`` is the frame where one clip ends and the next begins. Centered
    (the default) the transition spans ``cut - duration/2`` to ``cut +
    duration/2``; otherwise it starts at the cut, as an outro fade does.
    """
    if duration < 1:
        raise DrtError("a transition lasts at least one frame")
    origin = _origin(drt)
    start = origin + cut - (duration // 2 if centered else 0)
    return _track(drt, track).add_copy_of(template.transition(name), start=start, duration=duration)


def add_title(
    drt: Drt,
    template: Template,
    text: str,
    start: int,
    duration: int,
    *,
    style: str | None = None,
    track: str = "V2",
) -> Item:
    """Put a title with new text, starting at ``start`` and lasting ``duration`` frames."""
    origin = _origin(drt)
    item = _track(drt, track).add_copy_of(
        template.title(style), start=origin + start, duration=duration
    )
    set_title(item, text=text, duration=duration)
    return item


def _origin(drt: Drt) -> int:
    origin = drt.origin
    if origin is None:
        raise DrtError("the timeline has no video clip to anchor the frames to")
    return origin


def _track(drt: Drt, label: str) -> Track:
    for track in drt.tracks:
        if track.label == label:
            return track
    raise DrtError(f"the timeline has no track {label}; it has {[t.label for t in drt.tracks]}")
