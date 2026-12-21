"""Talk to ffmpeg and ffprobe, which must be on the user's ``PATH``.

Footage is only ever read. Everything these functions write goes to a folder the
caller chooses, never next to the footage.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

__all__ = [
    "MediaError",
    "MediaInfo",
    "detect_silences",
    "extract_audio",
    "scene_changes",
    "find_tool",
    "probe",
    "speech_between",
]


class MediaError(Exception):
    """ffmpeg or ffprobe is missing, or failed on a file."""


def find_tool(name: str) -> str:
    path = shutil.which(name)
    if path is None:
        raise MediaError(
            f"{name} was not found on your PATH. Install ffmpeg (https://ffmpeg.org/download.html)."
        )
    return path


def _run(command: list[str]) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        command, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False
    )
    if result.returncode != 0:
        detail = (result.stderr or "").strip().splitlines()[-1:] or ["no details"]
        raise MediaError(f"{Path(command[0]).stem} failed: {detail[0]}")
    return result


@dataclass(frozen=True)
class MediaInfo:
    duration: float  # seconds
    audio_streams: int
    video_streams: int = 0


def probe(path: Path) -> MediaInfo:
    """Length and number of audio streams of a media file."""
    if not path.is_file():
        raise MediaError(f"{path} does not exist")
    result = _run(
        [
            find_tool("ffprobe"),
            "-v",
            "error",
            "-show_entries",
            "format=duration:stream=codec_type",
            "-of",
            "json",
            str(path),
        ]
    )
    data = json.loads(result.stdout or "{}")
    try:
        duration = float(data["format"]["duration"])
    except (KeyError, ValueError, TypeError) as error:
        raise MediaError(f"{path} has no readable duration") from error
    kinds = [s.get("codec_type") for s in data.get("streams", [])]
    return MediaInfo(
        duration=duration, audio_streams=kinds.count("audio"), video_streams=kinds.count("video")
    )


def extract_audio(source: Path, stream: int, target: Path, *, rate: int = 16000) -> Path:
    """Write one audio stream of ``source`` as a mono 16-bit WAV to ``target``."""
    if target.resolve() == source.resolve():
        raise MediaError("refusing to write over the source file")
    target.parent.mkdir(parents=True, exist_ok=True)
    _run(
        [
            find_tool("ffmpeg"),
            "-v",
            "error",
            "-y",
            "-i",
            str(source),
            "-map",
            f"0:a:{stream}",
            "-vn",
            "-ac",
            "1",
            "-ar",
            str(rate),
            "-c:a",
            "pcm_s16le",
            str(target),
        ]
    )
    return target


_START = re.compile(r"silence_start: (-?[\d.]+)")
_END = re.compile(r"silence_end: (-?[\d.]+)")


def detect_silences(
    audio: Path, duration: float, *, noise_db: float = -35.0, min_silence: float = 0.25
) -> list[tuple[float, float]]:
    """Find the silences of an audio file as ``(start, end)`` seconds.

    A sound quieter than ``noise_db`` for at least ``min_silence`` seconds is a
    silence. One that runs to the end of the file ends at ``duration``.
    """
    result = _run(
        [
            find_tool("ffmpeg"),
            "-v",
            "info",
            "-nostats",
            "-i",
            str(audio),
            "-af",
            f"silencedetect=noise={noise_db}dB:d={min_silence}",
            "-f",
            "null",
            "-",
        ]
    )
    silences: list[tuple[float, float]] = []
    start: float | None = None
    for line in result.stderr.splitlines():
        if (match := _START.search(line)) is not None:
            start = max(float(match.group(1)), 0.0)
        elif (match := _END.search(line)) is not None and start is not None:
            silences.append((start, min(float(match.group(1)), duration)))
            start = None
    if start is not None:
        silences.append((start, duration))
    return [(a, b) for a, b in silences if b > a]


def speech_between(
    silences: list[tuple[float, float]], duration: float, *, min_speech: float = 0.1
) -> list[tuple[float, float]]:
    """The stretches between silences, where there is sound."""
    speech = []
    cursor = 0.0
    for start, end in sorted(silences):
        if start - cursor >= min_speech:
            speech.append((cursor, start))
        cursor = max(cursor, end)
    if duration - cursor >= min_speech:
        speech.append((cursor, duration))
    return speech


_PTS_TIME = re.compile(r"pts_time:(-?[\d.]+)")
_SCORE = re.compile(r"lavfi\.scene_score=([\d.]+)")
OVERVIEW_FPS = 4  # pictures per second in the first, fast pass
WINDOW_BEFORE = 1.0 / OVERVIEW_FPS + 0.25  # seconds searched before a candidate
WINDOW_AFTER = 0.1


def _scores(
    source: Path,
    threshold: float,
    *,
    fps: int | None,
    start: float = 0.0,
    length: float | None = None,
) -> list[tuple[float, float]]:
    """``(time, score)`` of the pictures that differ from the one before by over ``threshold``.

    Pictures are shrunk to 96x54 first, which is all a cut needs and is much faster.
    Times are in seconds from the start of the file.
    """
    command = [find_tool("ffmpeg"), "-v", "error", "-nostats"]
    if start > 0:
        command += ["-ss", f"{start:.3f}"]
    command += ["-i", str(source)]
    if length is not None:
        command += ["-t", f"{length:.3f}"]
    chain = ([f"fps={fps}"] if fps else []) + [
        "scale=96:54",
        f"select='gt(scene,{threshold})'",
        "metadata=print:file=-",
    ]
    command += ["-an", "-sn", "-vf", ",".join(chain), "-f", "null", "-"]
    found, time = [], None
    for line in _run(command).stdout.splitlines():
        if (match := _PTS_TIME.search(line)) is not None:
            time = float(match.group(1))
        elif (match := _SCORE.search(line)) is not None and time is not None:
            found.append((start + time, float(match.group(1))))
            time = None
    return found


def scene_changes(
    source: Path, duration: float, *, threshold: float = 0.3
) -> list[tuple[float, float]]:
    """Find the times where the picture changes sharply, as ``(seconds, score)``.

    A first pass looks at a few pictures per second to find where changes are;
    a second pass looks at every picture around each one to give the exact
    frame. ``threshold`` is between 0 and 1: lower finds more changes.
    """
    refined: dict[int, tuple[float, float]] = {}
    for time, _ in _scores(source, threshold, fps=OVERVIEW_FPS):
        begin = max(time - WINDOW_BEFORE, 0.0)
        end = min(time + WINDOW_AFTER, duration)
        exact = _scores(source, threshold, fps=None, start=begin, length=end - begin)
        best = max(exact, key=lambda pair: pair[1]) if exact else (time, threshold)
        refined.setdefault(round(best[0] * 10), best)
    return sorted((round(t, 3), round(score, 3)) for t, score in refined.values())
