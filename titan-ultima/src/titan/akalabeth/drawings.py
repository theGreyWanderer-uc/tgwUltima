"""The pictures of Akalabeth, which its program draws line by line: the squares of the world,
what one sees in a dungeon, and its ten monsters.

titan runs the program's own drawing functions (:mod:`titan.akalabeth.machine`) and keeps the
lines they ask for. They go onto the view, the top 320x166 pixels of the screen.
"""

from __future__ import annotations

__all__ = [
    "CENTER",
    "FURTHEST",
    "SQUARE",
    "VIEW",
    "Drawings",
    "Line",
    "Lines",
    "box_of",
    "canvas",
    "fitted",
    "level_color",
    "read_drawings",
]

import math
import struct
from functools import lru_cache
from pathlib import Path
from typing import Iterable, NamedTuple, Optional, Sequence

import numpy as np

from titan._early_install import file_in
from titan.akalabeth.land import DUNGEON_SIDE, WORLD_SIDE, Square
from titan.akalabeth.machine import Hook, Machine
from titan.akalabeth.program import Program, read_program

VIEW = (320, 166)
CENTER = (159, 83)
"""The middle of the view, where a passage ends in the distance."""
SQUARE = (58, 52)
"""Pixels from one square of the world to the next. Some are drawn a pixel or two larger."""
_LEFT = 55
"""Where the first of the three squares beside each other starts."""
FURTHEST = 9
"""Steps to the end of the longest passage."""

_HOOKS_AT = 0xFFFF0000
_WORLD, _DUNGEON, _MONSTERS_TOO, _COLOR, _OBJECT = 0x80, 0x764, 0x948, 0x94C, 0xC00
"""Where the program's world has its map, its dungeon level, whether the monsters are drawn and
the colour of the level; and its size."""
_X, _Y, _DUNGEON_X, _DUNGEON_Y, _FACING_X, _FACING_Y, _LEVEL = range(84, 109, 4)
"""The same for the character: the place on the map, that in the dungeon, which way they look,
and the level they are on."""
_BITMAP_CALLS, _POINT, _LINE, _CALLS = 0x1C, 0x08, 0x14, 0x80
"""Where a bitmap says how to draw on it, and where that has the functions for a point and for a
line; and its size."""

_LEVEL_COLORS = 30
_ONE = 1 << 20
"""One pixel, in the fractions that lines are drawn with."""


class Line(NamedTuple):
    """A line from one pixel to another, both of them drawn."""

    x0: int
    y0: int
    x1: int
    y1: int
    color: int


Lines = tuple[Line, ...]


def canvas(
    lines: Iterable[Line],
    size: tuple[int, int],
    start: tuple[int, int] = (0, 0),
    pixels: Optional[np.ndarray] = None,
) -> np.ndarray:
    """The colour at each pixel of a picture of *size* with *lines* on it, 0 where there are
    none. *start* is which point of the lines is its top left corner; what is outside isn't
    drawn. With *pixels* they are drawn over those."""
    if pixels is None:
        pixels = np.zeros((size[1], size[0]), np.uint8)
    for line in lines:
        for x, y in _points(line):
            x, y = x - start[0], y - start[1]
            if 0 <= x < size[0] and 0 <= y < size[1]:
                pixels[y, x] = line.color
    return pixels


def _points(line: Line) -> Iterable[tuple[int, int]]:
    """The pixels of a line, as the game's library finds them: from left to right, or from the
    top down when it is steep, in fractions of a pixel that it cuts off."""
    x0, y0, x1, y1, _ = line
    if steep := abs(y1 - y0) > abs(x1 - x0):
        x0, y0, x1, y1 = y0, x0, y1, x1
    if x1 < x0:
        x0, y0, x1, y1 = x1, y1, x0, y0
    long, short = x1 - x0, (y1 - y0) * _ONE
    each = (abs(short) // long if long else 0) * (1 if short > 0 else -1)
    aside = y0 * _ONE + _ONE // 2 - 1
    for along in range(x0, x1 + 1):
        at = aside // _ONE
        yield (at, along) if steep else (along, at)
        aside += each


def level_color(level: int) -> int:
    """The colour that dungeon level *level* is drawn in."""
    return _LEVEL_COLORS + level


def box_of(lines: Sequence[Line]) -> tuple[int, int, int, int]:
    """The left, top, right and bottom of *lines*; the last two are just outside."""
    across = [x for line in lines for x in (line.x0, line.x1)]
    down = [y for line in lines for y in (line.y0, line.y1)]
    return min(across), min(down), max(across) + 1, max(down) + 1


def fitted(lines: Lines, side: int) -> np.ndarray:
    """*lines* as large as they can be in a square of *side* pixels, as :func:`canvas` gives
    it: drawn anew, so that they stay one pixel wide."""
    left, top, right, bottom = box_of(lines)
    wide, high = right - left - 1, bottom - top - 1
    share = (side - 1) / max(wide, high, 1)
    aside, down = ((side - 1 - size * share) / 2 for size in (wide, high))

    def moved(x: int, y: int) -> tuple[int, int]:
        return round((x - left) * share + aside), round((y - top) * share + down)

    return canvas(
        (
            Line(*moved(line.x0, line.y0), *moved(line.x1, line.y1), line.color)
            for line in lines
        ),
        (side, side),
    )


class Drawings:
    """What the program *program* draws."""

    def __init__(self, program: Program) -> None:
        self._lines: list[Line] = []
        hooks: dict[int, Hook] = {
            _HOOKS_AT: self._line,
            _HOOKS_AT + 16: self._point,
            program.find("rect"): self._rectangle,
            program.find("clear"): lambda _machine: self._lines.clear(),
            program.find("textout"): lambda _machine: None,
            program.find("create_sub_bitmap"): lambda _machine: self._bitmap,
            program.find("floor"): lambda machine: float(
                math.floor(machine.fraction(0))
            ),
            program.find("atan"): lambda machine: math.atan(machine.fraction(0)),
        }
        self._machine = Machine(program.memory, hooks)
        self._bitmap = self._machine.room(_BITMAP_CALLS + 4)
        calls = self._machine.room(_CALLS)
        self._machine.put(self._bitmap + _BITMAP_CALLS, calls)
        self._machine.put(calls + _LINE, _HOOKS_AT)
        self._machine.put(calls + _POINT, _HOOKS_AT + 16)
        self._world = self._machine.room(_OBJECT)
        self._land = program.find("drawworld__7akworld")
        self._passage = program.find("drawdungeon__7akworld")
        self._monster = program.find("drawmonsters__7akworld")
        self._machine.call(program.find("___7akworld"), self._world)

    def _line(self, machine: Machine) -> None:
        self._lines.append(Line(*(machine.argument(n) for n in range(1, 6))))

    def _point(self, machine: Machine) -> None:
        x, y, color = (machine.argument(n) for n in range(1, 4))
        self._lines.append(Line(x, y, x, y, color))

    def _rectangle(self, machine: Machine) -> None:
        x0, y0, x1, y1, color = (machine.argument(n) for n in range(1, 6))
        corners = ((x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0))
        for first, second in zip(corners, corners[1:]):
            self._lines.append(Line(*first, *second, color))

    def _drawn(self, function: int, *arguments: int) -> Lines:
        self._lines.clear()
        self._machine.call(function, self._world, *arguments)
        return tuple(self._lines)

    def _put(self, at: int, value: int) -> None:
        self._machine.put(self._world + at, value)

    def _squares(self, at: int, side: int, squares: np.ndarray) -> None:
        """Fill a map of the program's, which has column after column."""
        start = self._world + at
        struct.pack_into(
            f"<{side * side}i", self._machine.memory, start, *squares.T.ravel().tolist()
        )

    def square(self, land: int) -> Lines:
        """The square of the world numbered *land*, from its top left corner."""
        return self._in_the_middle(land, 1)

    def here(self) -> Lines:
        """What marks the player's square."""
        return tuple(dict.fromkeys(self._in_the_middle(0, 0)))

    def _in_the_middle(self, land: int, level: int) -> Lines:
        world = np.zeros((WORLD_SIDE, WORLD_SIDE), int)
        world[10, 10] = land
        self._squares(_WORLD, WORLD_SIDE, world)
        for at, value in ((_X, 10), (_Y, 10), (_LEVEL, level)):
            self._put(at, value)
        left, top = _LEFT + SQUARE[0], SQUARE[1]
        return tuple(
            Line(x0 - left, y0 - top, x1 - left, y1 - top, color)
            for x0, y0, x1, y1, color in self._drawn(self._land, self._world)
        )

    def monster(self, number: int, steps: int, color: int) -> Lines:
        """Monster *number* of the ten, *steps* away."""
        self._put(_COLOR, color)
        return self._drawn(self._monster, number, steps)

    def passage(
        self, squares: np.ndarray, x: int, y: int, facing: tuple[int, int], level: int
    ) -> Lines:
        """What one sees at *x*, *y* of the dungeon *squares* (``[y, x]``), without monsters."""
        self._squares(_DUNGEON, DUNGEON_SIDE, squares)
        for at, value in (
            (_DUNGEON_X, x),
            (_DUNGEON_Y, y),
            (_FACING_X, facing[0]),
            (_FACING_Y, facing[1]),
            (_LEVEL, level),
            (_MONSTERS_TOO, 0),
        ):
            self._put(at, value)
        return self._drawn(self._passage, self._world)

    def thing(self, square: Square, steps: int, level: int) -> Lines:
        """What the *square* of a dungeon adds to the view when it is *steps* ahead: a chest,
        a ladder, or a door in a wall. Nothing for what one can't see."""

        def ahead(there: Square) -> Lines:
            squares = np.full((DUNGEON_SIDE, DUNGEON_SIDE), int(Square.WALL))
            squares[1, 1:-1] = Square.FLOOR
            squares[1, 1 + steps] = there
            return self.passage(squares, 1, 1, (1, 0), level)

        without = ahead(Square.WALL if square is Square.DOOR else Square.FLOOR)
        return tuple(line for line in ahead(square) if line not in without)


@lru_cache(maxsize=2)
def _read(root: Path, _changed: float) -> Drawings:
    return Drawings(read_program(root))


def read_drawings(root: Path) -> Drawings:
    """The drawings of the game in the folder *root*."""
    path = file_in(root, "AK.EXE")
    if path is None:
        raise FileNotFoundError(f"File not found: {root / 'AK.EXE'}")
    return _read(root, path.stat().st_mtime)
