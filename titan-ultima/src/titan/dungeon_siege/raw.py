"""Decode RAW textures: a 16-byte header, then 32-bit BGRA pixels and mipmaps."""

from __future__ import annotations

__all__ = ["decode_raw"]

import struct

from PIL import Image

from titan.errors import InvalidDataError


def decode_raw(data: bytes, name: str = "RAW") -> Image.Image:
    """The full-size image of a ``.raw`` texture, as RGBA."""
    if len(data) < 16 or data[:8] != b"ipaR8888":
        raise InvalidDataError(f"{name}: not a Dungeon Siege RAW texture")
    _flags, _surfaces, width, height = struct.unpack_from("<4H", data, 8)
    pixels = data[16 : 16 + width * height * 4]
    if not width or not height or len(pixels) != width * height * 4:
        raise InvalidDataError(f"{name}: damaged or truncated texture")
    return Image.frombytes("RGBA", (width, height), pixels, "raw", "BGRA")
