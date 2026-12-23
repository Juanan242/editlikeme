"""Read and write DaVinci Resolve timeline exports (``.drt``).

A ``.drt`` is a zip file with three XML files. Only the timeline file
(``SeqContainer/<id>.xml``) is parsed here. It holds the tracks and everything
on them. The other files are kept as they are, byte for byte, because they are
not always valid XML (some tags contain ``::``).

The reader keeps everything it does not model. Reading a file and writing it
back gives the same content, and when nothing was changed the original bytes
are written.

Frame counts are always in frames of the timeline, also for audio. Some values
carry a fraction of a frame (``727|00f0ffffffffef3f``); the whole part is what
this module exposes, and the fraction is kept until the value is changed.
"""

from __future__ import annotations

import copy
import re
import struct
import uuid
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree as ET

__all__ = ["Drt", "DrtError", "Item", "ItemKind", "Track", "parse_frames"]

SEQUENCE_PREFIX = "SeqContainer/"
# DaVinci names some tags like ``ListMgt::LmVersionTable``, which XML parsers
# reject. They are renamed while the file is in memory and restored on write.
_TAG_NAME = re.compile(rb"</?[A-Za-z_][\w.-]*(?:::[\w.-]+)+")
_COLONS = "_dc._"
_POOL_NAME = "MpFolder.xml"
_POOL_MASTER = "MediaPool/Master/" + _POOL_NAME
_POOL_CLIP = re.compile(rb'<(Sm2Mp\w*Clip) DbId="([^"]+)">')
_POOL_UNIQUE = re.compile(rb"<UniqueMediaPoolItemId>([^<]+)</UniqueMediaPoolItemId>")
_FRAMES = re.compile(r"^(-?\d+)(?:\|([0-9a-fA-F]+))?$")


class DrtError(Exception):
    """The file is not a timeline export this module understands."""


def parse_frames(text: str | None) -> tuple[int, str | None] | None:
    """Split a frame value into its whole part and its fraction, if any.

    ``"727"`` gives ``(727, None)`` and ``"727|00f0ffffffffef3f"`` gives
    ``(727, "00f0ffffffffef3f")``. An empty or missing value gives ``None``.
    """
    if text is None or not text.strip():
        return None
    match = _FRAMES.match(text.strip())
    if match is None:
        raise DrtError(f"not a frame count: {text!r}")
    return int(match.group(1)), match.group(2)


class ItemKind:
    """What an item on a track is."""

    VIDEO_CLIP = "video_clip"
    AUDIO_CLIP = "audio_clip"
    TRANSITION = "transition"
    TITLE = "title"
    OTHER = "other"


_KIND_BY_TAG = {
    "Sm2TiVideoClip": ItemKind.VIDEO_CLIP,
    "Sm2TiAudioClip": ItemKind.AUDIO_CLIP,
    "Sm2TiTransition": ItemKind.TRANSITION,
}


class Item:
    """One thing on a track: a clip, a transition or a title.

    Values that are not modelled stay reachable through :attr:`element`.
    """

    def __init__(self, element: ET.Element, drt: Drt, wrapper: ET.Element | None = None) -> None:
        self.element = element
        self._drt = drt
        self._wrapper = wrapper

    def _text(self, tag: str) -> str | None:
        child = self.element.find(tag)
        if child is None or child.text is None or not child.text.strip():
            return None
        return child.text

    def _frames(self, tag: str) -> int | None:
        parsed = parse_frames(self._text(tag))
        return None if parsed is None else parsed[0]

    def _set_frames(self, tag: str, value: int) -> None:
        child = self.element.find(tag)
        if child is None:
            raise DrtError(f"{self.element.tag} has no <{tag}>")
        child.text = str(int(value))
        self._drt._touch()

    @property
    def kind(self) -> str:
        if self.element.tag == "Sm2TiVideoClip" and self.pretty_type == "Fusion Title":
            return ItemKind.TITLE
        return _KIND_BY_TAG.get(self.element.tag, ItemKind.OTHER)

    @property
    def name(self) -> str | None:
        return self._text("Name")

    @property
    def pretty_type(self) -> str | None:
        """Internal type name, for example ``Push`` or ``Fusion Title``."""
        return self._text("PrettyType")

    @property
    def start(self) -> int | None:
        """Position on the timeline, in frames."""
        return self._frames("Start")

    @start.setter
    def start(self, value: int) -> None:
        self._set_frames("Start", value)

    @property
    def duration(self) -> int | None:
        """Length on the timeline, in frames."""
        return self._frames("Duration")

    @duration.setter
    def duration(self, value: int) -> None:
        self._set_frames("Duration", value)

    @property
    def source_in(self) -> int | None:
        """First frame used from the source file, in timeline frames."""
        return self._frames("In")

    @source_in.setter
    def source_in(self, value: int) -> None:
        self._set_frames("In", value)

    @property
    def end(self) -> int | None:
        if self.start is None or self.duration is None:
            return None
        return self.start + self.duration

    @property
    def media_path(self) -> str | None:
        return self._text("MediaFilePath")

    @property
    def media_ref(self) -> str | None:
        """Id of the clip in the media pool. This is what links the media."""
        return self._text("MediaRef")

    @property
    def source_fps(self) -> float | None:
        """Frame rate of the source file, read from ``MediaFrameRate``."""
        raw = self._text("MediaFrameRate")
        if raw is None or len(raw) < 16:
            return None
        try:
            return struct.unpack("<d", bytes.fromhex(raw[:16]))[0]
        except ValueError:
            return None

    def __repr__(self) -> str:
        return (
            f"Item({self.kind}, name={self.name!r}, start={self.start}, duration={self.duration})"
        )


class Track:
    """A video or audio track, with its items in file order."""

    def __init__(self, element: ET.Element, kind: str, index: int, drt: Drt) -> None:
        self.element = element
        self.kind = kind
        self.index = index
        self._drt = drt

    @property
    def label(self) -> str:
        """``V1``, ``A2``..."""
        return f"{'V' if self.kind == 'video' else 'A'}{self.index}"

    @property
    def items(self) -> list[Item]:
        container = self.element.find("Items")
        if container is None:
            return []
        return [Item(wrapper[0], self._drt, wrapper) for wrapper in container if len(wrapper)]

    def remove(self, item: Item) -> None:
        """Take an item off this track."""
        container = self.element.find("Items")
        if container is None or item._wrapper is None or item._wrapper not in list(container):
            raise DrtError("the item is not on this track")
        container.remove(item._wrapper)
        self._drt._touch()

    def duplicate(self, item: Item) -> Item:
        """Put a copy of an item right after it, with new ids. Returns the copy."""
        container = self.element.find("Items")
        wrappers = [] if container is None else list(container)
        if item._wrapper is None or item._wrapper not in wrappers:
            raise DrtError("the item is not on this track")
        wrapper = copy.deepcopy(item._wrapper)
        for element in wrapper.iter():
            if "DbId" in element.attrib:
                element.set("DbId", str(uuid.uuid4()))
        container.insert(wrappers.index(item._wrapper) + 1, wrapper)
        self._drt._touch()
        return Item(wrapper[0], self._drt, wrapper)

    def add_copy_of(self, item: Item, *, start: int, duration: int) -> Item:
        """Put a copy of an item, which may come from another file, on this track.

        The copy gets new ids, the given start and duration, and its place in
        start order. Everything else about it (type, style, effects) is kept.
        """
        container = self.element.find("Items")
        if container is None or item._wrapper is None:
            raise DrtError("cannot add an item to a track without <Items>")
        wrapper = copy.deepcopy(item._wrapper)
        for element in wrapper.iter():
            if "DbId" in element.attrib:
                element.set("DbId", str(uuid.uuid4()))
        position = len(container)
        for index, existing in enumerate(container):
            if _start_of(existing) > start:
                position = index
                break
        container.insert(position, wrapper)
        self._drt._touch()
        new = Item(wrapper[0], self._drt, wrapper)
        new.start = start
        new.duration = duration
        return new

    def sort(self) -> None:
        """Order the items by start. Items that start together keep their order."""
        container = self.element.find("Items")
        if container is None:
            return
        wrappers = list(container)
        ordered = sorted(wrappers, key=_start_of)
        if ordered != wrappers:
            for wrapper in wrappers:
                container.remove(wrapper)
            container.extend(ordered)
            self._drt._touch()

    def __iter__(self) -> Iterator[Item]:
        return iter(self.items)

    def __len__(self) -> int:
        return len(self.items)

    def __repr__(self) -> str:
        return f"Track({self.label}, {len(self)} items)"


@dataclass
class _Entry:
    info: zipfile.ZipInfo
    data: bytes


class Drt:
    """A ``.drt`` file read into memory.

    >>> drt = Drt.read("timeline.drt")                  # doctest: +SKIP
    >>> [clip.name for clip in drt.video_tracks[0]]     # doctest: +SKIP
    >>> drt.save("copy.drt")                            # doctest: +SKIP
    """

    def __init__(self, entries: list[_Entry], source: Path | None = None) -> None:
        self._entries = entries
        self.source = source
        names = [e.info.filename for e in entries]
        matches = [n for n in names if n.startswith(SEQUENCE_PREFIX) and n.endswith(".xml")]
        if len(matches) != 1:
            raise DrtError(
                f"expected one timeline file under {SEQUENCE_PREFIX}, found {len(matches)}"
            )
        self._sequence_name = matches[0]
        self._sequence_entry = next(e for e in entries if e.info.filename == matches[0])
        self._header, self._root = _parse_sequence(self._sequence_entry.data)
        self._dirty = False

    @classmethod
    def read(cls, path: str | Path) -> Drt:
        path = Path(path)
        try:
            with zipfile.ZipFile(path) as archive:
                entries = [_Entry(info, archive.read(info)) for info in archive.infolist()]
        except zipfile.BadZipFile as error:
            raise DrtError(f"{path} is not a zip file") from error
        return cls(entries, source=path)

    def _touch(self) -> None:
        self._dirty = True

    @property
    def version(self) -> str | None:
        """DaVinci Resolve version that wrote the file, for example ``21.0.2.0004``."""
        match = re.search(r'DbAppVer="([^"]+)"', self._header)
        return match.group(1) if match else None

    @property
    def entry_names(self) -> list[str]:
        return [e.info.filename for e in self._entries]

    @property
    def video_tracks(self) -> list[Track]:
        return self._tracks("VideoTrackVec", "video")

    @property
    def audio_tracks(self) -> list[Track]:
        return self._tracks("AudioTrackVec", "audio")

    @property
    def tracks(self) -> list[Track]:
        return self.video_tracks + self.audio_tracks

    @property
    def origin(self) -> int | None:
        """Timeline position of the first video clip.

        It is not always 0: a timeline that starts at 01:00:00:00 at 60 fps
        starts at frame 216000. Frame numbers a person gives are relative to it.
        """
        for track in self.video_tracks:
            for item in track:
                if item.kind == ItemKind.VIDEO_CLIP and item.start is not None:
                    return item.start
        return None

    @property
    def is_modified(self) -> bool:
        return self._dirty

    def add_track(self, kind: str, name: str = "") -> Track:
        """Add an empty ``"video"`` or ``"audio"`` track above the ones there are.

        It is a copy of the last track of that kind without its items, so it
        belongs to this timeline. ``name`` is the name DaVinci shows.
        """
        vector = self._root.find("VideoTrackVec" if kind == "video" else "AudioTrackVec")
        wrappers = [] if vector is None else [w for w in vector if len(w)]
        if not wrappers:
            raise DrtError(f"the timeline has no {kind} track to copy")
        wrapper = copy.deepcopy(wrappers[-1])
        track = wrapper[0]
        items = track.find("Items")
        if items is not None:
            for child in list(items):
                items.remove(child)
        for element in wrapper.iter():
            if "DbId" in element.attrib:
                element.set("DbId", str(uuid.uuid4()))
        title = track.find("UserDefinedName")
        if title is not None:
            title.text = name or None
        vector.append(wrapper)
        self._touch()
        return self._tracks(vector.tag, kind)[-1]

    def _tracks(self, vector: str, kind: str) -> list[Track]:
        container = self._root.find(vector)
        if container is None:
            return []
        found = []
        for wrapper in container:
            if len(wrapper) and wrapper[0].tag == "Sm2TiTrack":
                found.append(Track(wrapper[0], kind, len(found) + 1, self))
        return found

    def adopt_media(self, source: Drt) -> list[str]:
        """Bring along the media of clips that were copied from ``source``.

        A clip points to its media by an id of the media pool list inside the
        same ``.drt``, and DaVinci gives new ids in every export. For each clip
        whose id is not in this file, point it to the same media if this file
        has it, or copy its entry from ``source``. Returns the names of the
        clips whose media neither file lists.
        """
        own = self._pool()
        theirs = source._pool()
        same = {unique: clip_id for clip_id, (_, unique) in own.items() if unique}
        master = next((e for e in self._entries if e.info.filename == _POOL_MASTER), None)
        missing: list[str] = []
        for wrapper in self._root.iter():
            reference = wrapper.find("MediaRef")
            if reference is None or not reference.text or reference.text in own:
                continue
            found = theirs.get(reference.text)
            if found is None or master is None:
                missing.append(wrapper.findtext("Name") or reference.text)
                continue
            block, unique = found
            if unique in same:
                reference.text = same[unique]
            else:
                _add_to_pool(master, block)
                own[reference.text] = found
                if unique:
                    same[unique] = reference.text
            self._touch()
        return missing

    def _pool(self) -> dict[str, tuple[bytes, bytes | None]]:
        """Media pool clips of this file: id to (XML block, id that stays between exports)."""
        clips: dict[str, tuple[bytes, bytes | None]] = {}
        for entry in self._entries:
            if not entry.info.filename.endswith(_POOL_NAME):
                continue
            for match in _POOL_CLIP.finditer(entry.data):
                closing = b"</" + match.group(1) + b">"
                end = entry.data.find(closing, match.end())
                if end == -1:
                    continue
                block = entry.data[match.start() : end + len(closing)]
                unique = _POOL_UNIQUE.search(block)
                clips[match.group(2).decode()] = (block, unique.group(1) if unique else None)
        return clips

    def to_bytes(self) -> bytes:
        """The timeline XML as it will be written."""
        if not self._dirty:
            return self._sequence_entry.data
        return _serialize_sequence(self._header, self._root)

    def save(self, path: str | Path, *, overwrite: bool = False) -> Path:
        """Write a ``.drt``. The file this one was read from is never overwritten."""
        path = Path(path)
        if self.source is not None and _same_file(path, self.source):
            raise DrtError("refusing to overwrite the source file; choose another path")
        if path.exists() and not overwrite:
            raise FileExistsError(f"{path} already exists")
        sequence = self.to_bytes()
        temporary = path.with_name(path.name + ".part")
        try:
            with zipfile.ZipFile(temporary, "w") as archive:
                for entry in self._entries:
                    info = zipfile.ZipInfo(entry.info.filename, entry.info.date_time)
                    info.compress_type = entry.info.compress_type
                    info.external_attr = entry.info.external_attr
                    info.create_system = entry.info.create_system
                    data = sequence if entry.info.filename == self._sequence_name else entry.data
                    archive.writestr(info, data)
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
        return path


def _add_to_pool(master: _Entry, block: bytes) -> None:
    """Add a media pool clip to the top folder, keeping the rest byte for byte."""
    folder = re.search(rb'<Sm2MpFolder DbId="([^"]+)"', master.data)
    end = master.data.rfind(b"</MediaVec>")
    if folder is None or end == -1:
        raise DrtError("the media pool list has no place for more clips")
    block = re.sub(
        rb"<MpFolder>[^<]*</MpFolder>", b"<MpFolder>" + folder.group(1) + b"</MpFolder>", block
    )
    newline = b"\r\n" if b"\r\n" in master.data else b"\n"
    line = master.data.rfind(b"\n", 0, end) + 1
    element = newline.join([b"  <Element>", b"   " + block, b"  </Element>", b""])
    master.data = master.data[:line] + element + master.data[line:]


def _start_of(wrapper: ET.Element) -> int:
    parsed = parse_frames(wrapper[0].findtext("Start")) if len(wrapper) else None
    return 0 if parsed is None else parsed[0]


def _same_file(first: Path, second: Path) -> bool:
    try:
        return first.exists() and second.exists() and first.samefile(second)
    except OSError:
        return first.resolve() == second.resolve()


def _parse_sequence(data: bytes) -> tuple[str, ET.Element]:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise DrtError("timeline file is not UTF-8") from error
    start = text.find("<Sm2SequenceContainer")
    if start == -1:
        raise DrtError("timeline file has no <Sm2SequenceContainer>")
    parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))
    try:
        parser.feed(_TAG_NAME.sub(lambda m: m.group().replace(b"::", _COLONS.encode()), data))
        root = parser.close()
    except ET.ParseError as error:
        raise DrtError(f"timeline file is not valid XML: {error}") from error
    if root.tag != "Sm2SequenceContainer":
        raise DrtError(f"unexpected root element <{root.tag}>")
    return text[:start], root


def _serialize_sequence(header: str, root: ET.Element) -> bytes:
    """Write the XML the way DaVinci does: CRLF, one space per level, ``<a/>``."""
    ET.indent(root, space=" ")
    body = ET.tostring(root, encoding="unicode").replace(" />", "/>")
    body = re.sub(r"</?[^\s<>/]+", lambda m: m.group().replace(_COLONS, "::"), body)
    text = (header + body + "\n").replace("\r\n", "\n").replace("\n", "\r\n")
    return text.encode("utf-8")
