"""Builds item_bytes the way Hypixel does, so tests need no dataset."""

import base64
import gzip
import struct


def java_utf8(text: str) -> bytes:
    """Modified UTF-8: characters outside the BMP become two 3-byte surrogates."""
    units = text.encode("utf-16-be", "surrogatepass")
    return b"".join(
        chr(unit).encode("utf-8", "surrogatepass") for (unit,) in struct.iter_unpack(">H", units)
    )


def _string(text):
    raw = java_utf8(text)
    return struct.pack(">H", len(raw)) + raw


def _tag(value):
    if isinstance(value, bool) or isinstance(value, int):
        return 3, struct.pack(">i", value)
    if isinstance(value, float):
        return 6, struct.pack(">d", value)
    if isinstance(value, str):
        return 8, _string(value)
    if isinstance(value, dict):
        body = b"".join(bytes([_tag(v)[0]]) + _string(k) + _tag(v)[1] for k, v in value.items())
        return 10, body + b"\0"
    if isinstance(value, list):
        kind = _tag(value[0])[0] if value else 0
        return 9, bytes([kind]) + struct.pack(">i", len(value)) + b"".join(_tag(v)[1] for v in value)
    raise TypeError(type(value))


def item_bytes(extra, name="Item", lore=("COMMON",), count=1):
    item = {"Count": count, "tag": {"display": {"Name": name, "Lore": list(lore)}, "ExtraAttributes": extra}}
    root = b"\x0a" + _string("") + _tag({"i": [item]})[1]
    return base64.b64encode(gzip.compress(root)).decode()
