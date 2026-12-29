"""How Ultima V stores its pictures and its letters.

A ``.16`` file (16 colours) or ``.4`` (four) holds several pictures and is packed like Ultima
VI's files. It starts with how many there are and, for each, where it is and where its mask is.
A ``.BIT`` file and ``PROPORT.PCS`` hold pictures of one bit a pixel, without masks.
"""

from __future__ import annotations

__all__ = ["Stored", "read_letters", "read_pictures", "read_stencils"]

import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import numpy as np

from titan._dos_pixels import CGA, EGA, bits, packed2, packed4, painted, rows_of
from titan.errors import InvalidDataError
from titan.pictures import ColorTable
from titan.u5.tables import offsets
from titan.u5.tiles import unpacked
from titan.u6.lzw import U6Lzw

_LARGEST = 640
LETTERS = 128


@dataclass(frozen=True)
class Stored:
    """A picture as its file has it."""

    pixels: np.ndarray
    clear: Optional[np.ndarray] = None
    """True where one sees through it."""

    @property
    def size(self) -> tuple[int, int]:
        return self.pixels.shape[1], self.pixels.shape[0]

    def image(self, palette: ColorTable):
        return painted(self.pixels, palette, self.clear)


def _size(data: bytes, at: int) -> tuple[int, int]:
    if at + 4 > len(data):
        raise InvalidDataError("a picture lies outside its file")
    width, height = struct.unpack_from("<2H", data, at)
    if width > _LARGEST or not 0 < height <= _LARGEST:
        raise InvalidDataError(f"a picture can't be {width}x{height}")
    return width, height


def read_pictures(path: Path) -> dict[int, Stored]:
    """The pictures of a ``.16`` or ``.4`` file by their number; some files have numbers
    without one."""
    data = unpacked(path)
    few = path.suffix == ".4"
    count = offsets(data, 1)[0]
    table = offsets(data, 2 * count, 2)
    found = {}
    for number, (at, mask) in enumerate(zip(table[0::2], table[1::2])):
        if not at:
            continue
        width, height = _size(data, at)
        line = (width + 3) // 4 if few else (width + 7) // 8 * 4
        rows = rows_of(data, line, height, at + 4)
        pixels = (packed2 if few else packed4)(rows)[:, :width]
        clear = None
        if mask:
            wide, high = _size(data, mask)
            clear = bits(rows_of(data, (wide + 7) // 8, high, mask + 4))[:, :wide] != 0
            if clear.shape != pixels.shape:
                raise InvalidDataError("a picture's mask has another size")
        found[number] = Stored(pixels, clear)
    return found


def colors_of(path: Path) -> ColorTable:
    """The colours the pictures in *path* are for."""
    return ColorTable(CGA if path.suffix == ".4" else EGA)


def read_stencils(path: Path) -> list[np.ndarray]:
    """The pictures of a ``.BIT`` file or the letters of ``PROPORT.PCS``, one where there is
    ink. A letter the font doesn't have is no pixels wide."""
    data = path.read_bytes()
    if U6Lzw.is_valid(data):
        data = U6Lzw.decompress(data)
    count = offsets(data, 1)[0]
    found = []
    for at in offsets(data, count, 2):
        width, height = _size(data, at)
        rows = rows_of(data, (width + 7) // 8, height, at + 4)
        found.append(bits(rows)[:, :width])
    return found


def read_letters(path: Path) -> list[np.ndarray]:
    """The 128 letters of a ``.CH`` file, 8x8 pixels each, or of an ``.HCS``, which are 16x12
    for a Hercules card."""
    line, height = (2, 12) if path.suffix.upper() == ".HCS" else (1, 8)
    rows = rows_of(path.read_bytes(), line, LETTERS * height)
    return [bits(rows[n * height : (n + 1) * height]) for n in range(LETTERS)]
