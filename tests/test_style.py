import json
from pathlib import Path

import pytest

from editlikeme.cli import main
from editlikeme.drt import Drt, DrtError
from editlikeme.native import Template, add_title, add_transition
from editlikeme.style import learn, write_style

FIXTURES = Path(__file__).parent / "fixtures"
BASE = FIXTURES / "base.drt"
TEMPLATE = FIXTURES / "transition_title.drt"
ORIGIN = 216000


@pytest.fixture
def edited(tmp_path) -> Path:
    """A finished-looking edit built from the fixtures: cuts, transitions, titles, sounds, outro."""
    drt, template = Drt.read(BASE), Template.read(TEMPLATE)
    v1 = drt.video_tracks[0]
    first, second = v1.items
    v1.remove(second)
    v1.add_copy_of(first, start=ORIGIN + 180, duration=120)
    v1.add_copy_of(first, start=ORIGIN + 300, duration=120)
    v1.add_copy_of(first, start=ORIGIN + 420, duration=100)
    v1.add_copy_of(second, start=ORIGIN + 520, duration=60)
    push = template.transitions[0]
    add_transition(drt, template, push, 180)
    add_transition(drt, template, push, 300)
    add_transition(drt, template, push, 520, duration=20, centered=False)
    add_title(drt, template, "HELLO THERE", 6, 80)
    add_title(drt, template, "HI", 100, 60)
    a1, a2 = drt.audio_tracks
    sound = a1.items[0]
    a2.remove(a2.items[0])
    a2.add_copy_of(sound, start=ORIGIN + 165, duration=40)
    a2.add_copy_of(sound, start=ORIGIN + 285, duration=40)
    return drt.save(tmp_path / "edited.drt")


def test_learn_describes_the_cuts(edited):
    style = learn(Drt.read(edited), fps=60)
    assert style["format"] == 1
    assert style["learned_from"]["fps"] == {"value": 60, "source": "given"}
    assert style["learned_from"]["length_frames"] == 580
    assert style["learned_from"]["resolve_version"] == "21.0.2.0004"
    assert style["cuts"] == {
        "clips": 5,
        "clip_frames": {"typical": 120, "min": 60, "max": 180},
        "cuts_per_minute": 24.83,
    }


def test_learn_describes_the_transitions(edited):
    (push,) = learn(Drt.read(edited), fps=60)["transitions"]
    assert push["type"] == "Push"
    assert push["count"] == 3
    assert push["duration_frames"] == {"typical": 30, "min": 20, "max": 30}
    assert push["placement"] == "centered"
    assert push["at_frames"] == [165, 285, 520]


def test_learn_describes_the_titles(edited):
    (title,) = learn(Drt.read(edited), fps=60)["titles"]
    assert title["name"] == "Black Border"
    assert title["track"] == "V2"
    assert title["count"] == 2
    assert title["duration_frames"] == {"typical": 70, "min": 60, "max": 80}
    assert title["characters"] == {"typical": 6, "min": 2, "max": 11}
    assert title["start_frames"] == [6, 100]


def test_learn_describes_the_sounds_at_transitions(edited):
    (sound,) = learn(Drt.read(edited), fps=60)["transition_sounds"]
    assert sound["track"] == "A2"
    assert sound["count"] == 2
    assert sound["duration_frames"]["typical"] == 40
    assert sound["offset_from_transition_start"] == 0
    assert sound["with_transitions"] == {"Empujar": 2}


def test_learn_finds_the_outro(edited):
    outro = learn(Drt.read(edited), fps=60)["outro"]
    assert outro == {"name": "clip02.mkv", "duration_frames": 60, "start_frame": 520}


def test_the_style_has_no_text_of_the_titles(edited):
    assert "HELLO" not in json.dumps(learn(Drt.read(edited), fps=60))


def test_a_plain_timeline_has_no_style_extras():
    style = learn(Drt.read(BASE))
    assert style["transitions"] == []
    assert style["titles"] == []
    assert style["transition_sounds"] == []
    assert style["overlays"] == []
    assert style["outro"] is None
    assert style["learned_from"]["fps"]["source"] == "media"


def test_overlays_are_clips_above_the_main_track():
    drt = Drt.read(BASE)
    clip = drt.video_tracks[0].items[0]
    drt.video_tracks[1].add_copy_of(clip, start=ORIGIN + 50, duration=30)
    (overlay,) = learn(drt)["overlays"]
    assert overlay["track"] == "V2"
    assert overlay["start_frames"] == [50]


def test_write_style_saves_the_style_and_a_template(edited, tmp_path):
    out = tmp_path / "style"
    path = write_style(Drt.read(edited), out, fps=60)
    assert path == out / "style.json"
    assert json.loads(path.read_text(encoding="utf-8"))["template"] == "template.drt"
    assert (out / "template.drt").read_bytes() == edited.read_bytes()
    template = Template.read(out / "template.drt")
    assert template.titles == ["Black Border"]


def test_write_style_does_not_overwrite_by_default(edited, tmp_path):
    write_style(Drt.read(edited), tmp_path / "style")
    with pytest.raises(FileExistsError):
        write_style(Drt.read(edited), tmp_path / "style")
    write_style(Drt.read(edited), tmp_path / "style", overwrite=True)


def test_the_learn_command_writes_the_style(edited, tmp_path, capsys):
    out = tmp_path / "mine"
    assert main(["learn", str(edited), "--out", str(out), "--fps", "60"]) == 0
    assert (out / "style.json").exists()
    assert "style.json" in capsys.readouterr().out


def test_the_learn_command_reports_a_bad_file(tmp_path, capsys):
    bad = tmp_path / "bad.drt"
    bad.write_bytes(b"not a zip")
    assert main(["learn", str(bad), "--out", str(tmp_path / "o")]) == 1
    assert "not a zip" in capsys.readouterr().err


def test_a_timeline_without_clips_is_refused(tmp_path):
    drt = Drt.read(BASE)
    for item in drt.video_tracks[0].items:
        drt.video_tracks[0].remove(item)
    with pytest.raises(DrtError):
        learn(drt)
