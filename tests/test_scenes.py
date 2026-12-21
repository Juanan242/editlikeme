import shutil
import subprocess
from pathlib import Path

import pytest

from editlikeme.analyze import analyze_audio, analyze_scenes
from editlikeme.cli import main
from editlikeme.media import scene_changes

pytestmark = pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="ffmpeg is not installed",
)


def make_video(path: Path, parts: list[tuple[str, float]], fps: int = 30) -> Path:
    """A video of solid colours one after another: ``[("red", 1.0), ("blue", 1.5)]``."""
    command = ["ffmpeg", "-v", "error", "-y"]
    for colour, seconds in parts:
        command += ["-f", "lavfi", "-i", f"color=c={colour}:s=160x90:r={fps}:d={seconds}"]
    inputs = "".join(f"[{i}:v]" for i in range(len(parts)))
    command += ["-filter_complex", f"{inputs}concat=n={len(parts)}:v=1:a=0[v]", "-map", "[v]"]
    command += ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(path)]
    subprocess.run(command, check=True)
    return path


def times(changes):
    return [time for time, _ in changes]


def test_changes_between_colours_are_found_within_one_frame(tmp_path):
    clip = make_video(tmp_path / "a.mp4", [("red", 1.0), ("blue", 1.5), ("green", 1.0)])
    found = times(scene_changes(clip, 3.5))
    assert len(found) == 2
    assert found[0] == pytest.approx(1.0, abs=1 / 30)
    assert found[1] == pytest.approx(2.5, abs=1 / 30)


def test_the_exact_frame_is_found_at_60_fps(tmp_path):
    clip = make_video(tmp_path / "a.mp4", [("white", 0.55), ("black", 1.0)], fps=60)
    (found,) = times(scene_changes(clip, 1.55))
    assert found == pytest.approx(0.55, abs=1 / 60)


def test_one_colour_has_no_changes(tmp_path):
    clip = make_video(tmp_path / "a.mp4", [("red", 2.0)])
    assert scene_changes(clip, 2.0) == []


def test_every_change_has_a_score_between_zero_and_one(tmp_path):
    clip = make_video(tmp_path / "a.mp4", [("red", 1.0), ("blue", 1.0)])
    ((_, score),) = scene_changes(clip, 2.0)
    assert 0.3 < score <= 1.0


def test_changes_are_placed_on_the_timeline_after_the_files_before(tmp_path):
    first = make_video(tmp_path / "first.mp4", [("red", 1.0), ("blue", 1.0)])
    second = make_video(tmp_path / "second.mp4", [("green", 1.0), ("white", 1.0)])
    analysis = analyze_audio([first, second], tmp_path / "work")
    analyze_scenes(analysis)
    first_changes, second_changes = analysis["scenes"]
    assert [first_changes["input"], second_changes["input"]] == [0, 1]
    assert first_changes["changes"][0]["time"] == pytest.approx(1.0, abs=1 / 30)
    assert second_changes["changes"][0]["time"] == pytest.approx(3.0, abs=1 / 30)
    assert analysis["settings"]["scene_threshold"] == 0.3


def test_a_file_without_picture_has_no_changes(tmp_path):
    sound = tmp_path / "a.wav"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=duration=1", str(sound)],
        check=True,
    )
    analysis = analyze_audio([sound], tmp_path / "work")
    analyze_scenes(analysis)
    assert analysis["scenes"] == [{"input": 0, "changes": []}]


def test_footage_is_not_changed(tmp_path):
    clip = make_video(tmp_path / "a.mp4", [("red", 1.0), ("blue", 1.0)])
    before = clip.read_bytes()
    scene_changes(clip, 2.0)
    assert clip.read_bytes() == before


def test_the_analyze_command_adds_the_scenes(tmp_path, capsys):
    clip = make_video(tmp_path / "a.mp4", [("red", 1.0), ("blue", 1.0)])
    out = tmp_path / "out"
    assert main(["analyze", str(clip), "--out", str(out), "--no-transcribe"]) == 0
    assert '"scenes"' in (out / "analysis.json").read_text(encoding="utf-8")
    skipped = tmp_path / "skipped"
    assert (
        main(["analyze", str(clip), "--out", str(skipped), "--no-transcribe", "--no-scenes"]) == 0
    )
    assert '"scenes"' not in (skipped / "analysis.json").read_text(encoding="utf-8")
