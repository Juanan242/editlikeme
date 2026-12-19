"""Cut ranges of time out of a timeline, with ripple, on every track.

Frame numbers given to :func:`ripple_cut` are relative to the start of the
timeline (``Drt.origin``) and refer to the timeline *before* any cut. That is
how a person reads them in DaVinci Resolve.

What happens to an item that meets a cut:

* clips on the tracks listed in ``split_tracks`` are split in two when the cut
  is in their middle, and trimmed when it only touches one side;
* titles, and anything on the other tracks (overlays, sounds), are shortened
  instead of split;
* an item completely inside a cut is removed;
* a transition that touches a cut is removed, because half a transition has
  nothing to join;
* everything that comes later moves left, so no gap is left.

A *mute* range takes time out of one audio track only and moves nothing, so the
rest of the timeline stays in sync with it.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from .drt import Drt, DrtError, Item, ItemKind, Track

__all__ = ["ripple_cut"]

Range = tuple[int, int]


def ripple_cut(
    drt: Drt,
    ripples: Iterable[Range] = (),
    *,
    mutes: Iterable[Range] = (),
    mute_track: str | None = None,
    split_tracks: Sequence[str] | None = None,
) -> None:
    """Cut ``ripples`` out of every track and silence ``mutes`` on ``mute_track``.

    ``ripples`` and ``mutes`` are ``(start, end)`` pairs in timeline frames,
    relative to the start of the timeline; ``end`` is not included. Overlapping
    ranges are joined. ``mute_track`` is a label such as ``"A2"``.
    ``split_tracks`` lists the labels of the tracks whose clips are split at a
    cut; by default ``V1`` and every audio track.
    """
    origin = drt.origin
    if origin is None:
        raise DrtError("the timeline has no video clip, so there is nothing to cut")
    ripple_ranges = _normalise(ripples, origin)
    mute_ranges = _normalise(mutes, origin)
    tracks = drt.tracks
    labels = [track.label for track in tracks]
    if mute_ranges:
        if mute_track not in labels:
            raise DrtError(f"mute_track must be one of {labels}, not {mute_track!r}")
        if not mute_track.startswith("A"):
            raise DrtError("only an audio track can be muted")
    split = (
        set(split_tracks)
        if split_tracks is not None
        else {"V1"} | {t.label for t in drt.audio_tracks}
    )
    unknown = split - set(labels)
    if unknown:
        raise DrtError(f"unknown tracks in split_tracks: {sorted(unknown)}")

    for track in tracks:
        if track.label == mute_track:
            for start, end in reversed(mute_ranges):
                _cut_track(track, start, end, ripple=False, split=True)
        for start, end in reversed(ripple_ranges):
            _cut_track(track, start, end, ripple=True, split=track.label in split)
        track.sort()


def _normalise(ranges: Iterable[Range], origin: int) -> list[Range]:
    found = []
    for start, end in ranges:
        if start < 0 or end <= start:
            raise DrtError(f"not a valid range: ({start}, {end})")
        found.append((start + origin, end + origin))
    found.sort()
    joined: list[Range] = []
    for start, end in found:
        if joined and start <= joined[-1][1]:
            joined[-1] = (joined[-1][0], max(end, joined[-1][1]))
        else:
            joined.append((start, end))
    return joined


def _cut_track(track: Track, a: int, b: int, *, ripple: bool, split: bool) -> None:
    length = b - a
    for item in track.items:
        start, end = item.start, item.end
        if start is None or end is None or end <= a:
            continue
        if start >= b:
            if ripple:
                item.start = start - length
            continue
        if item.kind == ItemKind.TRANSITION:
            track.remove(item)
        elif start < a and end > b:
            if split and item.kind != ItemKind.TITLE:
                after = track.duplicate(item)
                item.duration = a - start
                _trim_head(after, b - start, new_start=a if ripple else b, remaining=end - b)
            else:
                item.duration = (end - start) - length if ripple else end - start
        elif start < a:
            item.duration = a - start
        elif end <= b:
            track.remove(item)
        else:
            _trim_head(item, b - start, new_start=a if ripple else b, remaining=end - b)


def _trim_head(item: Item, skipped: int, *, new_start: int, remaining: int) -> None:
    """Drop the first ``skipped`` frames of an item, put it at ``new_start``."""
    if item.element.find("In") is not None:
        item.source_in = (item.source_in or 0) + skipped
    item.start = new_start
    item.duration = remaining
