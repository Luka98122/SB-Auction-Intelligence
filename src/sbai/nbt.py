"""A small, fast reader for the gzipped NBT blobs the Hypixel API returns.

It returns plain dicts, lists and scalars. NBT strings are Java "modified UTF-8":
characters outside the BMP are stored as two 3-byte surrogates, which Python's strict
decoder rejects. Items containing one would otherwise be lost.
"""

import base64
import gzip
import re
import struct

_SCALARS = {1: ">b", 2: ">h", 3: ">i", 4: ">q", 5: ">f", 6: ">d"}
_READERS = {tag: struct.Struct(fmt) for tag, fmt in _SCALARS.items()}
_INT = struct.Struct(">i")
_USHORT = struct.Struct(">H")
_FORMATTING = re.compile("§.", re.DOTALL)


def _decode_string(raw: bytes) -> str:
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.replace(b"\xc0\x80", b"\x00").decode("utf-8", "surrogatepass")
        # Join surrogate pairs into the character they stand for.
        return text.encode("utf-16", "surrogatepass").decode("utf-16", "replace")


def _read_string(buf, pos):
    end = pos + 2 + _USHORT.unpack_from(buf, pos)[0]
    return _decode_string(buf[pos + 2 : end]), end


def _read(buf, pos, tag):
    if tag in _READERS:
        reader = _READERS[tag]
        return reader.unpack_from(buf, pos)[0], pos + reader.size
    if tag == 8:
        return _read_string(buf, pos)
    if tag == 10:
        out = {}
        while True:
            child = buf[pos]
            pos += 1
            if child == 0:
                return out, pos
            name, pos = _read_string(buf, pos)
            out[name], pos = _read(buf, pos, child)
    if tag == 9:
        child = buf[pos]
        size = _INT.unpack_from(buf, pos + 1)[0]
        pos += 5
        items = []
        for _ in range(size):
            value, pos = _read(buf, pos, child)
            items.append(value)
        return items, pos
    if tag in (7, 11, 12):
        size = _INT.unpack_from(buf, pos)[0]
        pos += 4
        if tag == 7:
            return bytes(buf[pos : pos + size]), pos + size
        code, width = ("i", 4) if tag == 11 else ("q", 8)
        return list(struct.unpack_from(f">{size}{code}", buf, pos)), pos + size * width
    raise ValueError(f"unknown NBT tag {tag} at byte {pos}")


def parse(buf: bytes) -> dict:
    """Parse uncompressed NBT whose root is a compound."""
    if not buf or buf[0] != 10:
        raise ValueError("NBT root is not a compound")
    _, pos = _read_string(buf, 1)
    return _read(buf, pos, 10)[0]


def decode_item(item_bytes: str) -> dict:
    """Decode an auction's base64 `item_bytes` into its (single) item."""
    return parse(gzip.decompress(base64.b64decode(item_bytes)))["i"][0]


def strip_formatting(text: str) -> str:
    """Remove Minecraft's § colour and style codes."""
    return _FORMATTING.sub("", text)
