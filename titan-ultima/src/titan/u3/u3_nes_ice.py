"""The snow and ice of Ambrosia, built as Serpent Isle builds its frozen north.

Every number here is one of Serpent Isle's: a terrain definition of its ``U7CHUNKS`` or a
shape. How they go together was read from its own map (chunks 40-101 across, 5-60 down):

* **Coast.** A coast chunk is known by which of its corners are ice. Chunks side by side
  always agree on the corners they share, so any that do can meet.
* **Mountains.** One set of four 64x64 pieces a chunk, five levels up: a ridge follows the
  edge of the mountains. The chunks around them have the foot of the rock, by the sides the
  mountains are on. Inside the ridge Serpent Isle has a flat plain; here it is filled with
  tops (``u3_nes_ice_tops``).
"""

from __future__ import annotations

__all__ = ["CLOSED", "COAST", "FOOT", "ROCKY_COAST", "build_ice_land"]

import random
from collections import Counter
from typing import Any

from titan.u3.u3_nes_ice_tops import Piece, Square, lay_tops
from titan.u3.u3_nes_terrain import (
    U3_SOURCE_SIZE,
    U3_TO_U7_CHUNK_SCALE,
    derived_terrain_definition,
    weighted_choice,
)
from titan.u7.map import C_NUM_CHUNKS, C_TILES_PER_CHUNK
from titan.u7.shape import FIRST_OBJ_SHAPE

_GRASS, _BRUSH, _FOREST, _WATER, _MOUNTAIN = 0x0, 0x1, 0x2, 0x3, 0x4

SNOW = {886: 3, 2942: 2}
"""Bare snow, as weights by definition."""
PLAIN = {
    **{886: 45, 2942: 30},
    **{887: 5, 1461: 3, 1412: 2, 1575: 2, 1488: 2, 1492: 2, 1019: 2, 1020: 2},
    **{804: 1, 805: 1, 2943: 1, 1047: 1, 715: 1},
}
"""Snow with now and then a rock, a hollow, a crack or a drift. For grass."""
BRUSH = {
    **{886: 5, 2942: 4, 2811: 5, 1465: 3, 1477: 3},
    **{1677: 1, 2176: 1, 2634: 1, 1461: 1},
}
"""Snow with a fir here and there, and seldom a bare tree. For brush."""
SEA = {
    **{2859: 60, 1422: 14, 1462: 12},
    **{2857: 3, 151: 2, 2856: 2, 2858: 2, 1573: 1, 204: 1},
}
"""Water with small ice in it, and a floe at times."""

COAST: dict[tuple[bool, bool, bool, bool], dict[int, int]] = {
    (False, False, False, True): {1860: 1},
    (False, False, True, False): {109: 3, 803: 1},
    (False, False, True, True): {2668: 3, 2669: 2, 1861: 2},
    (False, True, False, False): {3028: 1, 2136: 1},
    (False, True, False, True): {1852: 3, 1853: 2, 1851: 1},
    (False, True, True, True): {1844: 1},
    (True, False, False, False): {1850: 1, 1849: 1},
    (True, False, True, False): {1713: 3, 1714: 2, 1854: 2},
    (True, False, True, True): {1702: 1},
    (True, True, False, False): {3045: 1, 3046: 1, 1848: 1},
    (True, True, False, True): {1410: 1},
    (True, True, True, False): {1411: 1},
}
"""Which corners are ice (north-west, north-east, south-west, south-east) -> coast. Two
opposite corners alone never happen: water is at least three chunks wide."""

ROCKY_COAST: dict[tuple[bool, bool, bool, bool], dict[int, int]] = {
    (False, False, True, True): {1861: 1, 2668: 1},
    (False, True, False, True): {1853: 2, 1851: 1},
    (False, False, True, False): {803: 1},
    (False, True, False, False): {2136: 1},
    (True, False, False, False): {1850: 1},
    (True, False, True, False): {1714: 2, 1854: 1},
    (True, True, False, False): {1848: 2, 3046: 1},
}
"""The same where mountains stand at the water: only coasts with enough ice for their foot.
Corners that aren't here have no choice."""

CLOSED: dict[int, tuple[str, str, str, str]] = {
    1411: ("####", "####", "##..", "##.."),
    1702: ("##..", "###.", "####", "####"),
    1844: ("..##", "..##", "####", "####"),
    1854: ("....", "##..", "##..", "...."),
    2136: ("..##", "..##", "....", "...."),
}
"""Coasts with an inlet that the foot of a mountain would cut off: which of their squares of
four tiles become plain snow (``#``) there."""

_ICE_EDGE = 234
_CLOSED_EDGES: dict[int, dict[tuple[int, int], int]] = {
    1411: {(11, 11): 21, (15, 11): 10},
    1844: {(7, 3): 15, (7, 7): 17},
}
"""Frames of the ice's edge where a closed inlet needs another corner, by tile."""

FOOT: dict[str, tuple[int, int]] = {
    "N": (845, 2721),
    "E": (2742, 2370),
    "S": (846, 2903),
    "W": (2743, 2371),
    "NE": (2957, 1436),
    "NW": (2940, 2960),
    "ES": (866, 2959),
    "SW": (2958, 865),
    "ne": (2740, 2368),
    "nw": (2741, 2369),
    "se": (1698, 2738),
    "sw": (2367, 2739),
}
"""Snow with the foot of the mountains, by the sides they are on; in small letters where
only a corner touches them. The first of each is the narrower one."""

_SHORE_ROCK = ((3, 3, 168, 10), (7, 3, 168, 11), (11, 3, 168, 10), (15, 3, 168, 11))
"""The foot south of mountains where it stands at the water: one row of rock. Both of the
"N" feet have more rock before it, which would have to stand in the water."""

_UNDER_MOUNTAINS = 1855
_LIFT = 5
_Pieces = tuple[Piece, Piece, Piece, Piece]


def _pieces(shape: int, *frames: int) -> _Pieces:
    a, b, c, d = frames
    return ((shape, a), (shape, b), (shape, c), (shape, d))


# North-west, north-east, south-west and south-east piece of each set.
_RIDGE_ACROSS = (_pieces(448, 0, 1, 2, 3), _pieces(448, 4, 5, 6, 7))
_RIDGE_DOWN = (_pieces(444, 8, 9, 10, 11), _pieces(444, 4, 6, 5, 7))
_RIDGE_BENDS = {
    "ES": _pieces(448, 8, 9, 10, 11),
    "SW": _pieces(444, 0, 2, 1, 3),
    "NE": _pieces(437, 8, 10, 9, 11),
    "NW": _pieces(466, 0, 1, 2, 3),
}
"""A bend by the two sides the ridge goes on to."""
_PIECE_SQUARES = ((0, 0), (1, 0), (0, 1), (1, 1))

_ICE_GROUND = frozenset({9, 11, 12, 16, 25, 31, 32, 33})
"""The flat shapes of ice and snow, with no water in them."""

_FIRS = ((238, 0), (238, 11))
_FIR_LAYOUTS = 12
_FIRS_A_CHUNK = 7
_FIR_SPACING = 4

_SIDES = {"N": (0, -1), "E": (1, 0), "S": (0, 1), "W": (-1, 0)}
_CORNERS = {"ne": (1, -1), "nw": (-1, -1), "se": (1, 1), "sw": (-1, 1)}

_Mask = list[list[bool]]


def _near(mask: _Mask, x: int, y: int, step: tuple[int, int]) -> bool:
    return mask[(y + step[1]) % C_NUM_CHUNKS][(x + step[0]) % C_NUM_CHUNKS]


def _sides(mask: _Mask, x: int, y: int) -> str:
    """The sides of a chunk where *mask* is, in the order of the compass, or else the one
    corner."""
    sides = "".join(name for name, step in _SIDES.items() if _near(mask, x, y, step))
    if sides:
        return sides
    return next(
        (name for name, step in _CORNERS.items() if _near(mask, x, y, step)), ""
    )


def _fir_layouts() -> list[list[tuple[int, int, int, int]]]:
    """Where the firs of a forest chunk stand: always the same few layouts, so that maps of
    any seed share their definitions. They keep their distance across the chunk's edges
    too, wherever the same layout goes on there."""
    layouts = []
    side = C_TILES_PER_CHUNK
    for number in range(_FIR_LAYOUTS):
        rng = random.Random(f"ambrosia-firs:{number}")  # nosec B311
        tiles = [(x, y) for y in range(side) for x in range(side)]
        rng.shuffle(tiles)
        firs: list[tuple[int, int, int, int]] = []
        for x, y in tiles:
            if len(firs) == _FIRS_A_CHUNK:
                break
            gaps = (
                max(
                    min(abs(x - a), side - abs(x - a)),
                    min(abs(y - b), side - abs(y - b)),
                )
                for a, b, _, _ in firs
            )
            if all(gap >= _FIR_SPACING for gap in gaps):
                firs.append((x, y, *rng.choice(_FIRS)))
        layouts.append(sorted(firs, key=lambda fir: (fir[1], fir[0])))
    return layouts


class _Ground:
    """Definitions made of others, each only once."""

    def __init__(self, definitions: list[dict[str, Any]]) -> None:
        self.definitions = definitions
        self.made: dict[tuple[Any, ...], int] = {}
        self.firs = _fir_layouts()

    def objects(self, definition_id: int) -> list[tuple[int, int, int, int]]:
        return [
            (
                index % C_TILES_PER_CHUNK,
                index // C_TILES_PER_CHUNK,
                cell["shape"],
                cell["frame"],
            )
            for index, cell in enumerate(self.definitions[definition_id]["cells"])
            if cell["shape"] >= FIRST_OBJ_SHAPE
        ]

    def with_objects(self, base: int, objects: list[tuple[int, int, int, int]]) -> int:
        key = (base, *objects)
        if key not in self.made:
            self.made[key] = derived_terrain_definition(
                self.definitions, base, tuple(objects)
            )
        return self.made[key]

    def forest(self, base: int, layout: int) -> int:
        """*base* with firs, but none on the foot of a mountain."""
        rock = {
            (x - dx, y - dy)
            for x, y, _, _ in self.objects(base)
            for dx in range(4)
            for dy in range(4)
        }
        firs = [fir for fir in self.firs[layout] if fir[:2] not in rock]
        return self.with_objects(base, firs)

    def coast_under_rock(self, coast: int, sides: str) -> int:
        """*coast* with the foot of the mountains on *sides* of it. The rock that leans on
        them is always there, on its own snow; none farther out stands in the water."""
        snow = self.definitions[next(iter(SNOW))]["cells"]
        cells = [
            (cell["shape"], cell["frame"]) for cell in self.definitions[coast]["cells"]
        ]

        def square(x: int, y: int) -> list[int]:
            """The cells of the 4x4 tiles that a piece at a tile stands on."""
            return [
                (y - dy) * C_TILES_PER_CHUNK + x - dx
                for dy in range(4)
                for dx in range(4)
            ]

        def lay(ground: list[dict[str, Any]], x: int, y: int) -> None:
            for index in square(x, y):
                cells[index] = (ground[index]["shape"], ground[index]["frame"])

        for row, squares in enumerate(CLOSED.get(coast, ())):
            for column, what in enumerate(squares):
                if what == "#":
                    lay(snow, column * 4 + 3, row * 4 + 3)
        for (x, y), frame in _CLOSED_EDGES.get(coast, {}).items():
            cells[y * C_TILES_PER_CHUNK + x] = (_ICE_EDGE, frame)

        foot = FOOT[sides][0]
        rock, ground = self.objects(foot), self.definitions[foot]["cells"]
        if sides == "N":
            rock, ground = list(_SHORE_ROCK), snow
        first = (3, C_TILES_PER_CHUNK - 1)
        rows = Counter(y for _, y, _, _ in rock)
        columns = Counter(x for x, _, _, _ in rock)
        for x, y, shape, frame in rock:
            on_ice = all(cells[index][0] in _ICE_GROUND for index in square(x, y))
            leans = (
                len(rock) == 1
                or (y in first and rows[y] == 4)
                or (x in first and columns[x] == 4)
            )
            if not (on_ice or leans):
                continue
            lay(ground, x, y)
            cells[y * C_TILES_PER_CHUNK + x] = (shape, frame)
        own = self.definitions[coast]["cells"]
        return self.with_objects(
            coast,
            [
                (index % C_TILES_PER_CHUNK, index // C_TILES_PER_CHUNK, *cell)
                for index, cell in enumerate(cells)
                if cell != (own[index]["shape"], own[index]["frame"])
            ],
        )


def _ridge(mountains: _Mask, x: int, y: int) -> tuple[str, _Pieces | None]:
    """The set of pieces for a chunk of the mountains, and what to call it. Inside the ridge
    there is none."""
    open_land = [
        name for name, step in _SIDES.items() if not _near(mountains, x, y, step)
    ]
    if len(open_land) == 1:
        if open_land[0] in "NS":
            return "ridge-across", _RIDGE_ACROSS[x % 2]
        return "ridge-down", _RIDGE_DOWN[y % 2]
    if len(open_land) == 2:  # an outer corner: the ridge goes on to the other two
        onward = "".join(name for name in _SIDES if name not in open_land)
        return f"bend-{onward.lower()}", _RIDGE_BENDS[onward]
    for name, step in _CORNERS.items():
        if not _near(mountains, x, y, step):  # an inner corner: around the open land
            onward = "".join(side for side in _SIDES if side in name.upper())
            return f"bend-{onward.lower()}", _RIDGE_BENDS[onward]
    return "tops", None


def build_ice_land(
    blocks: list[list[int]], definitions: list[dict[str, Any]], *, seed: int
) -> tuple[list[list[int]], list[dict[str, Any]], dict[str, Any]]:
    """The ground, the fixed objects and the report of a land of snow. *blocks* are grass,
    brush, forest, water and mountains alone. New ground is added to *definitions*."""
    rng = random.Random(seed)  # nosec B311
    chunks = [
        [
            blocks[y // U3_TO_U7_CHUNK_SCALE][x // U3_TO_U7_CHUNK_SCALE]
            for x in range(U3_SOURCE_SIZE * U3_TO_U7_CHUNK_SCALE)
        ]
        for y in range(U3_SOURCE_SIZE * U3_TO_U7_CHUNK_SCALE)
    ]
    mountains = [[block == _MOUNTAIN for block in row] for row in chunks]
    land = [[block != _WATER for block in row] for row in chunks]
    ground = _Ground(definitions)
    native = len(definitions)
    ridges: Counter[str] = Counter()
    kinds: Counter[str] = Counter()
    ridge: dict[Square, Piece] = {}
    tops: list[Square] = []

    def corner(x: int, y: int) -> bool:
        """Whether the corner north-west of a chunk is ice: any chunk at it is land."""
        steps = ((0, 0), (-1, 0), (0, -1), (-1, -1))
        return any(_near(land, x, y, step) for step in steps)

    def chunk(x: int, y: int, block: int) -> int:
        if block == _MOUNTAIN:
            name, pieces = _ridge(mountains, x, y)
            ridges[name] += 1
            squares = [(x * 2 + east, y * 2 + south) for east, south in _PIECE_SQUARES]
            if pieces is None:
                tops.extend(squares)
            else:
                ridge.update(zip(squares, pieces))
            return _UNDER_MOUNTAINS
        sides = _sides(mountains, x, y)
        feet = FOOT.get(sides)
        foot = rng.choice(feet) if feet else None
        if block == _WATER:
            ice = (
                corner(x, y),
                corner(x + 1, y),
                corner(x, y + 1),
                corner(x + 1, y + 1),
            )
            if not any(ice):
                kinds["sea"] += 1
                return weighted_choice(rng, SEA)
            kinds["coast"] += 1
            if feet is None:
                return weighted_choice(rng, COAST[ice])
            coast = weighted_choice(rng, ROCKY_COAST.get(ice, COAST[ice]))
            return ground.coast_under_rock(coast, sides)
        if block == _FOREST:
            kinds["forest"] += 1
            base = foot if foot is not None else weighted_choice(rng, SNOW)
            return ground.forest(base, rng.randrange(_FIR_LAYOUTS))
        if block not in (_GRASS, _BRUSH):
            raise ValueError(f"Snow has no ground for block ${block:X}")
        kinds["plain" if block == _GRASS else "brush"] += 1
        if foot is not None:
            return foot
        return weighted_choice(rng, PLAIN if block == _GRASS else BRUSH)

    rows = [
        [chunk(x, y, block) for x, block in enumerate(row)]
        for y, row in enumerate(chunks)
    ]
    rock = {**ridge, **dict(zip(tops, lay_tops(ridge, tops, seed)))}
    fixed_objects = [
        {
            "tx": x * 8 + 7,
            "ty": y * 8 + 7,
            "tz": _LIFT,
            "shape": shape,
            "frame": frame,
            "quality": 0,
        }
        for (x, y), (shape, frame) in rock.items()
    ]
    return (
        rows,
        fixed_objects,
        {
            "terrain": "serpent-isle-ice",
            "ground_chunks": dict(sorted(kinds.items())),
            "mountain_chunks": dict(sorted(ridges.items())),
            "derived_definitions": len(definitions) - native,
        },
    )
