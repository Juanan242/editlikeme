"""Build an edited timeline from a raw one, a style and a plan.

``build_edit`` applies a :class:`~editlikeme.plan.Plan` to the raw timeline:
it cuts ranges with ripple (``ripple.py``), puts in transitions, titles,
overlays and the outro cloned from the style's ``template.drt`` (``native.py``),
and collects the markers. Times in the plan are seconds in the raw timeline;
they are moved to where they end up after the cuts.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .drt import Drt, DrtError, Item, ItemKind, Track
from .markers import write_edl
from .native import Template, add_title, add_transition
from .plan import Plan, PlanError
from .ripple import ripple_cut

__all__ = ["EditResult", "build_edit", "write_edit"]

DEFAULT_TRANSITION_FRAMES = 30


@dataclass
class EditResult:
    drt: Drt
    fps: int
    markers: list[tuple[int, str, str]] = field(default_factory=list)  # frame, note, kind
    warnings: list[str] = field(default_factory=list)
    summary: dict[str, int] = field(default_factory=dict)


def build_edit(
    raw: Drt,
    plan: Plan,
    style_dir: str | Path,
    *,
    fps: float | None = None,
    duration: float | None = None,
) -> EditResult:
    """Apply ``plan`` to ``raw`` (which is changed). ``duration`` is the raw length in seconds."""
    style_dir = Path(style_dir)
    style = _read_style(style_dir)
    template = Template.read(style_dir / style["template"])
    rate = _fps(fps, style)
    origin = raw.origin
    if origin is None:
        raise PlanError("the raw timeline has no video clips")
    length = max(i.end for t in raw.tracks for i in t if i.end is not None) - origin
    if duration is not None and abs(duration * rate - length) > rate:
        raise PlanError(
            f"the raw timeline lasts {length / rate:.1f} s but the analysis covers "
            f"{duration:.1f} s; are they from the same footage?"
        )
    result = EditResult(raw, rate)

    def frames(seconds: float, what: str) -> int:
        value = round(seconds * rate)
        if value > length:
            raise PlanError(f"{what} is at {seconds} s, after the end of the timeline")
        return value

    cuts = [(frames(a, "a removed range"), frames(b, "a removed range")) for a, b in plan.remove]
    mutes = [(frames(a, "a muted range"), frames(b, "a muted range")) for a, b in plan.mute]

    def moved(frame: int) -> int:
        """Where a frame of the raw timeline is after the cuts."""
        return frame - sum(min(frame, end) - start for start, end in cuts if frame > start)

    try:
        ripple_cut(raw, cuts, mutes=mutes, mute_track=plan.mute_track)
    except DrtError as error:
        raise PlanError(str(error)) from error
    new_length = moved(length)
    result.summary["removed"] = len(cuts)
    result.summary["muted"] = len(mutes)

    try:
        for entry in plan.transitions:
            _transition(
                result,
                raw,
                template,
                style,
                entry,
                moved(frames(entry["at"], "a transition")),
                origin,
            )
        for entry in plan.titles:
            _title(raw, template, style, entry, moved(frames(entry["start"], "a title")), rate)
            result.summary["titles"] = result.summary.get("titles", 0) + 1
        for entry in plan.overlays:
            _overlay(
                raw,
                template,
                style,
                entry,
                moved(frames(entry["start"], "an overlay")),
                rate,
                origin,
            )
            result.summary["overlays"] = result.summary.get("overlays", 0) + 1
        if plan.outro is not None:
            _outro(result, raw, template, style, plan.outro.transition, origin)
    except DrtError as error:
        raise PlanError(str(error)) from error

    for name in raw.adopt_media(template.drt):
        result.warnings.append(f"{name!r} will show as offline: its media is not listed")
    for track in raw.video_tracks:
        for item in track:
            if item.kind == ItemKind.VIDEO_CLIP and item.duration < rate // 10:
                at = (item.start - origin) / rate
                result.warnings.append(
                    f"a clip of only {item.duration} frame(s) is left at {at:.2f} s "
                    f"on {track.label}; check the cuts next to it"
                )

    for marker in plan.markers:
        frame = moved(frames(marker.time, "a marker"))
        result.markers.append((origin + min(frame, new_length), marker.note, marker.kind))
    result.summary["transitions"] = len(plan.transitions)
    result.summary["markers"] = len(plan.markers)
    return result


def write_edit(result: EditResult, directory: str | Path, *, overwrite: bool = False) -> list[Path]:
    """Write ``edited.drt`` and, if there are markers, ``markers.edl``."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    written = [result.drt.save(directory / "edited.drt", overwrite=overwrite)]
    if result.markers:
        edl = directory / "markers.edl"
        if edl.exists() and not overwrite:
            raise FileExistsError(f"{edl} already exists")
        written.append(write_edl(result.markers, result.fps, edl))
    return written


def _read_style(directory: Path) -> dict:
    path = directory / "style.json"
    try:
        style = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise PlanError(f"{path} does not exist; run `editlikeme learn` first") from error
    except json.JSONDecodeError as error:
        raise PlanError(f"{path} is not valid JSON: {error}") from error
    if style.get("format") != 1 or "template" not in style:
        raise PlanError(f"{path} is not a style this version understands")
    return style


def _fps(given: float | None, style: dict) -> int:
    learned = (style.get("learned_from", {}).get("fps") or {}).get("value")
    value = given or learned
    if not value:
        raise PlanError("the frame rate is unknown; pass --fps")
    if abs(value - round(value)) > 0.01:
        raise PlanError(f"{value} fps is not supported yet; only whole frame rates are")
    return round(value)


def _named(entries: list[dict], name: str, *keys: str) -> dict | None:
    wanted = name.lower()
    for entry in entries:
        if wanted in (str(entry.get(key, "")).lower() for key in keys):
            return entry
    return None


def _transition(result, raw, template, style, entry, cut, origin) -> None:
    name = entry["name"]
    learned = _named(style["transitions"], name, "name", "type")
    frames = DEFAULT_TRANSITION_FRAMES
    centered = True
    if learned:
        frames = learned["duration_frames"]["typical"]
        centered = learned["placement"] != "starts_at_cut"
    if "duration" in entry:
        frames = max(1, round(entry["duration"] * result.fps))
    try:
        item = add_transition(raw, template, name, cut, duration=frames, centered=centered)
    except DrtError as error:
        raise PlanError(str(error)) from error
    if entry.get("sound", True):
        _transition_sound(result, raw, template, style, item)


def _transition_sound(result, raw, template, style, transition: Item) -> None:
    for sound in style["transition_sounds"]:
        if transition.name not in sound["with_transitions"]:
            continue
        source = _template_item(template, sound["track"], sound["name"])
        if source is None:
            result.warnings.append(f"no sound added at a {transition.name}: it is not in the style")
            return
        start = transition.start + sound["offset_from_transition_start"]
        length = sound["duration_frames"]["typical"]
        target = _ensure_track(raw, template, sound["track"])
        if _occupied(target, start, length):
            # The raw footage may use that track: take the next free one, or add one.
            higher = [t for t in raw.audio_tracks if t.index > target.index]
            free = next((t for t in higher if not _occupied(t, start, length)), None)
            target = free or raw.add_track("audio", _track_name(template, sound["track"]))
        target.add_copy_of(source, start=start, duration=length)
        result.summary["sounds"] = result.summary.get("sounds", 0) + 1
        return


def _track_name(template: Template, label: str) -> str:
    track = next((t for t in template.drt.tracks if t.label == label), None)
    return "" if track is None else track.element.findtext("UserDefinedName") or ""


def _ensure_track(raw: Drt, template: Template, label: str) -> Track:
    """The track ``label`` (``V2``, ``A3``) of the timeline, adding it if it is not there."""
    kind = "video" if label.startswith("V") else "audio"
    tracks = raw.video_tracks if kind == "video" else raw.audio_tracks
    wanted = int(label[1:])
    while len(tracks) < wanted:
        raw.add_track(kind, _track_name(template, f"{label[0]}{len(tracks) + 1}"))
        tracks = raw.video_tracks if kind == "video" else raw.audio_tracks
    return tracks[wanted - 1]


def _occupied(track: Track, start: int, length: int) -> bool:
    """Whether a clip or title already uses some of these frames of a track.

    DaVinci drops an item that lands on top of another, without saying so.
    """
    return any(
        item.kind != ItemKind.TRANSITION and item.start < start + length and item.end > start
        for item in track
    )


def _require_free(track: Track, start: int, length: int, what: str) -> None:
    if _occupied(track, start, length):
        raise PlanError(f"{what} would land on top of another item on track {track.label}")


def _template_item(template: Template, label: str, name: str) -> Item | None:
    for track in template.drt.tracks:
        if track.label == label:
            return next((i for i in track if i.name == name), None)
    return None


def _title(raw, template, style, entry, start, rate) -> None:
    learned = (
        _named(style["titles"], entry.get("style", ""), "name") if entry.get("style") else None
    )
    learned = learned or (style["titles"][0] if style["titles"] else None)
    if learned is None:
        raise PlanError("the style has no title to copy; learn from a timeline that has one")
    length = max(1, round(entry["duration"] * rate))
    target = _ensure_track(raw, template, learned["track"])
    _require_free(target, raw.origin + start, length, f"the title {entry['text']!r}")
    add_title(
        raw,
        template,
        str(entry["text"]),
        start,
        length,
        style=learned["name"],
        track=learned["track"],
    )


def _overlay(raw, template, style, entry, start, rate, origin) -> None:
    learned = _named(style["overlays"], entry["name"], "name")
    if learned is None:
        known = [o["name"] for o in style["overlays"]]
        raise PlanError(f"the style has no overlay called {entry['name']!r}; it has {known}")
    source = _template_item(template, learned["track"], learned["name"])
    if source is None:
        raise PlanError(f"the overlay {entry['name']!r} is not in the style template")
    target = _ensure_track(raw, template, learned["track"])
    seconds = entry.get("duration")
    length = round(seconds * rate) if seconds else learned["duration_frames"]["typical"]
    _require_free(target, origin + start, max(1, length), f"the overlay {entry['name']!r}")
    target.add_copy_of(source, start=origin + start, duration=max(1, length))


def _outro(result, raw, template, style, transition: str | None, origin: int) -> None:
    outro = style.get("outro")
    if not outro:
        raise PlanError("the style has no outro; learn from a timeline that ends with one")
    template_origin = template.drt.origin
    first = template_origin + outro["start_frame"]
    main_label = next(
        (
            t.label
            for t in template.drt.video_tracks
            if any(i.name == outro["name"] and i.start == first for i in t)
        ),
        None,
    )
    main = next((t for t in raw.video_tracks if t.label == main_label), None)
    if main is None:
        raise PlanError("the raw timeline has no track for the outro")
    end = max((i.end for i in main if i.kind == ItemKind.VIDEO_CLIP), default=origin)
    for track in template.drt.tracks:
        target = next((t for t in raw.tracks if t.label == track.label), None)
        for item in track:
            if item.kind not in (ItemKind.VIDEO_CLIP, ItemKind.AUDIO_CLIP) or item.start < first:
                continue
            if target is None:
                result.warnings.append(f"track {track.label} is missing; part of the outro skipped")
                break
            start = end + (item.start - first)
            if _occupied(target, start, item.duration):
                result.warnings.append(
                    f"track {track.label} is taken after the end; part of the outro skipped"
                )
                break
            target.add_copy_of(item, start=start, duration=item.duration)
    result.summary["outro"] = 1
    if transition:
        learned = _named(style["transitions"], transition, "name", "type")
        frames = learned["duration_frames"]["typical"] if learned else DEFAULT_TRANSITION_FRAMES
        centered = bool(learned) and learned["placement"] != "starts_at_cut"
        add_transition(raw, template, transition, end - origin, duration=frames, centered=centered)
