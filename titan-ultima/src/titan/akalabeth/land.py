"""The world and the dungeons of Akalabeth, which the game makes of a lucky number.

There is no map in its files. Whoever makes a character types a number, and it starts the
program's random numbers: the same number always gives the same world and the same dungeons, so
a saved game only keeps the number. All dungeon entrances of a world lead into the same
dungeon. It has no bottom; its last new monster is on level 9.
"""

from __future__ import annotations

__all__ = [
    "DUNGEON_SIDE",
    "LANDS",
    "LAST_LEVEL",
    "LUCKY_NUMBER",
    "MONSTERS",
    "SQUARES",
    "WORLD_SIDE",
    "Land",
    "Level",
    "Square",
    "World",
    "first_level",
    "make_level",
    "make_world",
]

import math
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Mapping, Optional

import numpy as np

WORLD_SIDE, DUNGEON_SIDE = 21, 11
LUCKY_NUMBER = 7
"""The world titan shows while there is no saved game to take a number from."""
LAST_LEVEL = 10
"""How deep titan shows the dungeon: one level below where the last monster first lives."""


class Land(IntEnum):
    """What a square of the world is."""

    PLAINS = 0
    MOUNTAINS = 1
    TREES = 2
    TOWN = 3
    DUNGEON = 4
    CASTLE = 5


class Square(IntEnum):
    """What a square of a dungeon is."""

    FLOOR = 0
    WALL = 1
    TRAP = 2
    HIDDEN_DOOR = 3
    DOOR = 4
    CHEST = 5
    LADDER_DOWN = 7
    LADDER_UP = 8
    HOLE = 9


LANDS = {
    Land.PLAINS: "Plains",
    Land.MOUNTAINS: "Mountains",
    Land.TREES: "Trees",
    Land.TOWN: "Town",
    Land.DUNGEON: "Dungeon",
    Land.CASTLE: "Castle of Lord British",
}
SQUARES = {
    Square.TRAP: "Trap",
    Square.HIDDEN_DOOR: "Hidden door",
    Square.DOOR: "Door",
    Square.CHEST: "Chest",
    Square.LADDER_DOWN: "Ladder down",
    Square.LADDER_UP: "Ladder up",
    Square.HOLE: "Hole in the floor",
}
MONSTERS = (
    "Skeleton", "Thief", "Giant Rat", "Orc", "Viper", "Carrion Crawler", "Gremlin", "Mimic",
    "Daemon", "Balrog",
)  # fmt: skip
"""The ten monsters, which the game numbers from 1."""


def first_level(monster: int) -> int:
    """The level from which on *monster* lives in the dungeon."""
    return max(1, monster - 1)


class _Random:
    """The random numbers of the library the game was made with (``random``, as in BSD): each
    is the sum of two that came before."""

    _KEPT, _APART = 31, 3

    def __init__(self, seed: int) -> None:
        values = [_signed(seed)]
        while len(values) < self._KEPT:
            values.append(_signed(1103515245 * values[-1] + 12345))
        self._values = values
        self._front, self._back = self._APART, 0
        for _ in range(10 * self._KEPT):
            self.next()

    def next(self) -> int:
        total = _signed(self._values[self._front] + self._values[self._back])
        self._values[self._front] = total
        self._front = (self._front + 1) % self._KEPT
        self._back = (self._back + 1) % self._KEPT
        return total >> 1 & 0x7FFFFFFF

    def below(self, limit: int) -> int:
        return self.next() % limit

    def share(self) -> float:
        """From 0 up to 0.99, in hundredths."""
        return self.below(100) * 0.01


def _signed(value: int) -> int:
    value &= 0xFFFFFFFF
    return value - (1 << 32) if value >> 31 else value


@dataclass(frozen=True)
class World:
    """The world of a lucky number."""

    lucky: int
    squares: np.ndarray = field(repr=False)
    """A :class:`Land` at ``[y, x]``; north is up."""
    start: tuple[int, int]
    """The town where a new character begins: x and y."""
    castle: Optional[tuple[int, int]]
    """Where Lord British is; ``None`` when the first town took his place."""


@dataclass(frozen=True)
class Level:
    """One level of the dungeon of a lucky number."""

    number: int
    squares: np.ndarray = field(repr=False)
    """A :class:`Square` at ``[y, x]``."""
    monsters: Mapping[int, tuple[int, int]]
    """The number of each monster that lives here, and where it is when somebody comes by a
    ladder."""


def make_world(lucky: int) -> World:
    """The world that the number *lucky* gives: mountains all round, and then each square by
    chance. Three in four are plains."""
    roll = _Random(lucky)
    squares = np.full((WORLD_SIDE, WORLD_SIDE), int(Land.MOUNTAINS))
    inner = range(1, WORLD_SIDE - 1)
    for x in inner:
        for y in inner:
            squares[y, x] = math.floor(roll.share() ** 5 * 4.5)

    def anywhere() -> tuple[int, int]:
        x, y = (math.floor(roll.share() * len(inner) + 1) for _ in range(2))
        return x, y

    castle, start = anywhere(), anywhere()
    squares[castle[1], castle[0]] = Land.CASTLE
    squares[start[1], start[0]] = Land.TOWN
    return World(lucky, squares, start, None if castle == start else castle)


_GAPS = (
    (95, Square.TRAP, False),
    (70, Square.HIDDEN_DOOR, False),
    (40, Square.DOOR, False),
    (97, Square.HOLE, True),
    (94, Square.CHEST, False),
)
"""What the wall between two rooms can become instead, in the order the game tries it: when it
rolls more than the number. A hole is tried for the wall across first."""


def make_level(lucky: int, number: int) -> Level:
    """Level *number* of the dungeon that the number *lucky* gives: 25 rooms of one square, with
    something in most of the walls between them, and at most one monster of each kind."""
    if number < 1:
        raise ValueError("the first level of a dungeon is 1")
    roll = _Random(3 * lucky + number)
    squares = np.zeros((DUNGEON_SIDE, DUNGEON_SIDE), int)
    squares[::2, :] = squares[:, ::2] = Square.WALL
    for even in range(2, DUNGEON_SIDE - 1, 2):
        for odd in range(1, DUNGEON_SIDE - 1, 2):
            for more_than, becomes, other_first in _GAPS:
                walls = [(odd, even), (even, odd)]
                for wall in reversed(walls) if other_first else walls:
                    if roll.below(100) > more_than:
                        squares[wall] = becomes
    squares[1, 2] = Square.FLOOR
    ladders = [Square.LADDER_DOWN, Square.LADDER_UP]
    squares[3, 7], squares[7, 3] = reversed(ladders) if number % 2 else ladders
    if number == 1:  # the way out is where one comes in
        squares[1, 1], squares[3, 7] = Square.LADDER_UP, Square.FLOOR
    monsters: dict[int, tuple[int, int]] = {}
    for monster in range(1, len(MONSTERS) + 1):
        if first_level(monster) <= number:
            while True:
                x, y = roll.below(9) + 1, roll.below(9) + 1
                if not squares[y, x] and (x, y) not in monsters.values():
                    break
            monsters[monster] = (x, y)
    return Level(number, squares, monsters)
