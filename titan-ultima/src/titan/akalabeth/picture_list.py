"""The pictures of Akalabeth (``titan._meta.list_pictures`` provider). None is in a file: its
program draws them line by line (:mod:`titan.akalabeth.drawings`).

In a dungeon everything gets smaller with each step it is away: those are the frames here. A
monster has the colour of the first level it lives on.
"""

from __future__ import annotations

__all__ = ["CREATURES", "LAND", "THINGS", "list_pictures"]

from functools import partial
from pathlib import Path
from typing import Callable, Mapping, Optional

from titan._archive_list import install_of
from titan._dos_pixels import VGA, painted
from titan._early_install import file_in
from titan._meta import Flavor, PictureSetInfo
from titan._picture_list import picture_set
from titan.akalabeth.drawings import (
    CENTER,
    SQUARE,
    Lines,
    box_of,
    canvas,
    level_color,
    read_drawings,
)
from titan.akalabeth.land import LANDS, MONSTERS, SQUARES, Square, first_level
from titan.pictures import ColorTable, Frame, Picture, PictureSet

CREATURES, THINGS, LAND = "creatures", "things", "all"
"""The keys of the sets."""
_STEPS = range(1, 6)
"""How far away a monster or a thing is shown: from there on they hardly change."""
_SEEN = (
    Square.DOOR,
    Square.CHEST,
    Square.LADDER_DOWN,
    Square.LADDER_UP,
    Square.HOLE,
)
"""The squares with something to see; a trap or a hidden door shows nothing."""
_COLORS = ColorTable(VGA)


def _frame(lines: Lines, given: Optional[ColorTable]) -> Frame:
    left, top, right, bottom = box_of(lines)
    pixels = canvas(lines, (right - left, bottom - top), (left, top))
    image = painted(pixels, given or _COLORS, pixels == 0)
    return Frame(image, (CENTER[0] - left, CENTER[1] - top))


def _nearer(names: Mapping[int, str], draw: Callable[[int, int], Lines]) -> PictureSet:
    """Pictures of what is *_STEPS* away, as *draw* gives them by number and steps."""
    return PictureSet(
        (Picture(number, name, len(_STEPS)) for number, name in names.items()),
        lambda number, given: [_frame(draw(number, steps), given) for steps in _STEPS],
    )


def _creatures(root: Path) -> PictureSet:
    drawings = read_drawings(root)
    return _nearer(
        dict(enumerate(MONSTERS, 1)),
        lambda number, steps: drawings.monster(
            number, steps, level_color(first_level(number))
        ),
    )


def _things(root: Path) -> PictureSet:
    drawings = read_drawings(root)
    return _nearer(
        {int(square): SQUARES[square] for square in _SEEN},
        lambda number, steps: drawings.thing(Square(number), steps, 1),
    )


def _land(root: Path) -> PictureSet:
    drawings = read_drawings(root)

    def draw(number: int, given: Optional[ColorTable]) -> list[Frame]:
        lines = drawings.square(number)
        # Two are larger than their place: their last lines are on the squares beside them.
        size = tuple(map(max, SQUARE, box_of(lines)[2:])) if lines else SQUARE
        return [Frame(painted(canvas(lines, size), given or _COLORS))]

    return PictureSet((Picture(int(land), name) for land, name in LANDS.items()), draw)


def list_pictures(flavor: Flavor, config: dict) -> list[PictureSetInfo]:
    install = install_of(flavor, config)
    program = file_in(install.root, "AK.EXE") if install else None
    if install is None or program is None:
        return []
    nearer = f"Each from 1 to {_STEPS[-1]} steps away"
    return [
        picture_set(
            CREATURES,
            "Monsters",
            program,
            partial(_creatures, install.root),
            nearer,
            palette="vga",
        ),
        picture_set(
            THINGS,
            "Things in dungeons",
            program,
            partial(_things, install.root),
            nearer,
            palette="vga",
        ),
        picture_set(
            LAND,
            "The land",
            program,
            partial(_land, install.root),
            palette="vga",
            subject="tiles",
            noun="tile",
        ),
    ]
