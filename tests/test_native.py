import zlib
from pathlib import Path

import pytest

from editlikeme.drt import Drt, DrtError, ItemKind
from editlikeme.native import Template, add_title, add_transition
from editlikeme.titles import get_title_text, set_title

FIXTURES = Path(__file__).parent / "fixtures"
BASE = FIXTURES / "base.drt"
TEMPLATE = FIXTURES / "transition_title.drt"
ORIGIN = 216000


def relative(item):
    return item.start - ORIGIN, item.duration


def test_the_template_lists_its_transitions_and_titles_by_name():
    template = Template.read(TEMPLATE)
    assert len(template.transitions) == 1
    assert template.titles == ["Black Border"]


def test_a_transition_is_added_centered_on_the_cut():
    drt, template = Drt.read(BASE), Template.read(TEMPLATE)
    name = template.transitions[0]
    new = add_transition(drt, template, name, 180)
    assert new.kind == ItemKind.TRANSITION
    assert new.pretty_type == "Push"
    assert relative(new) == (165, 30)
    assert [relative(i) for i in drt.video_tracks[0]] == [(0, 180), (165, 30), (180, 180)]


def test_a_transition_is_found_by_its_internal_type_too():
    drt, template = Drt.read(BASE), Template.read(TEMPLATE)
    assert add_transition(drt, template, "push", 180).pretty_type == "Push"


def test_a_transition_can_start_at_the_cut_and_have_another_length():
    drt, template = Drt.read(BASE), Template.read(TEMPLATE)
    new = add_transition(drt, template, template.transitions[0], 300, duration=20, centered=False)
    assert relative(new) == (300, 20)


def test_a_cloned_item_has_its_own_ids_and_keeps_the_rest():
    drt, template = Drt.read(BASE), Template.read(TEMPLATE)
    original = template.transition(template.transitions[0])
    new = add_transition(drt, template, template.transitions[0], 180)
    assert new.element.get("DbId") != original.element.get("DbId")
    keep = ("PrettyType", "Name", "FieldsBlob")
    assert [new.element.findtext(t) for t in keep] == [original.element.findtext(t) for t in keep]
    ids = [e.get("DbId") for e in drt._root.iter() if e.get("DbId")]
    assert len(ids) == len(set(ids))


def test_a_title_is_added_with_new_text_and_length():
    drt, template = Drt.read(BASE), Template.read(TEMPLATE)
    new = add_title(drt, template, "HELLO THERE", 30, 90)
    assert new.kind == ItemKind.TITLE
    assert new.name == "Black Border"
    assert relative(new) == (30, 90)
    assert get_title_text(new) == "HELLO THERE"
    assert [relative(i) for i in drt.video_tracks[1]] == [(30, 90)]


def test_title_text_survives_saving_and_reading(tmp_path):
    drt, template = Drt.read(BASE), Template.read(TEMPLATE)
    add_title(drt, template, '¿QUÉ TAL, "AMIGO"? C:\\x', 0, 60)
    again = Drt.read(drt.save(tmp_path / "t.drt"))
    (title,) = [i for i in again.video_tracks[1]]
    assert get_title_text(title) == '¿QUÉ TAL, "AMIGO"? C:\\x'


def test_the_template_title_text_can_be_read():
    template = Template.read(TEMPLATE)
    assert get_title_text(template.title()) == "Sample title"


def test_changing_the_text_leaves_the_style_alone():
    template = Template.read(TEMPLATE)
    drt = Drt.read(BASE)
    new = add_title(drt, template, "OTHER", 0, 60)
    from editlikeme.titles import _open

    _, _, before = _open(template.title())
    _, comp, after = _open(new)
    assert (
        before.replace("Sample title", "OTHER").replace(
            "GlobalOut = Input { Value = 239, }", "GlobalOut = Input { Value = 59, }"
        )
        == after
    )
    assert "GlobalEnd = 59" in comp and "RenderRange = { 0, 59 }" in comp


def test_the_length_of_a_title_can_change_later():
    drt, template = Drt.read(BASE), Template.read(TEMPLATE)
    title = add_title(drt, template, "A", 0, 60)
    set_title(title, duration=120)
    assert title.duration == 120
    assert get_title_text(title) == "A"


def test_the_template_is_not_changed_by_cloning():
    template = Template.read(TEMPLATE)
    before = template.drt.to_bytes()
    add_title(Drt.read(BASE), template, "X", 0, 30)
    assert template.drt.to_bytes() == before
    assert not template.drt.is_modified


def test_unknown_names_and_tracks_are_refused():
    drt, template = Drt.read(BASE), Template.read(TEMPLATE)
    with pytest.raises(DrtError, match="no transition"):
        add_transition(drt, template, "Star Wipe", 180)
    with pytest.raises(DrtError, match="no title"):
        add_title(drt, template, "X", 0, 30, style="Nope")
    with pytest.raises(DrtError, match="no track"):
        add_title(drt, template, "X", 0, 30, track="V9")


def test_a_title_text_that_that_is_not_unicode_is_refused():
    drt, template = Drt.read(BASE), Template.read(TEMPLATE)
    with pytest.raises(DrtError):
        add_title(drt, template, "\ud800", 0, 30)


def test_only_titles_have_text():
    drt = Drt.read(BASE)
    with pytest.raises(DrtError, match="not a title"):
        get_title_text(drt.video_tracks[0].items[0])


def test_accents_are_stored_as_utf8():
    drt = Drt.read(BASE)
    add_title(drt, Template.read(TEMPLATE), "FUSIÓN", 0, 60)
    title = next(i for t in drt.video_tracks for i in t if i.kind == ItemKind.TITLE)
    raw = bytes.fromhex(next(title.element.iter("CompositionBA")).text)
    data = zlib.decompress(raw[4:])
    inner = data[data.index(b"\x00", data.index(b"Composition {")) + 5 :]
    assert "FUSIÓN".encode() in zlib.decompress(inner)
