"""Strict CBOR profile for Datomicals payloads (spec §5.1).

Decoder and encoder with no third-party dependency. The decoder accepts exactly
the bytes the profile allows and nothing else, so every implementation that
follows §5.1 agrees on which payloads are valid and what they decode to.

Profile:
  * major types 0-5 and 7 only; tags (major type 6) are refused;
  * every length / integer argument in its shortest form; no indefinite lengths;
  * simple values: false, true, null only; floats f16/f32/f64, never NaN or +-Inf;
  * text strings are valid UTF-8;
  * every map key, at any depth, is a text string, and no map repeats a key;
  * nesting depth <= MAX_DEPTH (the top-level item is depth 1);
  * exactly one item, nothing after it.

Decoded values: int, str, bytes, bool, None, float, list, dict.
"""
from __future__ import annotations

import math
import struct
from typing import Any, Tuple

MAX_DEPTH = 32


class CborError(ValueError):
    pass


def _arg(buf: bytes, i: int, ai: int) -> Tuple[int, int]:
    if ai < 24:
        return ai, i
    if ai == 24:
        if i + 1 > len(buf):
            raise CborError("truncated")
        v = buf[i]
        if v < 24:
            raise CborError("non-shortest argument")
        return v, i + 1
    if ai == 25:
        if i + 2 > len(buf):
            raise CborError("truncated")
        v = int.from_bytes(buf[i:i + 2], "big")
        if v <= 0xFF:
            raise CborError("non-shortest argument")
        return v, i + 2
    if ai == 26:
        if i + 4 > len(buf):
            raise CborError("truncated")
        v = int.from_bytes(buf[i:i + 4], "big")
        if v <= 0xFFFF:
            raise CborError("non-shortest argument")
        return v, i + 4
    if ai == 27:
        if i + 8 > len(buf):
            raise CborError("truncated")
        v = int.from_bytes(buf[i:i + 8], "big")
        if v <= 0xFFFFFFFF:
            raise CborError("non-shortest argument")
        return v, i + 8
    if ai == 31:
        raise CborError("indefinite length")
    raise CborError("reserved additional information")


def _item(buf: bytes, i: int, depth: int) -> Tuple[Any, int]:
    if depth > MAX_DEPTH:
        raise CborError("nesting too deep")
    if i >= len(buf):
        raise CborError("truncated")
    ib = buf[i]
    mt, ai = ib >> 5, ib & 0x1F
    i += 1
    if mt == 7:
        if ai == 20:
            return False, i
        if ai == 21:
            return True, i
        if ai == 22:
            return None, i
        if ai in (25, 26, 27):
            n = {25: 2, 26: 4, 27: 8}[ai]
            if i + n > len(buf):
                raise CborError("truncated")
            raw = buf[i:i + n]
            if ai == 25:
                f = struct.unpack(">e", raw)[0]
            elif ai == 26:
                f = struct.unpack(">f", raw)[0]
            else:
                f = struct.unpack(">d", raw)[0]
            if math.isnan(f) or math.isinf(f):
                raise CborError("NaN or infinity")
            return float(f), i + n
        raise CborError("simple value not allowed")
    if mt == 6:
        raise CborError("tag not allowed")
    n, i = _arg(buf, i, ai)
    if mt == 0:
        return n, i
    if mt == 1:
        return -1 - n, i
    if mt in (2, 3):
        if i + n > len(buf):
            raise CborError("truncated")
        raw = bytes(buf[i:i + n])
        if mt == 2:
            return raw, i + n
        try:
            return raw.decode("utf-8"), i + n
        except UnicodeDecodeError:
            raise CborError("invalid UTF-8") from None
    if mt == 4:
        if n > len(buf) - i:  # every element takes at least one byte
            raise CborError("truncated")
        out = []
        for _ in range(n):
            v, i = _item(buf, i, depth + 1)
            out.append(v)
        return out, i
    if mt == 5:
        if 2 * n > len(buf) - i:
            raise CborError("truncated")
        d = {}
        for _ in range(n):
            if i >= len(buf):
                raise CborError("truncated")
            if buf[i] >> 5 != 3:
                raise CborError("map key is not a text string")
            k, i = _item(buf, i, depth + 1)
            if k in d:
                raise CborError("duplicate map key")
            v, i = _item(buf, i, depth + 1)
            d[k] = v
        return d, i
    raise CborError("bad major type")  # pragma: no cover


def loads(buf: bytes) -> Any:
    v, i = _item(bytes(buf), 0, 1)
    if i != len(buf):
        raise CborError("trailing bytes after CBOR item")
    return v


def _head(mt: int, n: int) -> bytes:
    if n < 24:
        return bytes([(mt << 5) | n])
    if n <= 0xFF:
        return bytes([(mt << 5) | 24, n])
    if n <= 0xFFFF:
        return bytes([(mt << 5) | 25]) + n.to_bytes(2, "big")
    if n <= 0xFFFFFFFF:
        return bytes([(mt << 5) | 26]) + n.to_bytes(4, "big")
    if n <= 0xFFFFFFFFFFFFFFFF:
        return bytes([(mt << 5) | 27]) + n.to_bytes(8, "big")
    raise CborError("integer out of range")


def dumps(v: Any) -> bytes:
    """Encoder for vectors. Maps keep insertion order (the profile does not
    require sorted keys); floats are written as f64."""
    if v is False:
        return b"\xf4"
    if v is True:
        return b"\xf5"
    if v is None:
        return b"\xf6"
    if isinstance(v, int):
        return _head(0, v) if v >= 0 else _head(1, -1 - v)
    if isinstance(v, float):
        if math.isnan(v) or math.isinf(v):
            raise CborError("NaN or infinity")
        return b"\xfb" + struct.pack(">d", v)
    if isinstance(v, (bytes, bytearray)):
        return _head(2, len(v)) + bytes(v)
    if isinstance(v, str):
        b = v.encode("utf-8")
        return _head(3, len(b)) + b
    if isinstance(v, (list, tuple)):
        return _head(4, len(v)) + b"".join(dumps(x) for x in v)
    if isinstance(v, dict):
        out = _head(5, len(v))
        for k, x in v.items():
            if not isinstance(k, str):
                raise CborError("map key is not a text string")
            out += dumps(k) + dumps(x)
        return out
    raise CborError(f"cannot encode {type(v)}")
