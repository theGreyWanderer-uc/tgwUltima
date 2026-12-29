"""What Ultima II keeps in its program ``ULTIMAII.EXE``: its 64 tiles, and the coordinates of
the planets.

The program isn't packed. Its data start at 0x7410 of what DOS loads; the addresses here count
from there.
"""

from __future__ import annotations

__all__ = ["CREATURES", "TILES", "TILE_NAMES", "read_tiles"]

import struct
from pathlib import Path

import numpy as np

from titan._dos_pixels import CGA, Sheet, packed2, rows_of
from titan._dos_program import program_image
from titan._early_install import file_in
from titan.errors import InvalidDataError

_DATA, _TILE_TABLE = 0x7410, 0x05B0
TILES, _SIDE, _LINE = 64, 16, 4
_HEADER = bytes((_LINE, _SIDE))

TILE_NAMES: dict[int, str] = {
    0: "Water", 1: "Marsh", 2: "Grass", 3: "Woods", 4: "Mountains", 5: "Village",
    6: "Towne", 7: "Tower", 8: "Castle", 9: "Dungeon", 10: "Sign",
    11: "Sea serpent", 12: "Orc", 13: "Daemon", 14: "Devil", 15: "Balron",
    16: "Minax", 17: "Horse", 18: "Frigate", 19: "Plane", 20: "Rocket",
    21: "Armour", 22: "Weapon", 23: "Force field", 24: "Guard", 25: "Jester",
    26: "Merchant", 27: "King", 28: "Brick floor", 29: "Black", 30: "Wall",
    31: "Counter",
    **{32 + n: f"Letter {letter}" for n, letter in enumerate("ABCDEFGHIJKLMNOP")},
    40: "Letter I, a locked door", 48: "Time door",
    **{49 + n: f"Letter {letter}" for n, letter in enumerate("RSTUVWXYZ")},
    60: "Fighter", 61: "Cleric", 62: "Wizard", 63: "Thief",
}  # fmt: skip
"""Tile number -> what it shows. A byte of a map is four times the number."""

CREATURES = (11, 12, 13, 14, 15, 16, 18, 24, 25, 26, 27, 60, 61, 62, 63)
"""The tiles of whoever can be met; the frigate's is the pirates' too."""


def read_tiles(root: Path) -> Sheet:
    """The 64 tiles, from the table of where each is."""
    path = file_in(root, "ULTIMAII.EXE")
    if path is None:
        raise FileNotFoundError(f"File not found: {root / 'ULTIMAII.EXE'}")
    data = program_image(path.read_bytes())[_DATA:]
    if len(data) < _TILE_TABLE + 2 * TILES:
        raise InvalidDataError(f"{path.name} is too short to be the game's")
    drawn = []
    for at in struct.unpack_from(f"<{TILES}H", data, _TILE_TABLE):
        if data[at : at + 2] != _HEADER:
            raise InvalidDataError(f"{path.name} has no tiles where they should be")
        drawn.append(rows_of(data, _LINE, _SIDE, at + 2))
    return Sheet.cut(packed2(np.concatenate(drawn)), _SIDE, CGA)
