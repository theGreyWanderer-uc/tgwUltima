"""The maps of Ultima IV: Britannia, its towns and castles, its dungeons with their rooms, and
the fields where fights are.

``WORLD.MAP`` has 8x8 pieces of 32x32 tiles one after the other. A ``.ULT`` is a town of 32x32
tiles and up to 32 people. A ``.DNG`` has eight levels of 8x8 cells, whose high half says what
is there, and then rooms of 11x11 tiles with the foes in them; a ``.CON`` is such a field alone.
"""

from __future__ import annotations

__all__ = [
    "CASTLE_FLOORS",
    "DUNGEONS",
    "Person",
    "TOWNS",
    "dungeon_levels",
    "game_maps",
    "read_people",
    "world_cells",
]

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

from titan._dungeon_plan import Cell, plan
from titan._dos_pixels import rows_of
from titan._early_install import file_in
from titan._tile_maps import Area, Standing, TileMap
from titan.u4.tiles import FRAMES, TILE_NAMES, read_tiles

TOWN_SIDE, PIECES, PEOPLE = 32, 8, 32
LEVELS, LEVEL_SIDE, FIELD = 8, 8, 11
_PEOPLE_AT = TOWN_SIDE * TOWN_SIDE
_ROOMS_AT, ROOM, _ROOM_MAP = LEVELS * LEVEL_SIDE * LEVEL_SIDE, 0x100, 0x80
_FOES, _FIELD_MAP = 16, 0x40
_BARE_FIELD = "shrine"
"""The one field without foes and a party before its tiles, and with rubbish after them."""

CASTLE_FLOORS = ("lcb_1", "lcb_2")
TOWNS = {
    "lcb": "Castle Britannia",
    "lycaeum": "The Lycaeum",
    "empath": "Empath Abbey",
    "serpent": "Serpent's Hold",
    "moonglow": "Moonglow",
    "britain": "Britain",
    "jhelom": "Jhelom",
    "yew": "Yew",
    "minoc": "Minoc",
    "trinsic": "Trinsic",
    "skara": "Skara Brae",
    "magincia": "Magincia",
    "paws": "Paws",
    "den": "Buccaneer's Den",
    "vesper": "Vesper",
    "cove": "Cove",
}
"""The towns and castles, in the order the game numbers them from 1: file, without ``.ULT``,
and name. The first has two floors, :data:`CASTLE_FLOORS`."""
DUNGEONS = {
    "deceit": "Deceit",
    "despise": "Despise",
    "destard": "Destard",
    "wrong": "Wrong",
    "covetous": "Covetous",
    "shame": "Shame",
    "hythloth": "Hythloth",
    "abyss": "The Great Stygian Abyss",
}
"""The same for the dungeons, 17 to 24."""
FIELDS = {
    "grass.con": "Grass",
    "brush.con": "Scrub",
    "forest.con": "Forest",
    "hill.con": "Hills",
    "marsh.con": "Swamp",
    "brick.con": "Brick floor",
    "bridge.con": "Bridge",
    "dungeon.con": "Dungeon entrance",
    "shore.con": "Shore",
    "shipsea.con": "Ship at sea",
    "shipshor.con": "Ship by the shore",
    "shipship.con": "Ship against ship",
    "shorship.con": "Shore against ship",
    "camp.con": "Camp",
    "inn.con": "Inn",
    "shrine.con": "Shrine",
    "dng0.con": "Corridor",
    "dng1.con": "Below a ladder up",
    "dng2.con": "At a ladder down",
    "dng3.con": "Between two ladders",
    "dng4.con": "At a chest",
    "dng5.con": "In a doorway",
    "dng6.con": "In a secret door",
    "camp.dng": "Camp in a dungeon",
}

_WATER, _RED, _PURPLE = (110, 190, 255), (255, 110, 90), (210, 130, 255)
_GREEN, _GOLD = (110, 230, 110), (240, 220, 110)
_WHOLE = {
    0x80: Cell("trap", "Wind: puts the light out", "~", _GOLD),
    0x81: Cell("trap", "Trap: falling rocks", "R", _GOLD),
    0x8E: Cell("trap", "Trap: pit", "P", _GOLD),
    0x90: Cell("fountain", "Fountain", color=_WATER),
    0x91: Cell("fountain", "Fountain: heals", "H", _WATER),
    0x92: Cell("fountain", "Fountain: acid", "A", _RED),
    0x93: Cell("fountain", "Fountain: cures", "C", _WATER),
    0x94: Cell("fountain", "Fountain: poison", "P", _GREEN),
    0xA0: Cell("field", "Poison field", color=_GREEN),
    0xA1: Cell("field", "Energy field", color=(120, 150, 255)),
    0xA2: Cell("field", "Fire field", color=_RED),
    0xA3: Cell("field", "Sleep field", color=_PURPLE),
}
_KINDS = {
    0x10: Cell("up", "Ladder up"),
    0x20: Cell("down", "Ladder down"),
    0x30: Cell("both", "Ladder up and down"),
    0x40: Cell("chest", "Chest"),
    0x50: Cell("mark", "Hole in the ceiling", "^"),
    0x60: Cell("mark", "Hole in the floor", "o"),
    0x70: Cell("altar", "Magic orb", color=_PURPLE),
    0xB0: Cell("altar", "Altar", color=_GOLD),
    0xC0: Cell("door", "Door"),
    0xE0: Cell("secret", "Secret door"),
}
_ROOM_KIND, _WALL_KIND = 0xD0, 0xF0
_FIRST_MONSTER = 0x90


@dataclass(frozen=True)
class Person:
    """One of the 32 places a town has for people."""

    slot: int
    tile: int
    x: int
    y: int
    moves: int
    """``0`` stands, ``0x01`` wanders, ``0x80`` follows, ``0xFF`` attacks."""
    talk: int
    """Their conversation, counted from 1; ``0`` for none."""


def world_cells(root: Path) -> np.ndarray:
    """The tile at ``[y, x]`` of Britannia, 256x256."""
    path = file_in(root, "WORLD.MAP")
    if path is None:
        raise FileNotFoundError(f"File not found: {root / 'WORLD.MAP'}")
    side = PIECES * TOWN_SIDE
    pieces = rows_of(path.read_bytes(), side * side, 1).reshape(
        PIECES, PIECES, TOWN_SIDE, TOWN_SIDE
    )
    return pieces.swapaxes(1, 2).reshape(side, side)


def read_people(path: Path) -> list[Person]:
    """Who is in the town whose ``.ULT`` is *path*."""
    table = rows_of(path.read_bytes(), PEOPLE, 8, _PEOPLE_AT)
    return [
        Person(slot, *(int(table[row, slot]) for row in (0, 1, 2, 6, 7)))
        for slot in range(PEOPLE)
        if table[0, slot]
    ]


def dungeon_levels(path: Path) -> np.ndarray:
    """The byte at ``[level, y, x]`` of a dungeon."""
    rows = rows_of(path.read_bytes(), LEVEL_SIDE, LEVELS * LEVEL_SIDE)
    return rows.reshape(LEVELS, LEVEL_SIDE, LEVEL_SIDE)


def room_title(level: int, value: int, rooms: int) -> str:
    """What a room cell is called: rooms are numbered from 1, and the Abyss has 16 for each
    two levels."""
    number = value & 15
    return str((level // 2 * 16 if rooms > 16 else 0) + number + 1)


def dungeon_signs(levels: np.ndarray, rooms: int) -> list[list[list[Cell]]]:
    """The signs of a dungeon with *rooms* rooms."""

    def sign(level: int, value: int) -> Cell:
        kind, low = value & 0xF0, value & 0x0F
        if value == 0:
            return Cell()
        if value in _WHOLE:
            return _WHOLE[value]
        if kind == _WALL_KIND:
            return Cell("wall")
        if kind == _ROOM_KIND:
            return Cell("room", "Room, by its number", room_title(level, value, rooms))
        if kind in _KINDS:
            return _KINDS[kind]
        if kind == 0 and low:
            name = FRAMES[_FIRST_MONSTER + 4 * (low - 1)][0]
            return Cell("mark", name, name[:2], _RED)
        return Cell("mark", f"Cell {value:X}h", f"{value:X}")

    return [
        [[sign(level, int(value)) for value in row] for row in rows]
        for level, rows in enumerate(levels)
    ]


def game_maps(root: Path, graphics: str = "ega") -> list[TileMap]:
    """Every map in the game's folder *root*, with ``ega`` or ``cga`` tiles."""
    tiles = lru_cache(maxsize=1)(lambda: read_tiles(root, graphics).images)

    def town(path: Path, title: str = "") -> Area:
        standing = tuple(
            Standing(one.x, one.y, one.tile, TILE_NAMES.get(one.tile, ""))
            for one in read_people(path)
        )
        cells = rows_of(path.read_bytes(), TOWN_SIDE, TOWN_SIDE)
        return Area(cells, tiles(), title, standing)

    def field(path: Path, title: str) -> Area:
        start = 0 if path.stem.casefold() == _BARE_FIELD else _FIELD_MAP
        cells = rows_of(path.read_bytes(), FIELD, FIELD, start)
        return Area(cells, tiles(), title)

    def room(data: bytes, number: int) -> Area:
        start = _ROOMS_AT + number * ROOM
        foes = rows_of(data, _FOES, 3, start + _FOES)
        standing = tuple(
            Standing(int(x), int(y), int(tile), TILE_NAMES.get(int(tile), ""))
            for tile, x, y in foes.T
            if tile
        )
        cells = rows_of(data, FIELD, FIELD, start + _ROOM_MAP)
        return Area(cells, tiles(), f"Room {number + 1}", standing)

    def rooms_of(path: Path) -> int:
        return max(0, (path.stat().st_size - _ROOMS_AT) // ROOM)

    def dungeon(path: Path) -> list[Area]:
        signs = dungeon_signs(dungeon_levels(path), rooms_of(path))
        return [plan(rows, f"Level {n + 1}") for n, rows in enumerate(signs)]

    def rooms(path: Path) -> list[Area]:
        data = path.read_bytes()
        return [room(data, number) for number in range(rooms_of(path))]

    maps = []
    if world := file_in(root, "WORLD.MAP"):
        maps.append(
            TileMap(
                "britannia",
                "Britannia",
                lambda: [Area(world_cells(root), tiles())],
                (world.name,),
            )
        )
    for key, title in TOWNS.items():
        files = CASTLE_FLOORS if key == "lcb" else (key,)
        paths = [path for name in files if (path := file_in(root, f"{name}.ult"))]
        if paths:
            maps.append(
                TileMap(
                    key,
                    title,
                    lambda paths=paths: [  # type: ignore[misc]
                        town(path, f"Floor {n + 1}" if len(paths) > 1 else "")
                        for n, path in enumerate(paths)
                    ],
                    tuple(path.name for path in paths),
                )
            )
    dungeons = [
        (key, title, path)
        for key, title in DUNGEONS.items()
        if (path := file_in(root, f"{key}.dng"))
    ]
    for key, title, path in dungeons:
        maps.append(
            TileMap(
                f"dungeon:{key}",
                title,
                lambda path=path: dungeon(path),  # type: ignore[misc]
                (path.name,),
                columns=4,
            )
        )
    for key, title, path in dungeons:
        if rooms_of(path):
            maps.append(
                TileMap(
                    f"rooms:{key}",
                    f"{title}, the rooms",
                    lambda path=path: rooms(path),  # type: ignore[misc]
                    (path.name,),
                    columns=8 if rooms_of(path) > 16 else 4,
                )
            )
    fields = [
        (title, path) for name, title in FIELDS.items() if (path := file_in(root, name))
    ]
    if fields:
        maps.append(
            TileMap(
                "battlefields",
                "Battlefields",
                lambda: [field(path, title) for title, path in fields],
                ("*.CON",),
            )
        )
    return maps
