import hashlib
import shutil
import subprocess
import tarfile
from pathlib import Path

import pytest

from editlikeme import media, transcribe
from editlikeme.analyze import analyze_audio, write_analysis
from editlikeme.cli import main

needs_ffmpeg = pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="ffmpeg is not installed",
)


def make_audio(path: Path, pattern: str, *, streams: int = 1) -> Path:
    """Make a file from a pattern: ``t`` is a second of tone, ``s`` a second of silence."""
    parts = []
    for char in pattern:
        if char == "t":
            parts.append("sine=frequency=440:sample_rate=16000:duration=1")
        else:
            parts.append("anullsrc=r=16000:cl=mono:d=1")
    command = ["ffmpeg", "-v", "error", "-y"]
    for part in parts:
        command += ["-f", "lavfi", "-i", part]
    inputs = "".join(f"[{i}:a]" for i in range(len(parts)))
    labels = "".join(f"[o{n}]" for n in range(streams))
    graph = f"{inputs}concat=n={len(parts)}:v=0:a=1[c];[c]asplit={streams}{labels}"
    command += ["-filter_complex", graph]
    for n in range(streams):
        command += ["-map", f"[o{n}]"]
    command += ["-c:a", "pcm_s16le", str(path)]
    subprocess.run(command, check=True)
    return path


def spans(items):
    return [(round(i["start"], 1), round(i["end"], 1)) for i in items]


class FakeTranscriber:
    def __init__(self):
        self.calls = []

    def transcribe(self, samples, rate):
        self.calls.append((len(samples) / rate, rate))
        return f"words {len(self.calls)}"


@needs_ffmpeg
def test_silences_and_speech_are_found(tmp_path):
    clip = make_audio(tmp_path / "a.mkv", "tst")
    (track,) = analyze_audio([clip], tmp_path / "work")["audio"]
    assert spans(track["silences"]) == [(1.0, 2.0)]
    assert spans(track["speech"]) == [(0.0, 1.0), (2.0, 3.0)]
    assert track["transcript"] is None


@needs_ffmpeg
def test_a_silence_at_the_end_runs_to_the_end_of_the_file(tmp_path):
    clip = make_audio(tmp_path / "a.mkv", "tss")
    (track,) = analyze_audio([clip], tmp_path / "work")["audio"]
    assert spans(track["silences"]) == [(1.0, 3.0)]
    assert spans(track["speech"]) == [(0.0, 1.0)]


@needs_ffmpeg
def test_several_files_follow_one_after_another_on_the_timeline(tmp_path):
    first = make_audio(tmp_path / "first.mkv", "ts")
    second = make_audio(tmp_path / "second.mkv", "stt")
    result = analyze_audio([first, second], tmp_path / "work")
    assert [i["offset"] for i in result["inputs"]] == [0.0, 2.0]
    assert [i["file"] for i in result["inputs"]] == [str(first), str(second)]
    tracks = result["audio"]
    assert [t["input"] for t in tracks] == [0, 1]
    assert spans(tracks[0]["silences"]) == [(1.0, 2.0)]
    assert spans(tracks[1]["silences"]) == [(2.0, 3.0)]
    assert spans(tracks[1]["speech"]) == [(3.0, 5.0)]


@needs_ffmpeg
def test_each_audio_stream_is_a_track_of_its_own(tmp_path):
    clip = make_audio(tmp_path / "obs.mkv", "tst", streams=2)
    result = analyze_audio([clip], tmp_path / "work")
    assert result["inputs"][0]["audio_streams"] == 2
    assert [t["stream"] for t in result["audio"]] == [0, 1]
    assert (tmp_path / "work" / "input0-audio1.wav").exists()


@needs_ffmpeg
def test_footage_is_never_modified_and_work_goes_elsewhere(tmp_path):
    clip = make_audio(tmp_path / "a.mkv", "tst")
    before = hashlib.sha256(clip.read_bytes()).hexdigest()
    before_files = sorted(p.name for p in tmp_path.iterdir())
    analyze_audio([clip], tmp_path / "work")
    assert hashlib.sha256(clip.read_bytes()).hexdigest() == before
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted([*before_files, "work"])


@needs_ffmpeg
def test_the_working_folder_cannot_be_the_footage_folder(tmp_path):
    clip = make_audio(tmp_path / "a.mkv", "t")
    with pytest.raises(media.MediaError, match="working folder"):
        analyze_audio([clip], tmp_path)


@needs_ffmpeg
def test_what_is_said_is_written_with_times_on_the_timeline(tmp_path):
    first = make_audio(tmp_path / "first.mkv", "ts")
    second = make_audio(tmp_path / "second.mkv", "tst")
    fake = FakeTranscriber()
    result = analyze_audio([first, second], tmp_path / "work", transcriber=fake)
    lines = [line for t in result["audio"] for line in t["transcript"]]
    assert [line["text"] for line in lines] == ["words 1", "words 2", "words 3"]
    assert [line["start"] for line in lines] == [0.0, 2.0, 3.85]  # 2 s offset; 0.15 s padding
    assert all(rate == 16000 for _, rate in fake.calls)


@needs_ffmpeg
def test_very_short_sounds_are_not_transcribed(tmp_path):
    clip = tmp_path / "a.wav"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=0.2",
            "-c:a",
            "pcm_s16le",
            str(clip),
        ],
        check=True,
    )
    fake = FakeTranscriber()
    (track,) = analyze_audio([clip], tmp_path / "work", transcriber=fake)["audio"]
    assert track["transcript"] == []
    assert fake.calls == []


@needs_ffmpeg
def test_the_analysis_is_written_as_json(tmp_path):
    clip = make_audio(tmp_path / "a.mkv", "tst")
    path = write_analysis(analyze_audio([clip], tmp_path / "work"), tmp_path / "out")
    assert path.name == "analysis.json"
    assert '"format": 1' in path.read_text(encoding="utf-8")


def test_a_missing_file_is_reported(tmp_path):
    with pytest.raises(media.MediaError):
        analyze_audio([tmp_path / "nope.mkv"], tmp_path / "work")


def test_no_files_is_reported(tmp_path):
    with pytest.raises(media.MediaError):
        analyze_audio([], tmp_path / "work")


def test_a_missing_ffmpeg_says_how_to_get_it(monkeypatch):
    monkeypatch.setattr(media.shutil, "which", lambda name: None)
    with pytest.raises(media.MediaError, match="ffmpeg"):
        media.find_tool("ffmpeg")


def test_speech_between_silences():
    assert media.speech_between([(1.0, 2.0)], 3.0) == [(0.0, 1.0), (2.0, 3.0)]
    assert media.speech_between([], 3.0) == [(0.0, 3.0)]
    assert media.speech_between([(0.0, 3.0)], 3.0) == []


def test_long_stretches_are_split_for_the_transcriber():
    pieces = transcribe.split_long([(0.0, 10.0), (20.0, 80.0)])
    assert pieces[0] == (0.0, 10.0)
    assert len(pieces) == 1 + 3
    assert all(end - start <= transcribe.MAX_SECONDS for start, end in pieces)
    assert pieces[1][0] == 20.0 and pieces[-1][1] == 80.0


def test_transcribing_without_the_library_says_what_to_install(monkeypatch):
    monkeypatch.setitem(__import__("sys").modules, "sherpa_onnx", None)
    with pytest.raises(transcribe.TranscribeError, match="editlikeme\\[transcribe\\]"):
        transcribe.SherpaTranscriber()


def test_an_unknown_model_is_refused(tmp_path):
    with pytest.raises(transcribe.TranscribeError, match="unknown model"):
        transcribe.ensure_model("gigantic", tmp_path)


def test_an_archive_that_escapes_its_folder_is_refused(tmp_path):
    evil = tmp_path / "evil.tar.bz2"
    payload = tmp_path / "payload.txt"
    payload.write_text("x", encoding="utf-8")
    with tarfile.open(evil, "w:bz2") as tar:
        tar.add(payload, arcname="../escaped.txt")
    target = tmp_path / "cache"
    target.mkdir()
    with pytest.raises(OSError, match="unsafe"):
        transcribe._extract(evil, target)
    assert not (tmp_path / "escaped.txt").exists()


@needs_ffmpeg
def test_the_analyze_command_writes_the_analysis(tmp_path, capsys):
    clip = make_audio(tmp_path / "a.mkv", "tst")
    out = tmp_path / "out"
    assert main(["analyze", str(clip), "--out", str(out), "--no-transcribe"]) == 0
    assert (out / "analysis.json").exists()
    assert "analysis.json" in capsys.readouterr().out


def test_the_analyze_command_reports_a_missing_file(tmp_path, capsys):
    code = main(["analyze", str(tmp_path / "nope.mkv"), "--out", str(tmp_path), "--no-transcribe"])
    assert code == 1
    assert "analyze" in capsys.readouterr().err
