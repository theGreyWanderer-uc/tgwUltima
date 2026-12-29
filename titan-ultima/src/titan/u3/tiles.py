"""The tiles of Ultima III for DOS: ``SHAPES.ULT``, 80 of 16x16 pixels in CGA's four colours,
the even rows of each first.

The first 64 are what a map can have. The other 16 are second pictures: of the tiles 16 to 30,
the people and monsters, and of 12, the whirlpool.
"""

from __future__ import annotations

__all__ = ["CREATURES", "SECOND_FRAMES", "TILE_NAMES", "read_tiles"]

from pathlib import Path

import numpy as np

from titan._dos_pixels import CGA, Sheet, even_rows_first, packed2, rows_of
from titan._early_install import file_in

_SIDE, _LINE = 16, 4
_LETTERS = "ABCDEFGHIUYLMNOPWRST"

TILE_NAMES: dict[int, str] = {
    0: "Water", 1: "Grass", 2: "Brush", 3: "Forest", 4: "Mountains", 5: "Dungeon",
    6: "Towne", 7: "Castle", 8: "Floor", 9: "Chest", 10: "Horse", 11: "Frigate",
    12: "Whirlpool", 13: "Serpent", 14: "Man-O-War", 15: "Pirate", 16: "Merchant",
    17: "Jester", 18: "Guard", 19: "Lord British", 20: "Fighter", 21: "Cleric",
    22: "Wizard", 23: "Thief", 24: "Orc", 25: "Skeleton", 26: "Giant", 27: "Daemon",
    28: "Pincher", 29: "Dragon", 30: "Balron", 31: "Exodus", 32: "Force field",
    33: "Lava", 34: "Moon gate", 35: "Wall", 36: "Void", 37: "Wall",
    **{38 + n: f"Letter {letter}" for n, letter in enumerate(_LETTERS)},
    58: "Snake", 59: "Snake", 60: "Magic", 61: "Fire", 62: "Shrine", 63: "Ranger",
}  # fmt: skip
"""Tile number -> what it shows."""

SECOND_FRAMES = {**{tile: 48 + tile for tile in range(16, 31)}, 12: 79}
"""Tile -> the tile the game shows in turn with it."""

CREATURES = (13, 14, 15, *range(16, 32), 63)
"""The tiles of whoever can be met, and the party's own."""


def read_tiles(root: Path) -> Sheet:
    path = file_in(root, "SHAPES.ULT")
    if path is None:
        raise FileNotFoundError(f"File not found: {root / 'SHAPES.ULT'}")
    data = path.read_bytes()
    count = max(1, len(data) // (_SIDE * _LINE))
    rows = rows_of(data, _LINE, _SIDE * count)
    drawn = [even_rows_first(rows[n * _SIDE : (n + 1) * _SIDE]) for n in range(count)]
    return Sheet.cut(packed2(np.concatenate(drawn)), _SIDE, CGA)
