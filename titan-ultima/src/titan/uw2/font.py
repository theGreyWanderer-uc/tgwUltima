"""The fonts of both Ultima Underworld games: ``DATA/FONT*.SYS``.

A file starts with six numbers of two bytes, then has a record of the same length for each
character, from code 0 on::

    0x00  1
    0x02  bytes for one character's pixels
    0x04  width of the space
    0x06  height of all characters
    0x08  bytes for one row of pixels
    0x0A  width of the widest character
    0x0C  the characters: their pixels, one bit each with the leftmost in the highest bit,
          then one byte with the character's width

The width of the space goes for characters whose own width is 0 as well. Read from the files
themselves: their sizes and the letters drawn from them agree with it.
"""

from __future__ import annotations

__all__ = ["UW2Font"]

import struct
from pathlib import Path

import numpy as np

from titan.errors import InvalidDataError

_HEADER = struct.Struct("<6h")


class UW2Font:
    """One ``FONT*.SYS`` file, of either game."""

    def __init__(self, data: bytes) -> None:
        if len(data) < _HEADER.size:
            raise InvalidDataError(f"font data too short: {len(data)} bytes")
        _, self._size, self.space, self.height, self._stride, _ = _HEADER.unpack_from(
            data
        )
        if (
            self._stride < 1
            or self.height < 1
            or self._size != (self._stride * self.height)
        ):
            raise InvalidDataError(
                f"not a font: {self._size} bytes for {self.height} rows of "
                f"{self._stride}"
            )
        self._data = data

    @classmethod
    def from_file(cls, path: str | Path) -> UW2Font:
        return cls(Path(path).read_bytes())

    def __len__(self) -> int:
        """How many characters it has, from code 0 on."""
        return (len(self._data) - _HEADER.size) // (self._size + 1)

    def width(self, code: int) -> int:
        """How far on the next character starts."""
        end = _HEADER.size + (code + 1) * (self._size + 1)
        return min(self._data[end - 1], 8 * self._stride) or self.space

    def glyph_array(self, code: int) -> np.ndarray:
        """The character *code*, 1 where its ink is."""
        start = _HEADER.size + code * (self._size + 1)
        rows = np.frombuffer(self._data, np.uint8, self._size, start)
        bits = np.unpackbits(rows.reshape(self.height, self._stride), axis=1)
        return bits[:, : self.width(code)]
