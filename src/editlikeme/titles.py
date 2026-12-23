"""Read and change the text and length of a Fusion title.

A title keeps its look in ``CompositionBA``: hex of a length, then a zlib
stream. Inside it is a header, the text of the Fusion composition (Lua) and a
second zlib stream with the text of the tools, where ``StyledText`` holds what
the title says. This module opens both layers, changes what it needs and packs
them again.
"""

from __future__ import annotations

import re
import struct
import zlib

from .drt import DrtError, Item, ItemKind

__all__ = ["get_title_text", "set_title"]

_STYLED = re.compile(r'StyledText = Input \{ Value = "((?:[^"\\]|\\.)*)", \}', re.S)
# DaVinci stores the composition as UTF-8. ``surrogateescape`` keeps any byte that
# is not, so it is written back unchanged.
_ENCODING = ("utf-8", "surrogateescape")
_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\"}


def get_title_text(item: Item) -> str:
    """The text a title shows."""
    _, _, inner = _open(item)
    match = _STYLED.search(inner)
    if match is None:
        raise DrtError("the title has no StyledText")
    return _unescape(match.group(1))


def set_title(item: Item, *, text: str | None = None, duration: int | None = None) -> None:
    """Change the text of a title and, if given, its length in frames.

    The length is also written inside the composition, where Fusion needs it.
    """
    header, comp, inner = _open(item)
    if duration is not None:
        if duration < 1:
            raise DrtError("a title lasts at least one frame")
        last = duration - 1
        comp = re.sub(r"CurrentTime = \d+", f"CurrentTime = {duration}", comp)
        comp = re.sub(r"RenderRange = \{ 0, \d+ \}", f"RenderRange = {{ 0, {last} }}", comp)
        comp = re.sub(r"GlobalRange = \{ 0, \d+ \}", f"GlobalRange = {{ 0, {last} }}", comp)
        comp = re.sub(r"GlobalEnd = \d+", f"GlobalEnd = {last}", comp)
        inner = re.sub(
            r"GlobalOut = Input \{ Value = \d+, \}",
            f"GlobalOut = Input {{ Value = {last}, }}",
            inner,
        )
    if text is not None:
        escaped = _escape(text)
        if _STYLED.search(inner) is None:
            raise DrtError("the title has no StyledText")
        inner = _STYLED.sub(
            lambda _: f'StyledText = Input {{ Value = "{escaped}", }}', inner, count=1
        )
    try:
        inner_bytes = inner.encode(*_ENCODING)
        comp_bytes = comp.encode(*_ENCODING)
    except UnicodeEncodeError as error:
        raise DrtError("the title text is not valid Unicode") from error
    data = (
        comp_bytes + b"\x00" + struct.pack("<I", len(inner_bytes)) + zlib.compress(inner_bytes, 9)
    )
    packed = header + struct.pack(">I", len(data)) + data
    node = _composition_node(item)
    node.text = (struct.pack(">I", len(packed)) + zlib.compress(packed, 9)).hex()
    item._drt._touch()
    if duration is not None:
        item.duration = duration


def _composition_node(item: Item):
    if item.kind != ItemKind.TITLE:
        raise DrtError("this item is not a title")
    node = next(item.element.iter("CompositionBA"), None)
    if node is None or not (node.text or "").strip():
        raise DrtError("the title has no composition")
    return node


def _open(item: Item) -> tuple[bytes, str, str]:
    raw = bytes.fromhex(_composition_node(item).text.strip())
    try:
        out = zlib.decompress(raw[4:])
        start = out.index(b"Composition {")
        header = out[: start - 4]
        data = out[start:]
        end = data.index(b"\x00")
        comp = data[:end].decode(*_ENCODING)
        inner = zlib.decompress(data[end + 5 :]).decode(*_ENCODING)
    except (zlib.error, ValueError, struct.error) as error:
        raise DrtError("cannot read the title composition") from error
    return header, comp, inner


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"').replace("\r", "").replace("\n", "\\n")


def _unescape(text: str) -> str:
    return re.sub(r"\\(.)", lambda m: _ESCAPES.get(m.group(1), m.group(1)), text)
