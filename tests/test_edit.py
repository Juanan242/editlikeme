import json
import re
import uuid
import zipfile
from pathlib import Path

import pytest

from editlikeme.cli import main
from editlikeme.drt import Drt, ItemKind
from editlikeme.edit import build_edit, write_edit
from editlikeme.markers import timecode
from editlikeme.plan import Plan, PlanError, load_plan
from editlikeme.style import write_style

BASE = Path(__file__).parent / "fixtures" / "base.drt"
ORIGIN = 216000

PLAN = {
    "format": 1,
    "remove": [{"start": 1.0, "end": 2.0}],
    "mute": [{"start": 4.0, "end": 4.5}],
    "mute_track": "A2",
    "transitions": [{"name": "Empujar", "at": 3.0}],
    "titles": [{"text": "HELLO", "start": 0.5, "duration": 1.0}],
    "overlays": [{"name": "clip01.mkv", "start": 4.0}],
    "outro": {"transition": "Empujar"},
    "markers": [
        {"time": 4.0, "note": "is this cut right?", "kind": "doubt"},
        {"time": 0.5, "note": "check the title", "kind": "title"},
    ],
}


@pytest.fixture
def style(edited, tmp_path) -> Path:
    write_style(Drt.read(edited), tmp_path / "style", fps=60)
    return tmp_path / "style"


def relative(items):
    return [(i.start - ORIGIN, i.duration) for i in items]


def raw_timeline(*, free_sound_track=True):
    """The raw fixture; its A2 is left empty so transition sounds have room."""
    raw = Drt.read(BASE)
    if free_sound_track:
        sounds = raw.audio_tracks[1]
        for item in sounds.items:
            sounds.remove(item)
    return raw


def build(plan=PLAN, style_dir=None, *, free_sound_track=True, **kwargs):
    raw = raw_timeline(free_sound_track=free_sound_track)
    return build_edit(raw, Plan.from_dict(plan), style_dir, **kwargs)


def test_the_plan_is_applied_to_the_raw_timeline(style):
    result = build(style_dir=style)
    v1, v2 = result.drt.video_tracks
    clips = [i for i in v1 if i.kind == ItemKind.VIDEO_CLIP]
    assert relative(clips) == [(0, 60), (60, 60), (120, 180), (300, 60)]  # cut, then the outro
    (push, outro_push) = [i for i in v1 if i.kind == ItemKind.TRANSITION]
    assert relative([push, outro_push]) == [(105, 30), (285, 30)]
    titles = [i for i in v2 if i.kind == ItemKind.TITLE]
    assert relative(titles) == [(30, 60)]
    overlays = [i for i in v2 if i.kind == ItemKind.VIDEO_CLIP]
    assert relative(overlays) == [(180, 90)]
    assert result.warnings == []


def test_the_sound_of_the_transition_comes_with_it(style):
    result = build(style_dir=style)
    sounds = [i for i in result.drt.audio_tracks[1] if i.duration == 40]
    assert [i.start - ORIGIN for i in sounds] == [105]  # the outro fade has no sound of its own


def test_a_sound_goes_to_a_new_track_when_its_track_is_taken(style):
    result = build(style_dir=style, free_sound_track=False)
    a1, a2, a3 = result.drt.audio_tracks
    assert relative(a2) == [(0, 60), (60, 120), (210, 90)]
    assert relative(a3) == [(105, 40)]
    assert result.warnings == []


def test_missing_tracks_are_added_to_a_raw_timeline_with_only_one(style, tmp_path):
    raw = raw_timeline()
    vector = raw._root.find("VideoTrackVec")
    vector.remove(list(vector)[1])  # a raw timeline often has only V1
    result = build_edit(raw, Plan.from_dict(PLAN), style)
    paths = write_edit(result, tmp_path / "out")
    again = Drt.read(paths[0])
    v1, v2 = again.video_tracks
    assert [i.kind for i in v2] == [ItemKind.TITLE, ItemKind.VIDEO_CLIP]
    ids = [e.get("DbId") for e in again._root.iter() if e.get("DbId")]
    assert len(ids) == len(set(ids))


def test_a_title_is_not_put_on_top_of_another(style):
    title = {"text": "A", "start": 0.5, "duration": 1.0}
    with pytest.raises(PlanError, match="on top of another"):
        build({"format": 1, "titles": [title, {**title, "start": 1.0}]}, style)


def test_a_mute_leaves_a_gap_only_on_its_track(style):
    plan = {**PLAN, "transitions": [], "outro": None, "mute": [{"start": 5.0, "end": 5.5}]}
    result = build(plan, style, free_sound_track=False)
    assert relative(result.drt.audio_tracks[1]) == [(0, 60), (60, 180), (270, 30)]
    assert relative(result.drt.audio_tracks[0]) == [(0, 60), (60, 60), (120, 180)]
    assert result.summary["muted"] == 1


def test_markers_land_where_the_moments_end_up_after_the_cuts(style, tmp_path):
    result = build(style_dir=style)
    assert sorted(result.markers) == [
        (ORIGIN + 30, "check the title", "title"),
        (ORIGIN + 180, "is this cut right?", "doubt"),
    ]
    write_edit(result, tmp_path / "out")
    edl = (tmp_path / "out" / "markers.edl").read_text(encoding="utf-8")
    assert "01:00:00:30 01:00:00:31" in edl
    assert "01:00:03:00" in edl
    assert "|C:ResolveColorYellow |M:is this cut right? |D:1" in edl
    assert "|C:ResolveColorGreen |M:check the title |D:1" in edl


def test_the_output_is_written_and_reads_back(style, tmp_path):
    result = build(style_dir=style)
    paths = write_edit(result, tmp_path / "out")
    assert [p.name for p in paths] == ["edited.drt", "markers.edl"]
    again = Drt.read(paths[0])
    assert [len(t) for t in again.tracks] == [len(t) for t in result.drt.tracks]


def test_the_raw_timeline_is_not_overwritten(style, tmp_path):
    before = BASE.read_bytes()
    result = build(style_dir=style)
    write_edit(result, tmp_path / "out")
    assert BASE.read_bytes() == before
    with pytest.raises(FileExistsError):
        write_edit(result, tmp_path / "out")
    write_edit(result, tmp_path / "out", overwrite=True)


def test_without_markers_no_edl_is_written(style, tmp_path):
    result = build({"format": 1, "remove": [{"start": 1.0, "end": 2.0}]}, style)
    assert [p.name for p in write_edit(result, tmp_path / "out")] == ["edited.drt"]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"remove": [{"start": 1, "end": 3}, {"start": 2, "end": 4}]}, "overlap"),
        ({"remove": [{"start": 3, "end": 2}]}, "after the start"),
        ({"transitions": [{"name": "Star Wipe", "at": 1.0}]}, "no transition"),
        ({"titles": [{"text": " ", "start": 1, "duration": 1}]}, "no text"),
        ({"titles": [{"text": "A", "start": 1, "duration": 0}]}, "more than zero"),
        ({"overlays": [{"name": "nope.gif", "start": 1}]}, "no overlay"),
        ({"markers": [{"time": 1, "note": "x", "kind": "loud"}]}, "unknown marker kind"),
        ({"mute": [{"start": 1, "end": 2}]}, "mute_track"),
        ({"mute": [{"start": 1, "end": 2}], "mute_track": "A9"}, "A9"),
        ({"remove": [{"start": 1, "end": 99}]}, "after the end"),
        ({"colour": "red"}, "unknown keys"),
        ({"format": 2}, "format"),
    ],
)
def test_a_bad_plan_gives_a_clear_error(style, change, message):
    plan = {"format": 1, **change}
    if "format" in change:
        plan["format"] = change["format"]
    with pytest.raises(PlanError, match=message):
        build(plan, style)


def test_the_analysis_must_match_the_raw_timeline(style):
    with pytest.raises(PlanError, match="same footage"):
        build({"format": 1}, style, duration=100.0)
    build({"format": 1}, style, duration=6.0)


def test_a_missing_style_says_to_learn_first(tmp_path):
    with pytest.raises(PlanError, match="learn"):
        build({"format": 1}, tmp_path)


def test_a_plan_file_must_be_valid_json(tmp_path):
    bad = tmp_path / "plan.json"
    bad.write_text("{nope", encoding="utf-8")
    with pytest.raises(PlanError, match="not valid JSON"):
        load_plan(bad)
    with pytest.raises(PlanError, match="does not exist"):
        load_plan(tmp_path / "missing.json")


def test_timecodes():
    assert timecode(216000, 60) == "01:00:00:00"
    assert timecode(216000 + 61, 60) == "01:00:01:01"
    assert timecode(25 * 3600 + 24, 25) == "01:00:00:24"


def test_the_edit_command_end_to_end(style, tmp_path, capsys):
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps(PLAN), encoding="utf-8")
    out = tmp_path / "out"
    code = main(["edit", str(BASE), "--plan", str(plan), "--style", str(style), "--out", str(out)])
    assert code == 0
    assert (out / "edited.drt").exists() and (out / "markers.edl").exists()
    assert "edited.drt" in capsys.readouterr().out


def test_the_edit_command_reports_a_bad_plan(style, tmp_path, capsys):
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({"format": 1, "transitions": [{"name": "X", "at": 1}]}))
    code = main(
        ["edit", str(BASE), "--plan", str(plan), "--style", str(style), "--out", str(tmp_path)]
    )
    assert code == 1
    assert "no transition" in capsys.readouterr().err


def with_new_media_ids(source, target, *, unique=False):
    """A copy of a timeline as another export (or project) would name its media."""
    with zipfile.ZipFile(source) as archive:
        entries = {name: archive.read(name) for name in archive.namelist()}
    pool = entries["MediaPool/Master/MpFolder.xml"]
    tags = [rb'Clip DbId="([^"]+)"']
    if unique:
        tags.append(rb"<UniqueMediaPoolItemId>([^<]+)</UniqueMediaPoolItemId>")
    for old in {found for tag in tags for found in re.findall(tag, pool)}:
        new = str(uuid.uuid4()).encode()
        entries = {name: data.replace(old, new) for name, data in entries.items()}
    with zipfile.ZipFile(target, "w") as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return Drt.read(target)


def unlisted_media(path):
    """Media ids used on the timeline that the file's media pool does not list."""
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        timeline = next(n for n in names if n.startswith("SeqContainer/"))
        used = re.findall(rb"<MediaRef>([^<]+)</MediaRef>", archive.read(timeline))
        pool = archive.read("MediaPool/Master/MpFolder.xml")
    return {ref for ref in used if b'Clip DbId="' + ref + b'"' not in pool}


def test_media_of_the_style_is_found_in_a_later_export(style, tmp_path):
    raw = with_new_media_ids(BASE, tmp_path / "raw.drt")
    paths = write_edit(build_edit(raw, Plan.from_dict(PLAN), style), tmp_path / "out")
    assert unlisted_media(paths[0]) == set()


def test_media_of_the_style_travels_to_another_project(style, tmp_path):
    raw = with_new_media_ids(BASE, tmp_path / "raw.drt", unique=True)
    result = build_edit(raw, Plan.from_dict(PLAN), style)
    paths = write_edit(result, tmp_path / "out")
    assert unlisted_media(paths[0]) == set()
    assert result.warnings == []
    with zipfile.ZipFile(paths[0]) as archive:
        pool = archive.read("MediaPool/Master/MpFolder.xml")
    folder = re.search(rb'<Sm2MpFolder DbId="([^"]+)"', pool).group(1)
    assert set(re.findall(rb"<MpFolder>([^<]+)</MpFolder>", pool)) == {folder}


def test_a_clip_left_too_short_is_reported(style):
    plan = {"format": 1, "remove": [{"start": 0.05, "end": 1.0}]}
    result = build(plan, style)
    assert any("only 3 frame(s)" in warning for warning in result.warnings)
