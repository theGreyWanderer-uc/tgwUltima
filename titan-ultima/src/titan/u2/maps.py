"""The maps of Ultima II, each a file of 4 KB: ``MAPX20`` and ``MAPG30``.

The letter says whether it is the Earth (``X``) or another planet (``G``), the first digit the
time on Earth or which planet, and the last what it is: the surface, a village, a towne or a
castle of 64x64 tiles, or a tower or dungeon of 16 levels, 16x16 cells each. ``MON`` instead of
``MAP`` is who is there; they are in the map too, and the file has what is under them.
"""

from __future__ import annotations

__all__ = [
    "DEFAULT_MAP",
    "KINDS",
    "ZONES",
    "Creature",
    "MapFile",
    "game_maps",
    "map_files",
    "read_creatures",
    "surface_cells",
]

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

from titan._dungeon_plan import Cell, plan
from titan._dos_pixels import rows_of
from titan._early_install import file_in
from titan._tile_maps import Area, Standing, TileMap
from titan.u2.program import TILE_NAMES, read_tiles

ZONES = {
    "x0": "The Time of Legends",
    "x1": "9,000,000 B.C.",
    "x2": "1423 B.C.",
    "x3": "1990 A.D.",
    "x4": "2112 A.D.",
    "g1": "Mercury",
    "g2": "Venus",
    "g3": "Mars",
    "g4": "Jupiter",
    "g5": "Saturn",
    "g6": "Uranus",
    "g7": "Neptune",
    "g8": "Pluto",
    "g9": "Planet X",
}
"""Letter and first digit of a file -> when or where that is."""
KINDS = ("", "village", "towne", "castle", "tower", "dungeon")
"""What the last digit says; 0 is the surface."""
DEFAULT_MAP = "x20"
"""The Earth where the game starts."""
SIDE, LEVELS, LEVEL_SIDE = 64, 16, 16
SLOTS = 32

DUNGEON_MONSTERS = (
    "", "Orc", "Ghost", "Carrion creeper", "Viper", "Gremlin", "Minotaur", "Balron",
)  # fmt: skip
_CELLS = {
    0x00: Cell(),
    0x10: Cell("up", "Ladder up"),
    0x20: Cell("down", "Ladder down"),
    0x30: Cell("both", "Ladder up and down"),
    0x40: Cell("chest", "Chest"),
    0x80: Cell("wall"),
    0xC0: Cell("door", "Door"),
    0xE0: Cell("secret", "Secret door"),
}


@dataclass(frozen=True)
class MapFile:
    """One of the game's maps."""

    key: str
    """The end of its file names, in lower case: ``"x20"``."""
    path: Path

    @property
    def zone(self) -> str:
        return ZONES[self.key[:2]]

    @property
    def kind(self) -> str:
        """``""`` for a surface, else one of :data:`KINDS`."""
        return KINDS[int(self.key[2])]

    @property
    def title(self) -> str:
        return f"{self.zone}, {self.kind}" if self.kind else self.zone

    @property
    def underground(self) -> bool:
        return self.kind in ("tower", "dungeon")


@dataclass(frozen=True)
class Creature:
    """One of the 32 places a ``MON`` file has for who is on a map."""

    slot: int
    x: int
    y: int
    hits: int
    code: int
    """Four times the tile; in a tower or dungeon, one of :data:`DUNGEON_MONSTERS`."""
    under: int
    """What the map has there without them; in a tower or dungeon, the level."""
    mood: int


def map_files(root: Path) -> list[MapFile]:
    """The maps in the folder *root*, the Earth first."""
    found = []
    for zone in ZONES:
        for kind in range(len(KINDS)):
            path = file_in(root, f"MAP{zone}{kind}")
            if path is not None:
                found.append(MapFile(f"{zone}{kind}", path))
    return found


def read_creatures(root: Path, key: str) -> list[Creature]:
    """Who is on the map *key*; none when it has no ``MON`` file."""
    path = file_in(root, f"MON{key}")
    if path is None:
        return []
    table = rows_of(path.read_bytes(), SLOTS, 8)
    return [
        Creature(slot, *(int(value) for value in table[:6, slot]))
        for slot in range(SLOTS)
        if table[3, slot]
    ]


def surface_cells(info: MapFile, creatures: list[Creature]) -> np.ndarray:
    """The byte at ``[y, x]`` of a map of 64x64, with nobody on it."""
    cells = rows_of(info.path.read_bytes(), SIDE, SIDE).copy()
    for one in creatures:
        if one.x < SIDE and one.y < SIDE and cells[one.y, one.x] == one.code:
            cells[one.y, one.x] = one.under
    return cells


def _underground(info: MapFile, creatures: list[Creature]) -> list[Area]:
    levels = rows_of(info.path.read_bytes(), LEVEL_SIDE, LEVEL_SIDE * LEVELS)
    there = {(one.under, one.y, one.x): one.code & 7 for one in creatures}
    found = []
    for level in range(LEVELS):
        rows = []
        for y in range(LEVEL_SIDE):
            row = []
            for x in range(LEVEL_SIDE):
                value = int(levels[level * LEVEL_SIDE + y, x])
                cell = _CELLS.get(value & 0xF0) or Cell(
                    "mark", f"Cell {value & 0xF0:X}h", f"{value & 0xF0:X}"
                )
                kind = there.get((level, y, x), 0)
                if kind and cell == Cell():
                    name = DUNGEON_MONSTERS[kind]
                    cell = Cell("mark", name, name[:2], (255, 120, 120))
                row.append(cell)
            rows.append(row)
        found.append(plan(rows, f"Level {level + 1}"))
    return found


def game_maps(root: Path) -> list[TileMap]:
    """Every map in the game's folder *root*."""
    tiles = lru_cache(maxsize=1)(lambda: read_tiles(root).images)

    def areas(info: MapFile) -> list[Area]:
        creatures = read_creatures(root, info.key)
        if info.underground:
            return _underground(info, creatures)
        standing = tuple(
            Standing(one.x, one.y, one.code >> 2, TILE_NAMES.get(one.code >> 2, ""))
            for one in creatures
        )
        cells = surface_cells(info, creatures) >> 2
        return [Area(cells, tiles(), standing=standing)]

    return [
        TileMap(
            info.key,
            info.title,
            lambda info=info: areas(info),  # type: ignore[misc]
            (info.path.name.upper(),),
            columns=4 if info.underground else 0,
        )
        for info in map_files(root)
    ]
