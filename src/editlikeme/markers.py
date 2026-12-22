"""Timeline markers as an EDL file.

DaVinci Resolve keeps the markers of a timeline in a compressed block of the
``.drt`` that cannot be written safely. It can import them from an EDL
(right-click the timeline in the Media Pool, *Timelines > Import > Timeline
Markers from EDL*), so ``edit`` writes ``markers.edl`` next to ``edited.drt``.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from .plan import MARKER_KINDS

__all__ = ["timecode", "write_edl"]


def timecode(frames: int, fps: int) -> str:
    """``HH:MM:SS:FF`` for a frame count, at a whole frame rate (non-drop)."""
    seconds, frame = divmod(frames, fps)
    minutes, second = divmod(seconds, 60)
    hour, minute = divmod(minutes, 60)
    return f"{hour:02d}:{minute:02d}:{second:02d}:{frame:02d}"


def write_edl(
    markers: Sequence[tuple[int, str, str]], fps: int, path: Path, *, title: str = "EditLikeMe"
) -> Path:
    """Write ``(timeline_frame, note, kind)`` markers. Frames count from timecode 00:00:00:00."""
    lines = [f"TITLE: {title}", "FCM: NON-DROP FRAME", ""]
    for number, (frame, note, kind) in enumerate(sorted(markers), start=1):
        start, end = timecode(frame, fps), timecode(frame + 1, fps)
        color = MARKER_KINDS[kind]
        clean = note.replace("|", "/").replace("\n", " ")
        lines.append(f"{number:03d}  001      V     C        {start} {end} {start} {end}  ")
        lines.append(f" |C:ResolveColor{color} |M:{clean} |D:1")
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8", newline="\r\n")
    return path
