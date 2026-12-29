"""The maps of Ultima III for DOS: ``.ULT`` files.

A land or a town has 64x64 tiles, what its people say, and 32 people or monsters; they are in
the map too, and the file has what is under them. A dungeon has eight levels of 16x16 cells and
a message for each. Fights are on fields of 11x11 tiles.
"""

from __future__ import annotations

__all__ = [
    "DUNGEONS",
    "Creature",
    "LANDS",
    "MapData",
    "dungeon_cells",
    "game_maps",
    "read_dungeon",
    "read_map",
]

import struct
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

from titan._dungeon_plan import Cell, plan
from titan._dos_pixels import rows_of
from titan._early_install import file_in
from titan._tile_maps import Area, Standing, TileMap
from titan.errors import InvalidDataError
from titan.u3.tiles import TILE_NAMES, read_tiles

SIDE, SLOTS = 64, 32
_TEXTS, _TEXTS_END = 0x1000, 0x1180
_TILE, _UNDER, _X, _Y, _TALK, _END = 0x1180, 0x11A0, 0x11C0, 0x11E0, 0x1200, 0x1220
LEVELS, LEVEL_SIDE, FIELD = 8, 16, 11

LANDS = {
    "sosaria": "Sosaria",
    "ambrosia": "Ambrosia",
    "british": "The castle of Lord British",
    "lcb": "LCB, the town by the castle",
    "exodus": "The castle of Exodus",
    "moon": "Moon",
    "yew": "Yew",
    "montor_e": "Montor East",
    "montor_w": "Montor West",
    "grey": "Grey",
    "dawn": "Dawn",
    "devil": "Devil Guard",
    "fawn": "Fawn",
    "death": "Death Gulch",
}
"""File, without ``.ULT`` -> what it is."""
DUNGEONS = {
    "perinian": "Perinian Depths",
    "dardin": "Dardin's Pit",
    "mine": "Mines of Morinia",
    "time": "Dungeon of Time",
    "fire": "Dungeon of Fire",
    "m": "Dungeon of Doom",
    "p": "Dungeon of Clues",
}
"""The same for the dungeons. ``M`` and ``P`` go by the first message in them."""
FIELDS = {
    "cnflct_g.ult": "Grass",
    "cnflct_b.ult": "Brush",
    "cnflct_f.ult": "Forest",
    "cnflct_c.ult": "Floors, and in dungeons",
    "cnflct_s.ult": "Pirates, from a frigate",
    "cnflct_a.ult": "Pirates, from the land",
    "cnflct_q.ult": "Sea monsters, from a frigate",
    "cnflct_m.ult": "Sea monsters, from the land",
    "cnflct_r.ult": "The land, from a frigate",
    "shrine.img": "Shrine",
    "fountain.img": "Fountain",
    "brand.img": "The hot rod",
    "time.img": "Time Lord",
}
"""Fields of 11x11 tiles -> what they are for."""

_CELLS = {
    0x00: Cell(),
    0x01: Cell("mark", "The Time Lord", "T"),
    0x02: Cell("fountain", "Fountain", color=(110, 190, 255)),
    0x03: Cell("mark", "Strange wind: the torch goes out", "~"),
    0x04: Cell("trap", "Trap", "!", (255, 120, 120)),
    0x05: Cell("mark", "Hot rod: a mark", "M", (255, 180, 90)),
    0x06: Cell("mark", "Gremlins eat food", "G", (255, 120, 120)),
    0x07: Cell("mark", "Nothing happens", "."),
    0x08: Cell("mark", "Writing", "?"),
    0x10: Cell("up", "Ladder up"),
    0x20: Cell("down", "Ladder down"),
    0x30: Cell("both", "Ladder up and down"),
    0x40: Cell("chest", "Chest"),
    0x80: Cell("wall"),
    0xA0: Cell("secret", "Secret door"),
    0xC0: Cell("door", "Door"),
}


@dataclass(frozen=True)
class Creature:
    """One of the 32 places a map has for people and monsters."""

    slot: int
    code: int
    """Four times the tile."""
    under: int
    x: int
    y: int
    talk: int
    """The text they say, counted from 1; ``0`` for none."""
    moves: int
    """``0`` stands, ``1`` wanders, ``2`` comes to the party, ``3`` attacks."""


@dataclass(frozen=True)
class MapData:
    """A land or a town."""

    cells: np.ndarray
    """The byte at ``[y, x]``, with nobody there: four times the tile."""
    creatures: tuple[Creature, ...]
    texts: tuple[bytes, ...]


def read_map(path: Path) -> MapData:
    data = path.read_bytes()
    if len(data) < _END:
        raise InvalidDataError(f"{path.name} is too short for a map")
    cells = rows_of(data, SIDE, SIDE).copy()
    creatures = []
    for slot in range(SLOTS):
        code = data[_TILE + slot]
        if code:
            x, y = data[_X + slot], data[_Y + slot]
            talk = data[_TALK + slot]
            under = data[_UNDER + slot]
            creatures.append(Creature(slot, code, under, x, y, talk & 0x3F, talk >> 6))
            if x < SIDE and y < SIDE and cells[y, x] == code:
                cells[y, x] = under
    count = struct.unpack_from("<H", data, _TEXTS)[0] // 2
    texts = []
    for number in range(min(count, (_TEXTS_END - _TEXTS) // 2)):
        at = _TEXTS + struct.unpack_from("<H", data, _TEXTS + 2 * number)[0]
        end = data.find(b"\0", at, _TEXTS_END)
        texts.append(data[at : end if end >= 0 else _TEXTS_END])
    return MapData(cells, tuple(creatures), tuple(texts))


def read_dungeon(path: Path) -> tuple[np.ndarray, tuple[str, ...]]:
    """The byte at ``[level, y, x]`` of a dungeon, and the message of each level."""
    data = path.read_bytes()
    size = LEVELS * LEVEL_SIDE
    cells = rows_of(data, LEVEL_SIDE, size).reshape(LEVELS, LEVEL_SIDE, LEVEL_SIDE)
    texts = cells.size
    messages = []
    for number in range(LEVELS):
        if len(data) < texts + 2 * LEVELS:
            break
        at = texts + struct.unpack_from("<H", data, texts + 2 * number)[0]
        words = data[at:].split(b"\0")[0].decode("cp437", "replace")
        messages.append(" ".join(words.split()))
    return cells, tuple(messages)


def dungeon_cells(level: np.ndarray) -> list[list[Cell]]:
    """The signs for one level."""
    return [
        [
            _CELLS.get(int(value)) or _CELLS.get(int(value) & 0xF0)
            or Cell("mark", f"Cell {int(value):X}h", f"{int(value):X}")
            for value in row
        ]
        for row in level
    ]  # fmt: skip


def _dungeon(path: Path) -> list[Area]:
    cells, messages = read_dungeon(path)
    return [
        plan(
            dungeon_cells(level),
            f"Level {number + 1}" + (f": {text}" if text else ""),
        )
        for number, (level, text) in enumerate(zip(cells, (*messages, *[""] * LEVELS)))
    ]


def game_maps(root: Path) -> list[TileMap]:
    """Every map in the game's folder *root*."""
    tiles = lru_cache(maxsize=1)(lambda: read_tiles(root).images)

    def land(path: Path) -> list[Area]:
        data = read_map(path)
        standing = tuple(
            Standing(one.x, one.y, one.code >> 2, TILE_NAMES.get(one.code >> 2, ""))
            for one in data.creatures
        )
        return [Area(data.cells >> 2, tiles(), standing=standing)]

    maps = [
        TileMap(key, title, lambda path=path: land(path), (path.name,))  # type: ignore[misc]
        for key, title in LANDS.items()
        for path in [file_in(root, f"{key}.ult")]
        if path is not None
    ]
    maps += [
        TileMap(
            f"dungeon:{key}",
            title,
            lambda path=path: _dungeon(path),  # type: ignore[misc]
            (path.name,),
            columns=4,
        )
        for key, title in DUNGEONS.items()
        for path in [file_in(root, f"{key}.ult")]
        if path is not None
    ]
    fields = [
        (title, path)
        for name, title in FIELDS.items()
        for path in [file_in(root, name)]
        if path is not None
    ]
    if fields:
        maps.append(
            TileMap(
                "battlefields",
                "Battlefields and shrines",
                lambda: [
                    Area(rows_of(path.read_bytes(), FIELD, FIELD), tiles(), title)
                    for title, path in fields
                ],
                ("CNFLCT_*.ULT", "*.IMG"),
            )
        )
    return maps
