import json
from pathlib import Path

import pytest

from editlikeme.cli import main
from editlikeme.drt import Drt, ItemKind
from editlikeme.markers import write_edl
from editlikeme.native import Template, add_title, add_transition
from editlikeme.review import read_markers, review
from editlikeme.ripple import ripple_cut
from editlikeme.rules import RulesError, add_rule, load_rules
from editlikeme.titles import set_title

FIXTURES = Path(__file__).parent / "fixtures"
ORIGIN = 216000


def version() -> Drt:
    """An edit: two clips with a transition, a title, an overlay and a sound."""
    drt = Drt.read(FIXTURES / "base.drt")
    template = Template.read(FIXTURES / "transition_title.drt")
    add_transition(drt, template, "Empujar", 180)
    add_title(drt, template, "HELLO", 30, 60)
    drt.video_tracks[1].add_copy_of(drt.video_tracks[0].items[0], start=ORIGIN + 240, duration=30)
    return drt


def with_sound() -> Drt:
    drt = version()
    sounds = drt.audio_tracks[1]
    clip = drt.audio_tracks[0].items[0]
    sounds.remove(sounds.items[0])
    sounds.add_copy_of(clip, start=ORIGIN + 165, duration=20)
    return drt


def kinds(result):
    return sorted((c["kind"], c["track"]) for c in result["changes"])


def items(drt, kind):
    return [(t, i) for t in drt.video_tracks for i in t if i.kind == kind]


def test_an_untouched_edit_has_no_changes():
    result = review(version(), version())
    assert result["changes"] == []
    assert result["summary"] == ["Nothing changed: the edit was kept as it was."]


def test_a_long_removal_is_important_and_located():
    final = version()
    ripple_cut(final, [(200, 320)])
    result = review(version(), final)
    removed = [c for c in result["changes"] if c["kind"] == "removed"]
    assert [(c["at"], c["seconds"], c["important"]) for c in removed] == [(3.33, 2.0, True)]
    assert "Removed 2.0 s of footage at 0:03.33" in result["summary"]


def test_a_short_removal_is_a_moved_cut():
    final = version()
    ripple_cut(final, [(330, 360)])
    result = review(version(), final)
    (moved,) = [c for c in result["changes"] if c["kind"] == "cut_moved"]
    assert moved["seconds"] == 0.5
    assert not [c for c in result["changes"] if c["kind"] == "removed"]


def test_footage_brought_back_is_found():
    edited = version()
    ripple_cut(edited, [(200, 320)])
    result = review(edited, version())
    assert [c["seconds"] for c in result["changes"] if c["kind"] == "restored"] == [2.0]


def test_silenced_audio_is_reported_on_its_own_track():
    final = version()
    ripple_cut(final, mutes=[(240, 360)], mute_track="A1")
    result = review(version(), final)
    assert kinds(result) == [("silenced", "A1")]
    assert result["changes"][0]["seconds"] == 2.0
    assert [c["kind"] for c in review(final, version())["changes"]] == ["unsilenced"]


def test_transitions_changed_removed_and_added():
    longer = version()
    (_, push) = items(longer, ItemKind.TRANSITION)[0]
    push.duration = 50
    push.start = ORIGIN + 155
    (change,) = review(version(), longer)["changes"]
    assert change["kind"] == "transition_changed"
    assert "length 0.50 s became 0.83 s" in change["summary"]

    without = version()
    track, push = items(without, ItemKind.TRANSITION)[0]
    track.remove(push)
    assert kinds(review(version(), without)) == [("transition_removed", "V1")]
    assert kinds(review(without, version())) == [("transition_added", "V1")]


def test_title_text_changes_and_titles_removed():
    renamed = version()
    set_title(items(renamed, ItemKind.TITLE)[0][1], text="HI ALL")
    (change,) = review(version(), renamed)["changes"]
    assert change["kind"] == "title_changed"
    assert "'HELLO' became 'HI ALL'" in change["summary"]

    without = version()
    track, title = items(without, ItemKind.TITLE)[0]
    track.remove(title)
    assert kinds(review(version(), without)) == [("title_removed", "V2")]


def test_an_overlay_moved_elsewhere_is_removed_and_added():
    final = version()
    overlay = [i for i in final.video_tracks[1] if i.kind == ItemKind.VIDEO_CLIP][0]
    overlay.start = ORIGIN + 100
    assert kinds(review(version(), final)) == [("overlay_added", "V2"), ("overlay_removed", "V2")]


def test_a_sound_effect_removed_is_found():
    final = with_sound()
    sounds = final.audio_tracks[1]
    sounds.remove(sounds.items[0])
    assert kinds(review(with_sound(), final)) == [("sound_removed", "A2")]


def test_markers_say_whether_something_changed_near_them(tmp_path):
    edl = write_edl(
        [(ORIGIN + 200, "is this right?", "doubt"), (ORIGIN + 10, "title", "title")],
        60,
        tmp_path / "markers.edl",
    )
    markers = read_markers(edl, 60)
    assert markers == [(ORIGIN + 10, "title"), (ORIGIN + 200, "is this right?")]
    final = version()
    ripple_cut(final, [(200, 320)])
    result = review(version(), final, markers=markers)
    assert [(m["note"], m["changed_nearby"]) for m in result["markers"]] == [
        ("title", False),
        ("is this right?", True),
    ]


def test_rules_are_saved_and_read_back(tmp_path):
    assert load_rules(tmp_path) == []
    add_rule(tmp_path, "Keep the reaction after a KO", "it is the best part")
    add_rule(tmp_path, "No subtitles after the intro")
    rules = add_rule(tmp_path, "No subtitles after the intro", "too busy")
    assert [(r["rule"], r["why"]) for r in rules] == [
        ("Keep the reaction after a KO", "it is the best part"),
        ("No subtitles after the intro", "too busy"),
    ]
    assert load_rules(tmp_path) == rules


def test_bad_rules_are_refused(tmp_path):
    with pytest.raises(RulesError, match="empty"):
        add_rule(tmp_path, "  ")
    with pytest.raises(RulesError, match="learn"):
        add_rule(tmp_path / "nope", "x")
    (tmp_path / "rules.json").write_text("{}", encoding="utf-8")
    with pytest.raises(RulesError, match="not a valid rules file"):
        load_rules(tmp_path)


def test_the_review_and_remember_commands(tmp_path, capsys):
    edited = version().save(tmp_path / "edited.drt")
    final = version()
    ripple_cut(final, [(200, 320)])
    final_path = final.save(tmp_path / "final.drt")
    out = tmp_path / "out"
    assert main(["review", str(edited), str(final_path), "--out", str(out)]) == 0
    assert "Removed 2.0 s" in capsys.readouterr().out
    assert json.loads((out / "review.json").read_text(encoding="utf-8"))["changes"]
    assert main(["remember", "Trim harder", "--why", "slow", "--style", str(tmp_path)]) == 0
    assert load_rules(tmp_path)[0]["rule"] == "Trim harder"


def test_edit_shows_the_rules(edited, tmp_path, capsys):
    from editlikeme.style import write_style

    write_style(Drt.read(edited), tmp_path / "style", fps=60)
    add_rule(tmp_path / "style", "Trim harder", "slow")
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({"format": 1}), encoding="utf-8")
    code = main(
        [
            "edit",
            str(FIXTURES / "base.drt"),
            "--plan",
            str(plan),
            "--style",
            str(tmp_path / "style"),
            "--out",
            str(tmp_path / "out"),
        ]
    )
    assert code == 0
    assert "rule: Trim harder (why: slow)" in capsys.readouterr().out


def test_the_same_file_twice_in_the_media_pool_is_one_source():
    final = version()
    for track in final.tracks:
        for item in track:
            node = item.element.find("MediaRef")
            if node is not None and node.text:
                node.text = "another-id-for-the-same-file"
    assert review(version(), final)["changes"] == []
