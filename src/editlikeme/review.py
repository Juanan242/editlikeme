"""Compare what ``edit`` produced with what the creator finally kept.

``review`` reads both timelines and lists what the creator changed: footage
removed or brought back, cuts moved, audio silenced, and transitions, titles,
overlays and sounds changed. Footage is compared by where it comes from in the
source files, so moving everything after a cut is not reported as a change.

Markers cannot be read from a ``.drt``. If ``markers.edl`` from ``edit`` is
given, each marker is checked for a change nearby instead.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path

from .drt import Drt, DrtError, Item, ItemKind, Track
from .style import EFFECTS_TRACK_SHARE
from .titles import get_title_text

__all__ = ["Change", "read_markers", "review", "write_review"]

FORMAT_VERSION = 1
REVIEW_NAME = "review.json"
TRIM_SECONDS = 1.5  # a removed or restored stretch shorter than this is a moved cut
IMPORTANT_SECONDS = 2.0
MATCH_SECONDS = 1.0  # two items this close in the footage are the same one
MIN_FRAMES = 3  # smaller differences are rounding
_EDL_TIME = re.compile(r"^\d+\s+\S+\s+V\s+C\s+(\d\d):(\d\d):(\d\d):(\d\d)\s")
_EDL_NAME = re.compile(r"\|M:(.*?)\s*\|D:")

Interval = tuple[int, int]


@dataclass
class Change:
    kind: str
    track: str
    at: float  # seconds from the start of the edited (or, if added, the final) timeline
    summary: str
    seconds: float = 0.0
    important: bool = False


def review(
    edited: Drt,
    final: Drt,
    *,
    fps: float | None = None,
    markers: list[tuple[int, str]] | None = None,
) -> dict:
    """Describe the changes from ``edited`` to ``final``. ``markers`` are ``(frame, note)``."""
    origin, final_origin = edited.origin, final.origin
    if origin is None or final_origin is None:
        raise DrtError("both timelines need video clips")
    rate = _rate(edited, fps)
    main, final_main = _main(edited), _main(final)
    changes: list[Change] = []

    removed, restored = _footage(main, final_main)
    removed_on_timeline = _on_timeline(main, removed)
    restored_on_timeline = _on_timeline(final_main, restored)
    changes += _footage_changes(removed_on_timeline, "removed", main.label, origin, rate)
    changes += _footage_changes(restored_on_timeline, "restored", main.label, final_origin, rate)

    for track in edited.audio_tracks:
        other = next((t for t in final.audio_tracks if t.label == track.label), None)
        if other is None:
            continue
        if _is_effects(edited, track):
            changes += _items_changes("sound", edited, final, track, other, main, final_main, rate)
            continue
        gone, back = _footage(track, other)
        silenced = _subtract(_on_timeline(track, gone), removed_on_timeline)
        unsilenced = _subtract(_on_timeline(other, back), restored_on_timeline)
        changes += _audio_changes(silenced, "silenced", track.label, origin, rate)
        changes += _audio_changes(unsilenced, "unsilenced", track.label, final_origin, rate)

    changes += _items_changes("transition", edited, final, main, final_main, main, final_main, rate)
    for label in sorted({t.label for t in edited.video_tracks + final.video_tracks} - {main.label}):
        track = next((t for t in edited.video_tracks if t.label == label), None)
        other = next((t for t in final.video_tracks if t.label == label), None)
        for what in ("title", "overlay"):
            changes += _items_changes(what, edited, final, track, other, main, final_main, rate)

    changes.sort(key=lambda c: (c.at, c.kind))
    result = {
        "format": FORMAT_VERSION,
        "fps": rate,
        "changes": [asdict(c) for c in changes],
        "summary": _summary(changes),
    }
    if markers is not None:
        result["markers"] = [
            {
                "at": round((frame - origin) / rate, 2),
                "note": note,
                "changed_nearby": any(
                    abs(c.at - (frame - origin) / rate) <= IMPORTANT_SECONDS for c in changes
                ),
            }
            for frame, note in markers
        ]
    return result


def read_markers(path: str | Path, fps: int) -> list[tuple[int, str]]:
    """``(timeline_frame, note)`` of a ``markers.edl`` written by ``edit``."""
    found: list[tuple[int, str]] = []
    frame = None
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if match := _EDL_TIME.match(line):
            hours, minutes, seconds, frames = map(int, match.groups())
            frame = ((hours * 60 + minutes) * 60 + seconds) * fps + frames
        elif frame is not None and (name := _EDL_NAME.search(line)):
            found.append((frame, name.group(1)))
            frame = None
    return found


def write_review(result: dict, directory: str | Path) -> Path:
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / REVIEW_NAME
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def _rate(drt: Drt, given: float | None) -> int:
    if given:
        return round(given)
    for track in drt.video_tracks:
        for item in track:
            if item.kind == ItemKind.VIDEO_CLIP and item.source_fps:
                return round(item.source_fps)
    raise DrtError("the frame rate is unknown; pass --fps")


def _main(drt: Drt) -> Track:
    return max(
        drt.video_tracks,
        key=lambda t: sum(i.duration or 0 for i in t if i.kind == ItemKind.VIDEO_CLIP),
    )


def _is_effects(drt: Drt, track: Track) -> bool:
    origin = drt.origin or 0
    span = max((i.end for t in drt.tracks for i in t), default=origin) - origin
    return span > 0 and sum(i.duration or 0 for i in track) / span < EFFECTS_TRACK_SHARE


def _media(item: Item) -> str:
    # The path first: the same file can be in the media pool twice, with two ids.
    return (item.media_path or "").lower() or item.media_ref or item.name or ""


def _clips(track: Track) -> list[Item]:
    return [i for i in track if i.kind in (ItemKind.VIDEO_CLIP, ItemKind.AUDIO_CLIP)]


def _used(track: Track) -> dict[str, list[Interval]]:
    """The stretches of each source file a track uses."""
    used: dict[str, list[Interval]] = {}
    for clip in _clips(track):
        start = clip.source_in or 0
        used.setdefault(_media(clip), []).append((start, start + clip.duration))
    return {media: _union(spans) for media, spans in used.items()}


def _footage(before: Track, after: Track) -> tuple[dict, dict]:
    """``(removed, restored)`` source stretches between two versions of a track."""
    old, new = _used(before), _used(after)
    removed = {m: _subtract(spans, new.get(m, [])) for m, spans in old.items()}
    restored = {m: _subtract(spans, old.get(m, [])) for m, spans in new.items()}
    return removed, restored


def _on_timeline(track: Track, source: dict[str, list[Interval]]) -> list[Interval]:
    """Where those source stretches are (or were) on a track."""
    found = []
    for clip in _clips(track):
        start = clip.source_in or 0
        for a, b in source.get(_media(clip), []):
            low, high = max(a, start), min(b, start + clip.duration)
            if high - low >= MIN_FRAMES:
                found.append((clip.start + low - start, clip.start + high - start))
    return _union(found)


def _union(spans: list[Interval]) -> list[Interval]:
    joined: list[Interval] = []
    for start, end in sorted(spans):
        if joined and start <= joined[-1][1]:
            joined[-1] = (joined[-1][0], max(end, joined[-1][1]))
        else:
            joined.append((start, end))
    return joined


def _subtract(spans: list[Interval], holes: list[Interval]) -> list[Interval]:
    result = []
    for start, end in spans:
        cursor = start
        for a, b in _union(holes):
            if b <= cursor or a >= end:
                continue
            if a - cursor >= MIN_FRAMES:
                result.append((cursor, a))
            cursor = max(cursor, b)
        if end - cursor >= MIN_FRAMES:
            result.append((cursor, end))
    return result


def _footage_changes(spans, what, label, origin, rate) -> list[Change]:
    changes = []
    for start, end in spans:
        seconds = (end - start) / rate
        at = round((start - origin) / rate, 2)
        if seconds < TRIM_SECONDS:
            verb = "earlier" if what == "removed" else "later"
            changes.append(
                Change(
                    "cut_moved",
                    label,
                    at,
                    f"Moved a cut at {_clock(at)}: {seconds:.1f} s {what} ({verb} ending)",
                    round(seconds, 2),
                )
            )
        else:
            changes.append(
                Change(
                    what,
                    label,
                    at,
                    f"{what.capitalize()} {seconds:.1f} s of footage at {_clock(at)}",
                    round(seconds, 2),
                    seconds >= IMPORTANT_SECONDS,
                )
            )
    return changes


def _audio_changes(spans, what, label, origin, rate) -> list[Change]:
    changes = []
    for start, end in spans:
        seconds, at = (end - start) / rate, round((start - origin) / rate, 2)
        changes.append(
            Change(
                what,
                label,
                at,
                f"{what.capitalize()} {seconds:.1f} s of {label} at {_clock(at)}",
                round(seconds, 2),
                seconds >= IMPORTANT_SECONDS,
            )
        )
    return changes


def _anchor(item: Item, main: Track) -> tuple[str, int]:
    """Where an item is, expressed as a moment of the footage under it."""
    moment = item.start + (item.duration // 2 if item.kind == ItemKind.TRANSITION else 0)
    clips = _clips(main)
    for clip in clips:
        if clip.start <= moment < clip.end:
            return _media(clip), (clip.source_in or 0) + moment - clip.start
    if clips:
        last = clips[-1]
        return _media(last), (last.source_in or 0) + moment - last.start
    return "", moment


def _pick(track: Track | None, what: str) -> list[Item]:
    if track is None:
        return []
    kinds = {
        "transition": (ItemKind.TRANSITION,),
        "title": (ItemKind.TITLE,),
        "overlay": (ItemKind.VIDEO_CLIP,),
        "sound": (ItemKind.AUDIO_CLIP,),
    }[what]
    return [i for i in track if i.kind in kinds]


def _text(item: Item) -> str:
    try:
        return get_title_text(item)
    except DrtError:
        return ""


def _label(item: Item, what: str) -> str:
    return f"{what} {_text(item)!r}" if what == "title" else f"{what} {item.name!r}"


def _items_changes(what, edited, final, track, other, main, final_main, rate) -> list[Change]:
    before, after = _pick(track, what), _pick(other, what)
    label = (track or other).label if (track or other) else ""
    origin, final_origin = edited.origin, final.origin
    changes: list[Change] = []
    left = list(after)
    reach = MATCH_SECONDS * rate
    for item in before:
        media, moment = _anchor(item, main)
        near = []
        for candidate in left:
            c_media, c_moment = _anchor(candidate, final_main)
            if c_media == media and abs(c_moment - moment) <= reach:
                near.append((abs(c_moment - moment), candidate))
        at = round((item.start - origin) / rate, 2)
        if not near:
            changes.append(
                Change(
                    f"{what}_removed",
                    label,
                    at,
                    f"Removed the {_label(item, what)} at {_clock(at)}",
                    important=True,
                )
            )
            continue
        match = min(near, key=lambda pair: pair[0])[1]
        left.remove(match)
        differences = []
        if item.name != match.name:
            differences.append(f"{item.name!r} became {match.name!r}")
        if what == "title" and _text(item) != _text(match):
            differences.append(f"text {_text(item)!r} became {_text(match)!r}")
        if abs(item.duration - match.duration) >= MIN_FRAMES:
            differences.append(
                f"length {item.duration / rate:.2f} s became {match.duration / rate:.2f} s"
            )
        if differences:
            changes.append(
                Change(
                    f"{what}_changed",
                    label,
                    at,
                    f"Changed the {what} at {_clock(at)}: {', '.join(differences)}",
                    important=item.name != match.name or what == "title",
                )
            )
    for item in left:
        at = round((item.start - final_origin) / rate, 2)
        changes.append(
            Change(
                f"{what}_added",
                label,
                at,
                f"Added the {_label(item, what)} at {_clock(at)}",
                important=True,
            )
        )
    return changes


def _clock(seconds: float) -> str:
    minutes, rest = divmod(max(seconds, 0.0), 60)
    return f"{int(minutes)}:{rest:05.2f}"


def _summary(changes: list[Change]) -> list[str]:
    if not changes:
        return ["Nothing changed: the edit was kept as it was."]
    totals: dict[str, int] = {}
    for change in changes:
        totals[change.kind] = totals.get(change.kind, 0) + 1
    counts = ", ".join(f"{n} {kind.replace('_', ' ')}" for kind, n in sorted(totals.items()))
    return [f"{len(changes)} changes: {counts}."] + [c.summary for c in changes if c.important]
