"""What is in the dungeon of Akalabeth (``titan._meta.list_placed`` provider): doors, chests,
ladders, traps and holes, as the lucky number has them (:mod:`titan.akalabeth.land`).

The game makes a level anew whenever somebody comes to it, so chests fill up again.
"""

from __future__ import annotations

__all__ = ["list_placed"]

from pathlib import Path
from typing import Iterator, Optional

import numpy as np

from titan._archive_list import install_of
from titan._early_install import file_in
from titan._meta import Flavor, PlacedSetInfo
from titan._placed_list import map_sets, words
from titan.akalabeth.land import LAST_LEVEL, SQUARES, Square, make_level
from titan.akalabeth.maps import DUNGEON, where_from
from titan.akalabeth.picture_list import THINGS
from titan.akalabeth.type_list import GOODS
from titan.placed import Thing

_UNSEEN = (Square.TRAP, Square.HIDDEN_DOOR)


def _said(square: Square, level: int) -> tuple[str, dict[str, object]]:
    """What is worth knowing of a square on *level*: in a few words, and in full."""
    if square is Square.CHEST:
        gold = f"{level} to {6 * level - 1}"
        return f"{gold} gold and one thing", {"gold": gold, "and_one_of": GOODS}
    if square is Square.TRAP:
        damage = f"3 to {level + 2}" if level > 1 else "3"
        return f"{damage} damage, and down to level {level + 1}", {"damage": damage}
    if square is Square.LADDER_UP and level == 1:
        return "the way out", {}
    if square is Square.HIDDEN_DOOR:
        return "looks like a wall", {}
    return "", {}


def _things(lucky: int) -> Iterator[Thing]:
    for number in range(1, LAST_LEVEL + 1):
        for (y, x), value in np.ndenumerate(make_level(lucky, number).squares):
            square = Square(value)
            if square not in SQUARES:
                continue
            note, details = _said(square, number)
            yield Thing(
                int(square),
                SQUARES[square],
                (x, y, number),
                note=note,
                details=words(level=number, **details),
                picture=None if square in _UNSEEN else (int(square), 0),
            )


def list_placed(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    install = install_of(flavor, config)
    program = file_in(install.root, "AK.EXE") if install else None
    if install is None or program is None:
        return []
    lucky, note = where_from(install.root, save)
    return map_sets(
        DUNGEON,
        "The dungeon",
        program,
        lambda: _things(lucky),
        note,
        f"The first {LAST_LEVEL} levels",
        units="squares, with the level last",
        pictures=THINGS,
        saves=True,
        subjects=("objects",),
    )
