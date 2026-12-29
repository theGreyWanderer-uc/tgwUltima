"""The pictures of Ultima II outside its program: the monsters of its dungeons and whole
screens.

``MONSTERS`` has pages of 256 bytes. A monster is a list of blocks of 4x4 pixels, two bytes for
each: how far right, and what it is filled with and how far down; 0 ends it. The first page has
what any monster looks like from afar. A ``PIC`` file is a CGA screen.
"""

from __future__ import annotations

__all__ = ["DUNGEON_MONSTERS", "FAR", "SCREENS", "read_monster"]

import numpy as np

from titan._dos_pixels import packed2
from titan.errors import InvalidDataError

_BLOCK = 4
_FILLS = (0xFF, 0x11, 0x88, 0xCC, 0x33, 0, 0, 0)
_VIEW = (256, 128)
PAGE = 256
DUNGEON_MONSTERS = {
    1: "Orc", 2: "Ghost", 3: "Carrion creeper", 4: "Viper", 5: "Gremlin",
    6: "Minotaur", 7: "Balron",
}  # fmt: skip
"""Page -> whose it is, which is also the number a dungeon's cell has for it."""
FAR = (0x80, 0xC0, 0xE0, 0xF0, 0xF8)
"""Where the shapes for each distance start in the first page."""
SCREENS = {
    "PICDRA": "Title",
    "PICOUT": "Demonstration: outdoors",
    "PICTWN": "Demonstration: a town",
    "PICDNG": "Demonstration: a dungeon",
    "PICSPA": "Demonstration: space",
    "PICMIN": "Demonstration: Minax",
}


def read_monster(data: bytes, start: int) -> tuple[np.ndarray, np.ndarray]:
    """The colour numbers of the monster at *start*, as large as it is, and where it's
    see-through."""
    pixels = np.zeros((_VIEW[1], _VIEW[0]), np.uint8)
    clear = np.ones(pixels.shape, bool)
    at = start
    while at + 1 < len(data) and data[at]:
        x, y = data[at] * _BLOCK, (data[at + 1] & 31) * _BLOCK
        fill = packed2(np.array([[_FILLS[data[at + 1] >> 5]]], np.uint8))
        pixels[y : y + _BLOCK, x : x + _BLOCK] = fill
        clear[y : y + _BLOCK, x : x + _BLOCK] = False
        at += 2
    if clear.all():
        raise InvalidDataError(f"there is no monster at {start:X}h")
    rows, columns = np.nonzero(~clear)
    part = np.s_[rows.min() : rows.max() + 1, columns.min() : columns.max() + 1]
    return pixels[part], clear[part]
