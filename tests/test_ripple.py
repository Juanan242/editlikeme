from pathlib import Path

import pytest

from editlikeme.drt import Drt, DrtError, ItemKind
from editlikeme.ripple import ripple_cut

FIXTURES = Path(__file__).parent / "fixtures"
BASE = FIXTURES / "base.drt"
TRANSITION_TITLE = FIXTURES / "transition_title.drt"


def spans(drt, label):
    """(name, start, duration) of the items on a track, start relative to the origin."""
    track = next(t for t in drt.tracks if t.label == label)
    return [(i.name, i.start - drt.origin_at_read, i.duration) for i in track]


def load(path):
    drt = Drt.read(path)
    drt.origin_at_read = drt.origin
    return drt


def length(drt, label):
    track = next(t for t in drt.tracks if t.label == label)
    return max((i.end for i in track), default=drt.origin_at_read) - drt.origin_at_read


def assert_consistent(drt, expected_length):
    for track in drt.tracks:
        items = [i for i in track if i.kind != ItemKind.TRANSITION]
        items.sort(key=lambda i: i.start)
        for before, after in zip(items, items[1:], strict=False):
            assert before.end <= after.start, f"overlap on {track.label}"
    for label in ("V1", "A1", "A2"):
        assert length(drt, label) == expected_length, label


def test_a_clip_is_split_in_two_and_everything_closes_up():
    drt = load(BASE)
    before = {i.name: i.source_in or 0 for i in drt.video_tracks[0]}
    ripple_cut(drt, [(60, 120)])
    v1 = list(drt.video_tracks[0])
    assert [(i.start - drt.origin_at_read, i.duration) for i in v1] == [
        (0, 60),
        (60, 60),
        (120, 180),
    ]
    first, second = v1[0], v1[1]
    assert first.name == second.name
    assert (first.source_in or 0) == before[first.name]
    assert second.source_in == before[first.name] + 120
    assert first.element.get("DbId") != second.element.get("DbId")
    assert_consistent(drt, 300)


def test_a_cut_at_the_start_moves_everything_left():
    drt = load(BASE)
    ripple_cut(drt, [(0, 90)])
    assert [(s, d) for _, s, d in spans(drt, "V1")] == [(0, 90), (90, 180)]
    assert_consistent(drt, 270)


def test_several_ranges_use_the_timeline_before_cutting():
    drt = load(BASE)
    ripple_cut(drt, [(200, 220), (60, 120)])
    assert [(s, d) for _, s, d in spans(drt, "V1")] == [(0, 60), (60, 60), (120, 20), (140, 140)]
    assert_consistent(drt, 280)


def test_overlapping_ranges_are_joined():
    drt = load(BASE)
    ripple_cut(drt, [(60, 120), (100, 150)])
    assert_consistent(drt, 270)


def test_a_title_crossing_a_cut_is_shortened_not_split():
    drt = load(TRANSITION_TITLE)
    ripple_cut(drt, [(60, 120)])
    titles = [i for t in drt.video_tracks for i in t if i.kind == ItemKind.TITLE]
    assert len(titles) == 1
    assert (titles[0].start - drt.origin_at_read, titles[0].duration) == (30, 180)
    assert_consistent_without_length(drt)


def test_a_title_that_ends_inside_a_cut_is_cut_short():
    drt = load(TRANSITION_TITLE)
    ripple_cut(drt, [(240, 300)])
    (title,) = [i for t in drt.video_tracks for i in t if i.kind == ItemKind.TITLE]
    assert (title.start - drt.origin_at_read, title.duration) == (30, 210)


def test_a_transition_after_a_cut_moves_with_the_clips():
    drt = load(TRANSITION_TITLE)
    ripple_cut(drt, [(0, 60)])
    (push,) = [i for i in drt.video_tracks[0] if i.kind == ItemKind.TRANSITION]
    assert push.start - drt.origin_at_read == 105
    assert push.duration == 30


def test_a_transition_touching_a_cut_is_removed():
    drt = load(TRANSITION_TITLE)
    ripple_cut(drt, [(180, 240)])
    assert not [i for i in drt.video_tracks[0] if i.kind == ItemKind.TRANSITION]
    assert_consistent_without_length(drt)


def test_a_mute_range_leaves_a_gap_on_one_track_only():
    drt = load(BASE)
    ripple_cut(drt, mutes=[(60, 120)], mute_track="A2")
    assert [(s, d) for _, s, d in spans(drt, "A2")] == [(0, 60), (120, 240)]
    assert [(s, d) for _, s, d in spans(drt, "V1")] == [(0, 180), (180, 180)]
    assert length(drt, "A2") == 360


def test_a_mute_and_a_ripple_together():
    drt = load(BASE)
    ripple_cut(drt, [(200, 260)], mutes=[(60, 120)], mute_track="A2")
    assert [(s, d) for _, s, d in spans(drt, "A2")] == [(0, 60), (120, 80), (200, 100)]
    assert_consistent(drt, 300)


def test_cutting_everything_after_a_point_keeps_the_timeline_valid(tmp_path):
    drt = load(BASE)
    ripple_cut(drt, [(300, 360)])
    assert_consistent(drt, 300)
    out = drt.save(tmp_path / "out.drt")
    again = load(out)
    assert length(again, "V1") == 300


def test_the_result_saves_and_reads_back_the_same(tmp_path):
    drt = load(TRANSITION_TITLE)
    ripple_cut(drt, [(60, 120), (240, 300)], mutes=[(0, 30)], mute_track="A2")
    again = load(drt.save(tmp_path / "cut.drt"))
    for label in ("V1", "V2", "A1", "A2"):
        assert spans(again, label) == spans(drt, label)


def test_the_source_file_is_not_changed():
    before = BASE.read_bytes()
    drt = load(BASE)
    ripple_cut(drt, [(60, 120)])
    assert BASE.read_bytes() == before


@pytest.mark.parametrize("bad", [(10, 10), (20, 10), (-5, 10)])
def test_bad_ranges_are_refused(bad):
    with pytest.raises(DrtError):
        ripple_cut(load(BASE), [bad])


def test_a_mute_needs_an_audio_track():
    with pytest.raises(DrtError):
        ripple_cut(load(BASE), mutes=[(0, 10)])
    with pytest.raises(DrtError):
        ripple_cut(load(BASE), mutes=[(0, 10)], mute_track="V1")


def test_no_ranges_changes_nothing():
    drt = load(BASE)
    ripple_cut(drt)
    assert not drt.is_modified


def assert_consistent_without_length(drt):
    for track in drt.tracks:
        items = [i for i in track if i.kind != ItemKind.TRANSITION]
        items.sort(key=lambda i: i.start)
        for before, after in zip(items, items[1:], strict=False):
            assert before.end <= after.start
