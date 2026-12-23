"""Learn how a creator edits from a timeline they already finished.

``learn`` reads a ``.drt`` and describes what it finds as plain data: how often
the creator cuts, which transitions they use and how, their titles, the sounds
that go with transitions, overlays and the outro. The result is a dictionary
that is written as ``style.json`` (see ``docs/style-format.md``).
"""

from __future__ import annotations

import json
import shutil
import statistics
from collections import Counter
from pathlib import Path

from .drt import Drt, DrtError, Item, ItemKind, Track
from .titles import get_title_text

__all__ = ["FORMAT_VERSION", "learn", "write_style"]

FORMAT_VERSION = 1
TEMPLATE_NAME = "template.drt"
STYLE_NAME = "style.json"
SOUND_REACH = 30  # frames around a transition where a sound counts as its sound
EFFECTS_TRACK_SHARE = 0.25  # an audio track filled less than this is a sound-effects track


def learn(drt: Drt, *, fps: float | None = None) -> dict:
    """Describe the editing style of a timeline. Frame numbers are relative to its start."""
    origin = drt.origin
    main = _main_track(drt)
    if origin is None or main is None:
        raise DrtError("the timeline has no video clips to learn from")
    clips = [i for i in main if i.kind == ItemKind.VIDEO_CLIP]
    length = max((i.end for t in drt.tracks for i in t if i.end is not None), default=origin)
    rate = _fps(clips, fps)
    transitions = [i for i in main if i.kind == ItemKind.TRANSITION]
    return {
        "format": FORMAT_VERSION,
        "learned_from": {
            "resolve_version": drt.version,
            "length_frames": length - origin,
            "fps": rate,
            "tracks": {t.label: len(t) for t in drt.tracks},
        },
        "template": TEMPLATE_NAME,
        "cuts": _cuts(clips, rate),
        "transitions": _transitions(transitions, clips, origin),
        "titles": _titles(drt, origin),
        "transition_sounds": _sounds(drt, transitions),
        "overlays": _overlays(drt, main, origin),
        "outro": _outro(clips, origin),
    }


def write_style(
    drt: Drt, directory: str | Path, *, fps: float | None = None, overwrite: bool = False
) -> Path:
    """Write ``style.json`` and a copy of the timeline as ``template.drt``.

    ``edit`` clones transitions and titles from that copy later.
    """
    if drt.source is None:
        raise DrtError("the timeline was not read from a file")
    directory = Path(directory)
    style_path = directory / STYLE_NAME
    if style_path.exists() and not overwrite:
        raise FileExistsError(f"{style_path} already exists")
    style = learn(drt, fps=fps)
    directory.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(drt.source, directory / TEMPLATE_NAME)
    style_path.write_text(json.dumps(style, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return style_path


def _main_track(drt: Drt) -> Track | None:
    """The video track with the most footage, normally V1."""
    best, best_total = None, 0
    for track in drt.video_tracks:
        total = sum(i.duration or 0 for i in track if i.kind == ItemKind.VIDEO_CLIP)
        if total > best_total:
            best, best_total = track, total
    return best


def _fps(clips: list[Item], given: float | None) -> dict | None:
    if given is not None:
        return {"value": given, "source": "given"}
    rates = [round(c.source_fps) for c in clips if c.source_fps]
    if not rates:
        return None
    return {"value": Counter(rates).most_common(1)[0][0], "source": "media"}


def _spread(values: list[int]) -> dict:
    return {"typical": int(statistics.median(values)), "min": min(values), "max": max(values)}


def _cuts(clips: list[Item], rate: dict | None) -> dict:
    lengths = [c.duration for c in clips if c.duration]
    total = sum(lengths)
    cuts = {
        "clips": len(clips),
        "clip_frames": _spread(lengths) if lengths else None,
    }
    if rate and total:
        minutes = total / rate["value"] / 60
        cuts["cuts_per_minute"] = round(max(len(clips) - 1, 0) / minutes, 2)
    return cuts


def _transitions(items: list[Item], clips: list[Item], origin: int) -> list[dict]:
    starts = [c.start for c in clips]
    groups: dict[tuple[str, str], list[Item]] = {}
    for item in items:
        groups.setdefault((item.name or "", item.pretty_type or ""), []).append(item)
    found = []
    for (name, kind), group in groups.items():
        placements = Counter(_placement(i, starts) for i in group)
        found.append(
            {
                "name": name,
                "type": kind,
                "count": len(group),
                "duration_frames": _spread([i.duration for i in group]),
                "placement": placements.most_common(1)[0][0],
                "at_frames": [i.start - origin for i in group],
            }
        )
    return sorted(found, key=lambda t: (-t["count"], t["name"]))


def _placement(item: Item, clip_starts: list[int]) -> str:
    """Where a transition sits around the cut it joins."""
    near = [s for s in clip_starts if item.start <= s <= item.end]
    if not near:
        return "no_cut"
    cut = min(near, key=lambda s: abs(s - (item.start + item.duration / 2)))
    offset = item.start - cut
    if offset == 0:
        return "starts_at_cut"
    if offset == -item.duration:
        return "ends_at_cut"
    if abs(offset + item.duration / 2) <= 1:
        return "centered"
    return "other"


def _titles(drt: Drt, origin: int) -> list[dict]:
    groups: dict[tuple[str, str], list[Item]] = {}
    for track in drt.video_tracks:
        for item in track:
            if item.kind == ItemKind.TITLE:
                groups.setdefault((item.name or "", track.label), []).append(item)
    found = []
    for (name, label), group in groups.items():
        texts = []
        for item in group:
            try:
                texts.append(get_title_text(item))
            except DrtError:
                pass
        sizes = [len(text) for text in texts]
        lettered = [text for text in texts if any(c.isalpha() for c in text)]
        found.append(
            {
                "name": name,
                "track": label,
                "count": len(group),
                "duration_frames": _spread([i.duration for i in group]),
                "characters": _spread(sizes) if sizes else None,
                "start_frames": [i.start - origin for i in group],
                "uppercase": bool(lettered) and all(t == t.upper() for t in lettered),
            }
        )
    return sorted(found, key=lambda t: (-t["count"], t["name"]))


def _sounds(drt: Drt, transitions: list[Item]) -> list[dict]:
    """Sounds on sound-effects tracks that sit at transitions."""
    if not transitions:
        return []
    span = max((i.end for t in drt.tracks for i in t if i.end is not None), default=0) - (
        drt.origin or 0
    )
    groups: dict[tuple[str, str], list[tuple[Item, Item]]] = {}
    for track in drt.audio_tracks:
        total = sum(i.duration or 0 for i in track)
        if not len(track) or span <= 0 or total / span >= EFFECTS_TRACK_SHARE:
            continue
        for clip in track:
            near = [
                t for t in transitions if t.start - SOUND_REACH <= clip.start <= t.end + SOUND_REACH
            ]
            if near:
                nearest = min(near, key=lambda t: abs(t.start - clip.start))
                groups.setdefault((clip.name or "", track.label), []).append((clip, nearest))
    found = []
    for (name, label), pairs in groups.items():
        offsets = Counter(clip.start - t.start for clip, t in pairs)
        found.append(
            {
                "name": name,
                "track": label,
                "count": len(pairs),
                "duration_frames": _spread([c.duration for c, _ in pairs]),
                "offset_from_transition_start": offsets.most_common(1)[0][0],
                "with_transitions": dict(Counter(t.name or "" for _, t in pairs)),
            }
        )
    return sorted(found, key=lambda s: (-s["count"], s["name"]))


def _overlays(drt: Drt, main: Track, origin: int) -> list[dict]:
    """Clips on video tracks above the main one that are not titles (gifs, logos)."""
    groups: dict[tuple[str, str], list[Item]] = {}
    for track in drt.video_tracks:
        if track is main or track.label == main.label:
            continue
        for item in track:
            if item.kind == ItemKind.VIDEO_CLIP:
                groups.setdefault((item.name or "", track.label), []).append(item)
    found = [
        {
            "name": name,
            "track": label,
            "count": len(group),
            "duration_frames": _spread([i.duration for i in group]),
            "start_frames": [i.start - origin for i in group],
        }
        for (name, label), group in groups.items()
    ]
    return sorted(found, key=lambda o: (-o["count"], o["name"]))


def _outro(clips: list[Item], origin: int) -> dict | None:
    """The last clip, if it comes from a file used nowhere else on the main track."""
    if len(clips) < 2:
        return None
    last = clips[-1]
    sources = Counter(c.media_path for c in clips)
    others = [n for path, n in sources.items() if path != last.media_path]
    if last.media_path is None or sources[last.media_path] != 1 or max(others, default=0) < 2:
        return None
    return {"name": last.name, "duration_frames": last.duration, "start_frame": last.start - origin}
