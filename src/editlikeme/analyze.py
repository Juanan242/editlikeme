"""Prepare raw footage so an agent can decide what to keep.

``analyze_audio`` reads the audio of one or more files, in the order they will
have on the timeline, and finds silences, stretches with sound and (optionally)
what is said. The result is ``analysis.json``, with every time in seconds from
the start of the timeline (the first file starts at 0, the next one where the
first ends). Later steps add more to the same file.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

from . import media, transcribe

__all__ = ["ANALYSIS_NAME", "FORMAT_VERSION", "analyze_audio", "analyze_scenes", "write_analysis"]

ANALYSIS_NAME = "analysis.json"
FORMAT_VERSION = 1
MIN_SPEECH = 0.3  # shorter stretches with sound are not sent to the transcriber
PADDING = 0.15  # seconds added around a stretch before transcribing, so words are not cut


def analyze_audio(
    files: Sequence[Path],
    work: Path,
    *,
    transcriber: transcribe.Transcriber | None = None,
    noise_db: float = -35.0,
    min_silence: float = 0.25,
) -> dict:
    """Describe the audio of ``files``. Working files go to ``work``; footage is not touched."""
    if not files:
        raise media.MediaError("give at least one file")
    work = Path(work)
    for source in files:
        if work.resolve() == Path(source).resolve().parent:
            raise media.MediaError("the working folder must not be the folder of the footage")
    inputs, tracks = [], []
    offset = 0.0
    for index, source in enumerate(map(Path, files)):
        info = media.probe(source)
        inputs.append(
            {
                "file": str(source),
                "duration": _t(info.duration),
                "offset": _t(offset),
                "audio_streams": info.audio_streams,
            }
        )
        for stream in range(info.audio_streams):
            wav = media.extract_audio(source, stream, work / f"input{index}-audio{stream}.wav")
            silences = media.detect_silences(
                wav, info.duration, noise_db=noise_db, min_silence=min_silence
            )
            speech = media.speech_between(silences, info.duration)
            tracks.append(
                {
                    "input": index,
                    "stream": stream,
                    "silences": [_span(a, b, offset) for a, b in silences],
                    "speech": [_span(a, b, offset) for a, b in speech],
                    "transcript": _transcribe(wav, speech, offset, info.duration, transcriber),
                }
            )
        offset += info.duration
    return {
        "format": FORMAT_VERSION,
        "settings": {"noise_db": noise_db, "min_silence": min_silence},
        "inputs": inputs,
        "audio": tracks,
    }


def analyze_scenes(analysis: dict, *, threshold: float = 0.3) -> None:
    """Add the scene changes of every input of ``analysis`` to it, as ``analysis["scenes"]``.

    Each entry has the ``input`` index and its ``changes`` (``time`` in seconds from the
    start of the timeline, and ``score`` from 0 to 1). Inputs without a picture have none.
    """
    scenes = []
    for index, entry in enumerate(analysis["inputs"]):
        source = Path(entry["file"])
        found = []
        if media.probe(source).video_streams:
            found = media.scene_changes(source, entry["duration"], threshold=threshold)
        scenes.append(
            {
                "input": index,
                "changes": [
                    {"time": _t(entry["offset"] + time), "score": score} for time, score in found
                ],
            }
        )
    analysis["scenes"] = scenes
    analysis["settings"]["scene_threshold"] = threshold


def _transcribe(
    wav: Path,
    speech: list[tuple[float, float]],
    offset: float,
    duration: float,
    transcriber: transcribe.Transcriber | None,
) -> list[dict] | None:
    if transcriber is None:
        return None
    padded = [
        (max(a - PADDING, 0.0), min(b + PADDING, duration))
        for a, b in speech
        if b - a >= MIN_SPEECH
    ]
    lines = []
    for start, end in transcribe.split_long(padded):
        samples, rate = transcribe.read_samples(wav, start, end)
        text = transcriber.transcribe(samples, rate)
        if text:
            lines.append({**_span(start, end, offset), "text": text})
    return lines


def write_analysis(analysis: dict, directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / ANALYSIS_NAME
    path.write_text(json.dumps(analysis, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def _t(seconds: float) -> float:
    return round(seconds, 3)


def _span(start: float, end: float, offset: float) -> dict:
    return {"start": _t(offset + start), "end": _t(offset + end)}
