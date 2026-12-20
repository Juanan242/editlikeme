"""Transcribe speech on this computer, with no cloud service.

The recogniser is Whisper, run by ``sherpa-onnx`` (install with
``pip install "editlikeme[transcribe]"``). Models are downloaded once from the
public sherpa-onnx releases and kept in a cache folder.
"""

from __future__ import annotations

import os
import sys
import tarfile
import urllib.request
import wave
from pathlib import Path
from typing import Protocol

__all__ = ["MODELS", "SherpaTranscriber", "Transcriber", "TranscribeError", "ensure_model"]

RELEASE = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models"
MODELS = ("tiny", "base", "small", "medium", "turbo")
MAX_SECONDS = 28.0  # Whisper reads at most 30 seconds at a time


class TranscribeError(Exception):
    """Transcription is not possible, for example the library is not installed."""


class Transcriber(Protocol):
    def transcribe(self, samples: list[float], rate: int) -> str:
        """Text spoken in ``samples`` (floats between -1 and 1)."""


def cache_dir() -> Path:
    base = os.environ.get("EDITLIKEME_CACHE")
    if base:
        return Path(base)
    if sys.platform == "win32":
        root = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(root) / "editlikeme" / "models"
    root = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(root) / "editlikeme" / "models"


def ensure_model(name: str, cache: Path | None = None) -> Path:
    """Folder of the model ``name``, downloaded the first time."""
    if name not in MODELS:
        raise TranscribeError(f"unknown model {name!r}; choose one of {', '.join(MODELS)}")
    cache = cache or cache_dir()
    folder = cache / f"sherpa-onnx-whisper-{name}"
    if folder.is_dir() and any(folder.glob("*-tokens.txt")):
        return folder
    cache.mkdir(parents=True, exist_ok=True)
    archive = cache / f"{folder.name}.tar.bz2"
    url = f"{RELEASE}/{folder.name}.tar.bz2"
    print(f"Downloading the {name} speech model (once): {url}", file=sys.stderr)
    try:
        urllib.request.urlretrieve(url, archive)  # noqa: S310 - fixed https URL
        _extract(archive, cache)
    except OSError as error:
        raise TranscribeError(f"could not download the model: {error}") from error
    finally:
        archive.unlink(missing_ok=True)
    if not folder.is_dir():
        raise TranscribeError("the model archive has an unexpected layout")
    return folder


def _extract(archive: Path, target: Path) -> None:
    root = target.resolve()
    with tarfile.open(archive) as tar:
        for member in tar.getmembers():
            destination = (target / member.name).resolve()
            if not destination.is_relative_to(root) or not (member.isfile() or member.isdir()):
                raise OSError(f"unsafe path in the archive: {member.name}")
        tar.extractall(target)  # noqa: S202 - every member was checked above


class SherpaTranscriber:
    """Whisper through sherpa-onnx."""

    def __init__(self, model: str = "small", language: str = "", threads: int = 4) -> None:
        try:
            import sherpa_onnx
        except ImportError as error:
            raise TranscribeError(
                'transcribing needs sherpa-onnx: pip install "editlikeme[transcribe]" '
                "(or use --no-transcribe)"
            ) from error
        folder = ensure_model(model)
        files = {
            part: next(folder.glob(f"*-{part}"), None)
            for part in ("encoder.int8.onnx", "decoder.int8.onnx", "tokens.txt")
        }
        if None in files.values():
            raise TranscribeError(f"the model in {folder} is incomplete")
        self._recognizer = sherpa_onnx.OfflineRecognizer.from_whisper(
            encoder=str(files["encoder.int8.onnx"]),
            decoder=str(files["decoder.int8.onnx"]),
            tokens=str(files["tokens.txt"]),
            language=language,
            task="transcribe",
            num_threads=threads,
        )

    def transcribe(self, samples: list[float], rate: int) -> str:
        import numpy

        stream = self._recognizer.create_stream()
        stream.accept_waveform(rate, numpy.asarray(samples, dtype=numpy.float32))
        self._recognizer.decode_stream(stream)
        return stream.result.text.strip()


def read_samples(path: Path, start: float, end: float) -> tuple[list[float], int]:
    """Samples of a 16-bit mono WAV between two times, as floats."""
    with wave.open(str(path), "rb") as audio:
        rate = audio.getframerate()
        audio.setpos(min(int(start * rate), audio.getnframes()))
        raw = audio.readframes(max(int((end - start) * rate), 0))
    shorts = memoryview(raw).cast("h")
    return [value / 32768 for value in shorts], rate


def split_long(segments: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Cut stretches longer than Whisper can read into equal parts."""
    pieces = []
    for start, end in segments:
        count = max(1, -int(-(end - start) // MAX_SECONDS))
        step = (end - start) / count
        pieces.extend((start + i * step, start + (i + 1) * step) for i in range(count))
    return pieces
