"""Ultima Online light mask decoder."""

from __future__ import annotations

__all__ = ["UOLightDecoder"]

from PIL import Image

from titan.uo.indexed import UOIndexEntry

_LEVELS = [value if value <= 0x1F else ~value & 0x1F for value in range(256)]
"""How bright each stored byte is, 0 to 31; the ones above 31 count down."""


class UOLightDecoder:
    """Decode UO light entries into grayscale RGBA images."""

    @staticmethod
    def decode(entry: UOIndexEntry) -> Image.Image | None:
        width = entry.extra >> 16
        height = entry.extra & 0xFFFF
        data = entry.data

        if width <= 0 or height <= 0 or width > 2048 or height > 2048:
            return None
        if len(data) < width * height:
            return None

        levels = Image.frombytes("L", (width, height), data[: width * height])
        gray = levels.point([level << 3 for level in _LEVELS])
        alpha = levels.point([255 if level else 0 for level in _LEVELS])
        return Image.merge("RGBA", (gray, gray, gray, alpha))
