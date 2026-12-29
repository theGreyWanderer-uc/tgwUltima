"""Ultima Online's fonts: ``fonts.mul``, ten of them with 224 characters in colour, and
``unifont.mul``, ``unifont1.mul`` and so on, each one font with characters of all of Unicode's
first plane, without a colour.

A Unicode font starts with 65,536 offsets of four bytes, 0 for a character it doesn't have. At
the offset are four bytes: how far right of the pen and how far below the top of the line the
character starts (signed), its width and its height. Then come its rows, one bit for each
pixel, filled up to whole bytes, the leftmost pixel in the highest bit.
"""

from __future__ import annotations

__all__ = ["UOAsciiFont", "UOAsciiFonts", "UOFontGlyph", "UOUnicodeFont"]

from dataclasses import dataclass
from pathlib import Path
import struct

import numpy as np
from PIL import Image

from titan.errors import InvalidDataError
from titan.uo.art import color16_to_rgba

_FIRST_CHAR = 0x20
_GLYPH_COUNT = 224


@dataclass(frozen=True)
class UOFontGlyph:
    """One glyph from fonts.mul."""

    index: int
    char_code: int
    width: int
    height: int
    unknown: int
    image: Image.Image | None

    @property
    def char(self) -> str:
        return chr(self.char_code)


@dataclass(frozen=True)
class UOAsciiFont:
    """One ASCII font from fonts.mul."""

    index: int
    header: int
    glyphs: list[UOFontGlyph]

    @property
    def height(self) -> int:
        return max((glyph.height for glyph in self.glyphs), default=0)

    def atlas(self, *, columns: int = 16, padding: int = 1) -> Image.Image:
        cell_width = max((glyph.width for glyph in self.glyphs), default=1)
        cell_height = max((glyph.height for glyph in self.glyphs), default=1)
        rows = (len(self.glyphs) + columns - 1) // columns
        image = Image.new(
            "RGBA",
            (
                columns * (cell_width + padding) + padding,
                rows * (cell_height + padding) + padding,
            ),
            (0, 0, 0, 0),
        )

        for glyph in self.glyphs:
            if glyph.image is None:
                continue
            column = glyph.index % columns
            row = glyph.index // columns
            x = padding + column * (cell_width + padding)
            y = padding + row * (cell_height + padding)
            image.alpha_composite(glyph.image, (x, y))

        return image


class UOAsciiFonts:
    """A fonts.mul file."""

    def __init__(self, fonts: list[UOAsciiFont]) -> None:
        self.fonts = fonts

    @classmethod
    def from_file(cls, path: str | Path, *, max_fonts: int = 10) -> UOAsciiFonts:
        data = Path(path).read_bytes()
        offset = 0
        fonts: list[UOAsciiFont] = []

        for font_index in range(max_fonts):
            if offset >= len(data):
                break

            header = data[offset]
            offset += 1
            glyphs: list[UOFontGlyph] = []

            for glyph_index in range(_GLYPH_COUNT):
                if offset + 3 > len(data):
                    return cls(fonts)

                width = data[offset]
                height = data[offset + 1]
                unknown = data[offset + 2]
                offset += 3
                pixel_bytes = width * height * 2

                if pixel_bytes and offset + pixel_bytes > len(data):
                    return cls(fonts)

                image = None
                if width > 0 and height > 0:
                    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
                    pos = offset
                    for y in range(height):
                        for x in range(width):
                            color = struct.unpack_from("<H", data, pos)[0]
                            pos += 2
                            image.putpixel((x, y), color16_to_rgba(color))

                offset += pixel_bytes
                glyphs.append(
                    UOFontGlyph(
                        glyph_index,
                        _FIRST_CHAR + glyph_index,
                        width,
                        height,
                        unknown,
                        image,
                    )
                )

            fonts.append(UOAsciiFont(font_index, header, glyphs))

        return cls(fonts)


class UOUnicodeFont:
    """A ``unifont*.mul`` file."""

    _COUNT = 0x10000

    def __init__(self, data: bytes) -> None:
        if len(data) < 4 * self._COUNT:
            raise InvalidDataError(
                f"font data too short: {len(data)} bytes, need {4 * self._COUNT}"
            )
        self._data = data
        offsets = np.frombuffer(data, "<i4", count=self._COUNT)
        # Some files have offsets of characters that aren't there at the end of the file.
        there = (offsets > 0) & (offsets <= len(data) - 4)
        self._offsets = dict(
            zip(np.flatnonzero(there).tolist(), offsets[there].tolist())
        )

    @classmethod
    def from_file(cls, path: str | Path) -> UOUnicodeFont:
        return cls(Path(path).read_bytes())

    @property
    def codes(self) -> list[int]:
        """The characters it has."""
        return list(self._offsets)

    def metrics(self, code: int) -> tuple[int, int, int, int]:
        """How far right of the pen and below the top of the line *code* starts, and its width
        and height."""
        x, y, width, height = struct.unpack_from(
            "<bbBB", self._data, self._offsets[code]
        )
        return x, y, width, height

    def glyph_array(self, code: int) -> np.ndarray:
        """The character *code*, 1 where its ink is."""
        _, _, width, height = self.metrics(code)
        stride = (width + 7) // 8
        start = self._offsets[code] + 4
        if start + stride * height > len(self._data):
            raise InvalidDataError(f"character {code} lies outside the file")
        rows = np.frombuffer(self._data, np.uint8, stride * height, start)
        return np.unpackbits(rows.reshape(height, stride), axis=1)[:, :width]
