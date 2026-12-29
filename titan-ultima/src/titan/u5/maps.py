"""The maps of Ultima V: Britannia and the Underworld, the towns with their floors, the dungeons
with their rooms, the fields where fights are, and the scenes that have a map of their own.

``BRIT.DAT`` has pieces of 16x16 tiles, without those that are nothing but water; a table in
``DATA.OVL`` says where each goes. ``UNDER.DAT`` has all of its pieces. Four files hold the floors
of eight places each, 32x32 tiles a floor, and an ``.NPC`` beside each of them who is there and
where they are at which hour.
"""

from __future__ import annotations

__all__ = [
    "Person",
    "dungeon_cells",
    "game_maps",
    "read_people",
    "schedule_slot",
    "world_cells",
]

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Sequence

import numpy as np

from titan._dos_pixels import rows_of
from titan._dungeon_plan import Cell, plan
from titan._early_install import file_in
from titan._tile_maps import Area, Standing, TileMap
from titan.u5.tables import DUNGEONS, Place, read_places, read_writing, world_chunks
from titan.u5.tiles import read_tiles, tile_names

CHUNK, WORLD, FLOOR, FIELD = 16, 16, 32, 11
_ALL_WATER, _WATER = 255, 1
PEOPLE, _RECORD = 32, 0x240
_TYPES, _TALKS = 0x200, 0x220
PEOPLE_TILES = 0x100
LEVELS, _SIDE = 8, 8
ROOM, ROOMS, _FOES = 0x160, 16, 16
_NO_ROOMS = "despise"
FIELDS = (
    "Camp", "Swamp", "Grass", "Scrub", "Desert", "Forest", "Hills", "Bridge",
    "Building", "Corridor", "Shadowlord", "Ship at sea", "Shore against ship",
    "Ship against shore", "Ship against ship", "Shore",
)  # fmt: skip
_SCENES = (
    ("Before Blackthorn", 0x000),
    ("Shrine", 0x0B0),
    ("Chamber of the Codex", 0x160),
    ("Lord British's prison", 0x210),
)
_STORY_AT, _STORY_PARTS, _STORY_SIZE = 0x2C0, 4, (19, 4)

_WHITE = (235, 235, 235)
_BLUE, _RED, _PURPLE = (110, 190, 255), (255, 110, 90), (210, 130, 255)
_GREEN, _GOLD = (110, 230, 110), (240, 220, 110)
_WHOLE = {
    0x50: Cell("fountain", "Fountain: cures", "C", _BLUE),
    0x51: Cell("fountain", "Fountain: heals", "H", _BLUE),
    0x52: Cell("fountain", "Fountain: poison", "P", _GREEN),
    0x60: Cell("trap", "Open pit", color=_GOLD),
    0x61: Cell("trap", "Trap: hidden pit", "P", _GOLD),
    0x62: Cell("trap", "Trap: bomb", "B", _GOLD),
    0x80: Cell("field", "Sleep field", color=_PURPLE),
    0x81: Cell("field", "Poison field", color=_GREEN),
    0x82: Cell("field", "Fire field", color=_RED),
    0x83: Cell("field", "Electric field", color=(120, 150, 255)),
}
_KINDS = {
    0x00: Cell(),
    0x10: Cell("up", "Ladder up"),
    0x20: Cell("down", "Ladder down"),
    0x30: Cell("both", "Ladder up and down"),
    0x40: Cell("chest", "Chest"),
    0x50: Cell("fountain", "Fountain: tastes bad", "-", _BLUE),
    0x70: Cell("mark", "Open chest", "x", _GOLD),
    0x80: Cell("field", "Energy field", color=_WHITE),
    0x90: Cell(),
    0xB0: Cell("wall"),
    0xD0: Cell("secret", "Secret door"),
    0xE0: Cell("door", "Door"),
}
_ROOM_KINDS = (0xA0, 0xF0)
_BLOCKED = 0xC0
_BRICKS, _MINE = ("deceit", "wrong", "covetous"), ("shame", "hythloth")
_WRITTEN = 0xB0
_VISITED = 8


@dataclass(frozen=True)
class Person:
    """One of the 32 places an ``.NPC`` file has for the people of a town."""

    slot: int
    tile: int
    talk: int
    """The number of their conversation in the ``.TLK``; ``0`` for none."""
    moves: tuple[int, int, int]
    spots: tuple[tuple[int, int, int], ...]
    """Three places: x, y and floor, counted from the ground floor."""
    times: tuple[int, int, int, int]
    """The hours at which they go to the first, second, third and again the second."""

    def at(self, hour: int) -> tuple[int, int, int]:
        """Where they are, or on their way to, at *hour*."""
        return self.spots[schedule_slot(self.times, hour)]


def schedule_slot(times: Sequence[int], hour: int) -> int:
    """Which of the three places of a schedule is for *hour*, worked out as the game does: the
    time that is the least long ago, the first of those that are the same."""
    ago = [(hour - time) & 0xFF for time in times]
    return (0, 1, 2, 1)[ago.index(min(ago))]


def _need(root: Path, name: str) -> Path:
    path = file_in(root, name)
    if path is None:
        raise FileNotFoundError(f"File not found: {root / name}")
    return path


def world_cells(root: Path, underworld: bool = False) -> np.ndarray:
    """The tile at ``[y, x]`` of Britannia or the Underworld, 256x256."""
    data = _need(root, "UNDER.DAT" if underworld else "BRIT.DAT").read_bytes()
    count = WORLD * WORLD if underworld else len(data) // (CHUNK * CHUNK)
    pieces = rows_of(data, CHUNK, count * CHUNK).reshape(count, CHUNK, CHUNK)
    order = np.arange(WORLD * WORLD)
    if not underworld:
        water = np.full((1, CHUNK, CHUNK), _WATER, np.uint8)
        pieces = np.concatenate([pieces, water])
        order = np.frombuffer(world_chunks(root), np.uint8).astype(int)
        order = np.where((order == _ALL_WATER) | (order >= count), count, order)
    side = WORLD * CHUNK
    world = pieces[order].reshape(WORLD, WORLD, CHUNK, CHUNK)
    return world.swapaxes(1, 2).reshape(side, side)


def read_people(root: Path, place: Place) -> list[Person]:
    """Who is in *place*."""
    path = file_in(root, f"{place.file}.NPC")
    if path is None:
        return []
    record = rows_of(path.read_bytes(), _RECORD, 1, place.index * _RECORD)[0]
    people = []
    for slot in range(1, PEOPLE):  # the first is kept for the party
        kind = int(record[_TYPES + slot])
        if not kind:
            continue
        row = [int(value) for value in record[slot * 16 : slot * 16 + 16]]
        floors = [level - 256 if level > 127 else level for level in row[9:12]]
        people.append(
            Person(
                slot,
                PEOPLE_TILES + kind,
                int(record[_TALKS + slot]),
                (row[0], row[1], row[2]),
                tuple(zip(row[3:6], row[6:9], floors)),
                (row[12], row[13], row[14], row[15]),
            )
        )
    return people


def dungeon_cells(root: Path) -> np.ndarray:
    """The byte at ``[dungeon, level, y, x]``."""
    data = _need(root, "DUNGEON.DAT").read_bytes()
    rows = rows_of(data, _SIDE, len(DUNGEONS) * LEVELS * _SIDE)
    return rows.reshape(len(DUNGEONS), LEVELS, _SIDE, _SIDE)


def dungeon_sign(value: int, dungeon: str = "", writing: Sequence[str] = ()) -> Cell:
    """The sign of a cell of *dungeon*; *writing* is what is written on its walls."""
    kind, low = value & 0xF0, value & 0x0F
    if kind == _BLOCKED:
        words = "Stalactite" if dungeon not in _MINE else "Caved in passage"
        if dungeon in _BRICKS:
            words = "Remains of an adventurer"
        return Cell("mark", f"{words}, no way through", words[0], (170, 160, 150))
    if kind in _ROOM_KINDS:
        return Cell("room", "Room, by its number", str(low + 1))
    if kind == _WRITTEN and 0 < low <= len(writing):
        return Cell("wall", f'{low}: "{writing[low - 1]}" on the wall', str(low))
    if kind < 0x90:
        value &= ~_VISITED
    return _WHOLE.get(value) or _KINDS.get(kind) or Cell("mark", f"Cell {value:X}h")


def rooms_at(dungeon: str) -> int:
    """Where the 16 rooms of *dungeon* start in ``DUNGEON.CBT``; -1 if it has none."""
    with_rooms = [key for key in DUNGEONS if key != _NO_ROOMS]
    return with_rooms.index(dungeon) * ROOMS * ROOM if dungeon in with_rooms else -1


def game_maps(root: Path, graphics: str = "ega", hour: int = 12) -> list[TileMap]:
    """Every map in the game's folder *root*, with ``ega`` or ``cga`` tiles and people where
    they are at *hour*."""
    tiles = lru_cache(maxsize=1)(lambda: read_tiles(root, graphics).images)
    names = lru_cache(maxsize=1)(lambda: tile_names(root))

    def town(place: Place) -> list[Area]:
        data = _need(root, f"{place.file}.DAT").read_bytes()
        people = [(one, one.at(hour)) for one in read_people(root, place)]
        areas = []
        for level in range(place.floors):
            start = (place.first + level) * FLOOR * FLOOR
            standing = tuple(
                Standing(x, y, one.tile, names().get(one.tile, ""))
                for one, (x, y, floor) in people
                if floor + place.ground == level
            )
            cells = rows_of(data, FLOOR, FLOOR, start)
            title = place.floor_name(level) if place.floors > 1 else ""
            areas.append(Area(cells, tiles(), title, standing))
        return areas

    def field(path: Path, start: int, title: str, foes: bool = True) -> Area:
        rows = rows_of(path.read_bytes(), 32, FIELD, start)
        standing = tuple(
            Standing(
                int(x),
                int(y),
                PEOPLE_TILES + int(kind),
                names().get(PEOPLE_TILES + int(kind), ""),
            )
            for kind, x, y in rows[5:8, FIELD : FIELD + _FOES].T
            if kind and foes
        )
        return Area(rows[:, :FIELD], tiles(), title, standing)

    def dungeon(index: int, key: str) -> list[Area]:
        levels, writing = dungeon_cells(root)[index], read_writing(root)[index]
        return [
            plan(
                [
                    [dungeon_sign(int(value), key, writing) for value in row]
                    for row in rows
                ],
                f"Level {n + 1}",
            )
            for n, rows in enumerate(levels)
        ]

    def scenes(path: Path) -> list[Area]:
        data = path.read_bytes()
        areas = [
            Area(rows_of(data, 16, FIELD, start)[:, :FIELD], tiles(), title)
            for title, start in _SCENES
        ]
        wide, high = _STORY_SIZE
        for part in range(_STORY_PARTS):
            rows = rows_of(data, 32, high, _STORY_AT + part * high * 32)
            title = f"Introduction, {part + 1}"
            areas.append(Area(rows[:, :wide], tiles(), title))
        return areas

    maps = []
    tables = file_in(root, "DATA.OVL")
    if tables and file_in(root, "BRIT.DAT"):
        maps.append(
            TileMap(
                "britannia",
                "Britannia",
                lambda: [Area(world_cells(root), tiles())],
                ("BRIT.DAT",),
            )
        )
    if file_in(root, "UNDER.DAT"):
        maps.append(
            TileMap(
                "underworld",
                "The Underworld",
                lambda: [Area(world_cells(root, True), tiles())],
                ("UNDER.DAT",),
            )
        )
    for place in read_places(root) if tables else ():
        if file_in(root, f"{place.file}.DAT"):
            maps.append(
                TileMap(
                    place.key,
                    place.name,
                    lambda place=place: town(place),  # type: ignore[misc]
                    (f"{place.file}.DAT",),
                )
            )
    if tables and file_in(root, "DUNGEON.DAT"):
        for index, (key, title) in enumerate(DUNGEONS.items()):
            maps.append(
                TileMap(
                    f"dungeon:{key}",
                    title,
                    lambda index=index, key=key: dungeon(index, key),  # type: ignore[misc]
                    ("DUNGEON.DAT",),
                    columns=4,
                )
            )
    if rooms := file_in(root, "DUNGEON.CBT"):
        for key, title in DUNGEONS.items():
            if (first := rooms_at(key)) >= 0:
                maps.append(
                    TileMap(
                        f"rooms:{key}",
                        f"{title}, the rooms",
                        lambda first=first: [  # type: ignore[misc]
                            field(rooms, first + n * ROOM, f"Room {n + 1}")
                            for n in range(ROOMS)
                        ],
                        (rooms.name,),
                        columns=4,
                    )
                )
    if fields := file_in(root, "BRIT.CBT"):
        maps.append(
            TileMap(
                "battlefields",
                "Battlefields",
                lambda: [
                    field(fields, n * ROOM, title, foes=False)
                    for n, title in enumerate(FIELDS)
                ],
                (fields.name,),
            )
        )
    if special := file_in(root, "MISCMAPS.DAT"):
        maps.append(
            TileMap(
                "scenes",
                "Scenes with a map of their own",
                lambda: scenes(special),
                (special.name,),
                columns=4,
            )
        )
    return maps
