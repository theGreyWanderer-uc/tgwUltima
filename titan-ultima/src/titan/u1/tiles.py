"""The tiles of Ultima I, and what they show.

``EGATILES.BIN`` has 52 tiles of 16x16 pixels in four planes a row and ``CGATILES.BIN`` the same
in CGA's two bits a pixel; ``T1KTILES.BIN``, for the Tandy 1000, has the pictures of the first
one packed another way. Towns and castles have 51 tiles of 8x8 pixels (``EGATOWN.BIN``), and the
last fight 19 of 16x16 (``EGAMOND.BIN``).
"""

from __future__ import annotations

__all__ = [
    "LAST_FIGHT",
    "MONSTERS",
    "TOWN_TILES",
    "WORLD_TILES",
    "read_tiles",
]

from pathlib import Path

from titan._dos_pixels import CGA, EGA, Sheet, packed2, planes4, rows_of
from titan._early_install import file_in

FIRST_MONSTER = 19
MONSTERS = (
    "Ness creature", "Giant squid", "Dragon turtle", "Pirate ship", "Hood", "Bear",
    "Hidden archer", "Dark knight", "Evil trent", "Thief", "Orc", "Knight",
    "Necromancer", "Evil ranger", "Wandering warlock",
)  # fmt: skip
"""The monsters of the world as the program names them; each has two tiles, from
:data:`FIRST_MONSTER` on."""

WORLD_TILES: dict[int, str] = {
    0: "Water", 1: "Grass", 2: "Woods", 3: "Mountains", 4: "Castle", 5: "Castle",
    6: "Sign", 7: "Town", 8: "Town", 9: "Dungeon", 10: "The player on foot",
    11: "Horse", 12: "Cart", 13: "Raft", 14: "Frigate", 15: "Frigate", 16: "Aircar",
    17: "Shuttle", 18: "Time machine",
    **{FIRST_MONSTER + 2 * n + frame: name
       for n, name in enumerate(MONSTERS) for frame in (0, 1)},
    49: "Magic missile", 50: "Shot",
}  # fmt: skip
"""Tile number -> what it shows, in ``EGATILES.BIN``."""

TOWN_TILES: dict[int, str] = {
    0: "Water", 1: "Floor", 11: "Door", 17: "Guard", 18: "The player", 19: "Bard",
    20: "King", 21: "Merchant", 22: "Princess", 23: "Wall", 50: "Wench or lecher",
}  # fmt: skip
"""The same for ``EGATOWN.BIN``, as far as the program shows what they are."""

LAST_FIGHT = "MOND"
_SIZES = {"TILES": 16, "TOWN": 8, LAST_FIGHT: 16}


def read_tiles(root: Path, kind: str = "TILES", graphics: str = "ega") -> Sheet:
    """The tiles of ``EGA<kind>.BIN`` or ``CGA<kind>.BIN``: ``TILES``, ``TOWN`` or ``MOND``."""
    name = f"{graphics.upper()}{kind}.BIN"
    path = file_in(root, name)
    if path is None:
        raise FileNotFoundError(f"File not found: {root / name}")
    data, size = path.read_bytes(), _SIZES[kind]
    line = size // (4 if graphics == "cga" else 2)
    rows = rows_of(data, line, len(data) // (line * size) * size)
    if graphics == "cga":
        return Sheet.cut(packed2(rows), size, CGA)
    return Sheet.cut(planes4(rows), size, EGA)
