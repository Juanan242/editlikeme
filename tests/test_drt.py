import hashlib
import zipfile
from pathlib import Path

import pytest

from editlikeme.drt import Drt, DrtError, ItemKind, parse_frames

FIXTURES = Path(__file__).parent / "fixtures"
BASE = FIXTURES / "base.drt"
TRANSITION_TITLE = FIXTURES / "transition_title.drt"
ORIGIN = 216000  # 01:00:00:00 at 60 fps


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def zip_entries(path: Path) -> list[tuple[str, bytes]]:
    with zipfile.ZipFile(path) as archive:
        return [(info.filename, archive.read(info)) for info in archive.infolist()]


def sequence_name(path: Path) -> str:
    return next(n for n, _ in zip_entries(path) if n.startswith("SeqContainer/"))


def edit_sequence(source: Path, target: Path, old: str, new: str) -> Path:
    """Copy a fixture with one text replacement in its timeline XML."""
    with zipfile.ZipFile(source) as archive, zipfile.ZipFile(target, "w") as out:
        for info in archive.infolist():
            data = archive.read(info)
            if info.filename.startswith("SeqContainer/"):
                text = data.decode("utf-8")
                assert old in text
                data = text.replace(old, new, 1).encode("utf-8")
            out.writestr(info.filename, data, compress_type=zipfile.ZIP_DEFLATED)
    return target


def minimal_drt(path: Path, tracks: str) -> Path:
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\r\n'
        '<!--DbAppVer="1.2.3" DbPrjVer="17"-->\r\n'
        '<Sm2SequenceContainer DbId="a">\r\n'
        f"{tracks}\r\n"
        "</Sm2SequenceContainer>\r\n"
    )
    with zipfile.ZipFile(path, "w") as out:
        out.writestr("SeqContainer/a.xml", xml)
        out.writestr("project.xml", "<not><valid::xml>")
    return path


# --- reading ---------------------------------------------------------------


def test_reads_tracks_and_clips_of_a_plain_timeline():
    drt = Drt.read(BASE)
    assert [t.label for t in drt.video_tracks] == ["V1", "V2"]
    assert drt.video_tracks[1].items == []
    assert [t.label for t in drt.audio_tracks] == ["A1", "A2"]
    v1, a1, a2 = drt.video_tracks[0], drt.audio_tracks[0], drt.audio_tracks[1]
    assert [(i.kind, i.name, i.start, i.duration) for i in v1] == [
        (ItemKind.VIDEO_CLIP, "clip01.mkv", ORIGIN, 180),
        (ItemKind.VIDEO_CLIP, "clip02.mkv", ORIGIN + 180, 180),
    ]
    assert [i.kind for i in a1] == [ItemKind.AUDIO_CLIP] * 2
    assert [(i.name, i.duration) for i in a2] == [("audio01.wav", 360)]


def test_reads_clip_details():
    clip = Drt.read(BASE).video_tracks[0].items[0]
    assert clip.media_path == r"C:\media\clip01.mkv"
    assert clip.media_ref
    assert clip.source_fps == 60.0
    assert clip.end == ORIGIN + 180
    assert clip.source_in is None or clip.source_in >= 0


def test_reads_version_and_origin():
    drt = Drt.read(BASE)
    assert drt.version == "21.0.2.0004"
    assert drt.origin == ORIGIN


def test_reads_transition_and_title():
    drt = Drt.read(TRANSITION_TITLE)
    v1, v2 = drt.video_tracks
    transition = next(i for i in v1 if i.kind == ItemKind.TRANSITION)
    assert (transition.pretty_type, transition.start, transition.duration) == (
        "Push",
        ORIGIN + 165,
        30,
    )
    assert [i.kind for i in v1] == [
        ItemKind.VIDEO_CLIP,
        ItemKind.TRANSITION,
        ItemKind.VIDEO_CLIP,
    ]
    (title,) = list(v2)
    assert title.kind == ItemKind.TITLE
    assert (title.name, title.start, title.duration) == ("Black Border", ORIGIN + 30, 240)


def test_files_that_are_not_valid_xml_do_not_stop_reading():
    drt = Drt.read(BASE)
    assert "project.xml" in drt.entry_names


def test_empty_track_has_no_items(tmp_path):
    path = minimal_drt(
        tmp_path / "empty.drt",
        "<VideoTrackVec><Element><Sm2TiTrack DbId='t'><Items/></Sm2TiTrack>"
        "</Element></VideoTrackVec>",
    )
    (track,) = Drt.read(path).video_tracks
    assert track.items == []


def test_unknown_items_are_kept_as_other(tmp_path):
    path = minimal_drt(
        tmp_path / "other.drt",
        "<VideoTrackVec><Element><Sm2TiTrack DbId='t'><Items><Element>"
        "<Sm2TiFuture DbId='x'><Name>mystery</Name><Start>5</Start></Sm2TiFuture>"
        "</Element></Items></Sm2TiTrack></Element></VideoTrackVec>",
    )
    (item,) = Drt.read(path).video_tracks[0]
    assert item.kind == ItemKind.OTHER
    assert (item.name, item.start) == ("mystery", 5)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("727", (727, None)),
        ("727|00f0ffffffffef3f", (727, "00f0ffffffffef3f")),
        ("-3", (-3, None)),
        ("", None),
        (None, None),
    ],
)
def test_parse_frames(text, expected):
    assert parse_frames(text) == expected


def test_parse_frames_rejects_garbage():
    with pytest.raises(DrtError):
        parse_frames("12 frames")


@pytest.mark.parametrize("fixture", [BASE, TRANSITION_TITLE])
def test_rejects_files_that_are_not_timelines(fixture, tmp_path):
    not_zip = tmp_path / "x.drt"
    not_zip.write_text("hello")
    with pytest.raises(DrtError):
        Drt.read(not_zip)
    no_sequence = tmp_path / "y.drt"
    with zipfile.ZipFile(no_sequence, "w") as out:
        out.writestr("project.xml", "<a/>")
    with pytest.raises(DrtError):
        Drt.read(no_sequence)


# --- round trip ------------------------------------------------------------


@pytest.mark.parametrize("fixture", [BASE, TRANSITION_TITLE])
def test_round_trip_keeps_every_file_identical(fixture, tmp_path):
    out = Drt.read(fixture).save(tmp_path / "copy.drt")
    assert zip_entries(out) == zip_entries(fixture)


@pytest.mark.parametrize("fixture", [BASE, TRANSITION_TITLE])
def test_serializer_reproduces_what_davinci_writes(fixture):
    """Even after a change is made and undone, the XML is the one DaVinci wrote."""
    drt = Drt.read(fixture)
    original = drt.to_bytes()
    clip = drt.video_tracks[0].items[0]
    clip.start = clip.start
    assert drt.is_modified
    assert drt.to_bytes() == original


def test_changing_a_value_changes_only_that_value(tmp_path):
    drt = Drt.read(BASE)
    drt.video_tracks[0].items[0].duration = 150
    out = drt.save(tmp_path / "changed.drt")

    changed = Drt.read(out)
    assert [i.duration for i in changed.video_tracks[0]] == [150, 180]
    assert [i.start for i in changed.video_tracks[0]] == [ORIGIN, ORIGIN + 180]
    assert [i.duration for i in changed.audio_tracks[1]] == [360]

    before = dict(zip_entries(BASE))
    after = dict(zip_entries(out))
    name = sequence_name(BASE)
    assert list(after) == list(before)
    assert {n for n in before if before[n] != after[n]} == {name}
    old = before[name].decode("utf-8")
    new = after[name].decode("utf-8")
    assert new == old.replace("<Duration>180</Duration>", "<Duration>150</Duration>", 1)


# --- fractions of a frame --------------------------------------------------


def fractional(tmp_path: Path) -> Path:
    return edit_sequence(
        BASE,
        tmp_path / "fraction.drt",
        "<Duration>180</Duration>",
        "<Duration>180|00f0ffffffffef3f</Duration>",
    )


def test_fraction_is_read_as_its_whole_part(tmp_path):
    drt = Drt.read(fractional(tmp_path))
    assert drt.video_tracks[0].items[0].duration == 180


def test_fraction_survives_an_unmodified_round_trip(tmp_path):
    path = fractional(tmp_path)
    out = Drt.read(path).save(tmp_path / "copy.drt")
    assert zip_entries(out) == zip_entries(path)


def test_fraction_is_kept_when_other_values_change(tmp_path):
    drt = Drt.read(fractional(tmp_path))
    drt.video_tracks[0].items[1].start = ORIGIN + 200
    out = drt.save(tmp_path / "copy.drt")
    text = dict(zip_entries(out))[sequence_name(BASE)].decode("utf-8")
    assert "<Duration>180|00f0ffffffffef3f</Duration>" in text


def test_fraction_is_dropped_when_the_value_itself_changes(tmp_path):
    drt = Drt.read(fractional(tmp_path))
    drt.video_tracks[0].items[0].duration = 170
    out = drt.save(tmp_path / "copy.drt")
    text = dict(zip_entries(out))[sequence_name(BASE)].decode("utf-8")
    assert "00f0ffffffffef3f" not in text
    assert Drt.read(out).video_tracks[0].items[0].duration == 170


# --- safety ----------------------------------------------------------------


def test_reading_and_saving_never_changes_the_source(tmp_path):
    source = tmp_path / "source.drt"
    source.write_bytes(BASE.read_bytes())
    before = sha(source)
    drt = Drt.read(source)
    drt.video_tracks[0].items[0].duration = 1
    drt.save(tmp_path / "other.drt")
    assert sha(source) == before


def test_refuses_to_overwrite_the_source(tmp_path):
    source = tmp_path / "source.drt"
    source.write_bytes(BASE.read_bytes())
    drt = Drt.read(source)
    with pytest.raises(DrtError):
        drt.save(source, overwrite=True)
    with pytest.raises(DrtError):
        drt.save(tmp_path / "." / "source.drt", overwrite=True)
    assert sha(source) == sha(BASE)


def test_refuses_to_overwrite_another_file_unless_asked(tmp_path):
    target = tmp_path / "target.drt"
    target.write_text("keep me")
    drt = Drt.read(BASE)
    with pytest.raises(FileExistsError):
        drt.save(target)
    assert target.read_text() == "keep me"
    drt.save(target, overwrite=True)
    assert zip_entries(target) == zip_entries(BASE)


def test_failed_save_leaves_no_partial_file(tmp_path):
    drt = Drt.read(BASE)
    missing = tmp_path / "no-such-folder" / "out.drt"
    with pytest.raises(OSError):
        drt.save(missing)
    assert not missing.exists()
    assert list(tmp_path.glob("**/*.part")) == []


def test_tags_with_two_colons_are_read_and_written_back(tmp_path):
    # DaVinci writes tags like this when clips have grade versions.
    path = minimal_drt(
        tmp_path / "versions.drt",
        "<VideoTrackVec><Element><Sm2TiTrack DbId='t'><Items><Element><Sm2TiVideoClip DbId='c'>"
        "<Start>0</Start><Duration>10</Duration>"
        "<ListMgt::LmVersionTable DbId='v'><A::B::C/><Note>a::b</Note></ListMgt::LmVersionTable>"
        "</Sm2TiVideoClip></Element></Items></Sm2TiTrack></Element></VideoTrackVec>",
    )
    drt = Drt.read(path)
    drt.video_tracks[0].items[0].duration = 5
    written = drt.to_bytes().decode("utf-8")
    assert '<ListMgt::LmVersionTable DbId="v">' in written
    assert "</ListMgt::LmVersionTable>" in written
    assert "<A::B::C/>" in written
    assert "<Note>a::b</Note>" in written
    assert "_dc_" not in written
    assert Drt.read(drt.save(tmp_path / "out.drt")).video_tracks[0].items[0].duration == 5
