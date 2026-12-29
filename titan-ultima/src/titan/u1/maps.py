"""The maps of Ultima I: the world in ``MAP.BIN``, and the two castles and eight towns of
``TCD.BIN`` that its 40 castles and towns share.

The world has half a byte for each cell, 168 a row; the towns have a byte each, column after
column. A dungeon is made anew from random numbers whenever somebody enters it, so there is
none in the files.
"""

from __future__ import annotations

__all__ = ["WORLD", "game_maps", "layout_cells", "layout_name", "world_cells"]

from functools import lru_cache
from pathlib import Path

import numpy as np

from titan._dos_pixels import rows_of
from titan._early_install import file_in
from titan._tile_maps import Area, Standing, TileMap
from titan.errors import InvalidDataError
from titan.u1.program import Place, people, places
from titan.u1.tiles import TOWN_TILES, read_tiles

WORLD = (168, 156)
TOWN = (38, 18)
LAYOUTS = 10
_TILE = np.array([0, 1, 2, 3, 4, 6, 7, 9, *[0] * 8], np.uint8)
"""What the numbers of ``MAP.BIN`` are as tiles: the second pictures of castles and towns are
left out."""
_FLOOR, _SPECIAL = 1, 51
"""From here on a cell of a town is floor where something can be done."""


def world_cells(root: Path) -> np.ndarray:
    """The tile at ``[y, x]`` of the world."""
    path = file_in(root, "MAP.BIN")
    if path is None:
        raise FileNotFoundError(f"File not found: {root / 'MAP.BIN'}")
    rows = rows_of(path.read_bytes(), WORLD[0] // 2, WORLD[1])
    return _TILE[np.stack([rows >> 4, rows & 15], -1).reshape(WORLD[1], WORLD[0])]


def layout_cells(root: Path, layout: int) -> np.ndarray:
    """What ``TCD.BIN`` has at ``[y, x]`` of town or castle *layout*."""
    path = file_in(root, "TCD.BIN")
    if path is None:
        raise FileNotFoundError(f"File not found: {root / 'TCD.BIN'}")
    size = TOWN[0] * TOWN[1]
    return rows_of(path.read_bytes(), TOWN[1], TOWN[0], layout * size).T


def layout_name(layout: int) -> tuple[str, int]:
    """``("castle", 1)`` for the first map of ``TCD.BIN``, ``("town", 1)`` for the third."""
    return ("castle", layout + 1) if layout < 2 else ("town", layout - 1)


def game_maps(root: Path, graphics: str = "ega") -> list[TileMap]:
    """Every map in the game's folder *root*, with ``ega`` or ``cga`` tiles."""

    @lru_cache(maxsize=None)
    def where() -> list[Place]:
        try:
            return places(root)
        except (OSError, InvalidDataError):
            return []

    def world() -> list[Area]:
        return [Area(world_cells(root), read_tiles(root, "TILES", graphics).images)]

    def layout_area(layout: int) -> list[Area]:
        cells = layout_cells(root, layout)
        try:
            there = [person for person in people(root) if person.layout == layout]
        except (OSError, InvalidDataError):
            there = []
        return [
            Area(
                np.where(cells >= _SPECIAL, _FLOOR, cells),
                read_tiles(root, "TOWN", graphics).images,
                standing=tuple(
                    Standing(one.x, one.y, one.tile, TOWN_TILES.get(one.tile, ""))
                    for one in there
                ),
            )
        ]

    maps = []
    if file_in(root, "MAP.BIN"):
        maps.append(TileMap("world", "The four lands", world, ("MAP.BIN",)))
    if file_in(root, "TCD.BIN"):
        for layout in range(LAYOUTS):
            names = [place.name for place in where() if place.layout == layout]
            notes = ("TCD.BIN", *([", ".join(names)] if names else []))
            kind, number = layout_name(layout)
            maps.append(
                TileMap(
                    f"{kind}:{number}",
                    f"{kind.capitalize()} {number}",
                    lambda layout=layout: layout_area(layout),  # type: ignore[misc]
                    notes,
                )
            )
    return maps
