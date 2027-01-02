"""The maps of Akalabeth: the world and the dungeon of a lucky number
(:mod:`titan.akalabeth.land`).

The game shows the world three squares at a time and the dungeons from inside. Here the world is
whole, in the program's own drawings, and the dungeons are plans with a legend.
"""

from __future__ import annotations

__all__ = ["DUNGEON", "WORLD", "game_maps", "where_from"]

from dataclasses import replace
from pathlib import Path
from typing import Optional

import numpy as np
from PIL import Image

from titan._dos_pixels import VGA
from titan._dungeon_plan import CELL, Cell, plan
from titan._early_install import file_in
from titan._tile_maps import Area, Standing, TileMap
from titan.akalabeth.drawings import (
    SQUARE,
    Drawings,
    Line,
    Lines,
    canvas,
    fitted,
    read_drawings,
)
from titan.akalabeth.land import (
    LANDS,
    LAST_LEVEL,
    MONSTERS,
    SQUARES,
    WORLD_SIDE,
    Land,
    Square,
    make_level,
    make_world,
)
from titan.akalabeth.saves import lucky_number, read_player, saved_game
from titan.errors import InvalidDataError

WORLD, DUNGEON = "world", "dungeon"
_SIGN = 16
"""Pixels on each side of a picture in a legend."""
_YELLOW, _WHITE = 14, 15
_RED, _GOLD = (255, 140, 120), (230, 190, 90)
_CELLS = {
    Square.FLOOR: Cell(),
    Square.WALL: Cell("wall"),
    Square.TRAP: Cell("trap", SQUARES[Square.TRAP], "!", _RED),
    Square.HIDDEN_DOOR: Cell("secret", SQUARES[Square.HIDDEN_DOOR]),
    Square.DOOR: Cell("door", SQUARES[Square.DOOR]),
    Square.CHEST: Cell("chest", SQUARES[Square.CHEST]),
    Square.LADDER_DOWN: Cell("down", SQUARES[Square.LADDER_DOWN]),
    Square.LADDER_UP: Cell("up", SQUARES[Square.LADDER_UP]),
    Square.HOLE: Cell("mark", SQUARES[Square.HOLE], "o", _GOLD),
}


def where_from(
    root: Path, save: Optional[Path] = None, lucky: Optional[int] = None
) -> tuple[int, str]:
    """The lucky number whose world is to be shown, and a note that says so."""
    if lucky is not None:
        return lucky, f"Lucky number {lucky}"
    found, origin = lucky_number(root, save)
    return found, f"Lucky number {found}, {origin}"


def _colored(pixels: np.ndarray) -> Image.Image:
    return Image.fromarray(np.array(VGA, np.uint8)[pixels], "RGB")


def _moved(lines: Lines, x: int, y: int) -> Lines:
    left, top = x * SQUARE[0], y * SQUARE[1]
    return tuple(
        Line(x0 + left, y0 + top, x1 + left, y1 + top, color)
        for x0, y0, x1, y1, color in lines
    )


def _world(
    drawings: Drawings, lucky: int, player: Optional[tuple[int, int]]
) -> list[Area]:
    world = make_world(lucky)
    lands = {land: drawings.square(land) for land in LANDS}
    wide, high = SQUARE
    size = (WORLD_SIDE * wide, WORLD_SIDE * high)
    drawn = np.zeros(size[::-1], np.uint8)
    for (y, x), land in np.ndenumerate(world.squares):
        # Some squares are a pixel or two larger than their place.
        canvas(_moved(lands[Land(land)], x, y), size, pixels=drawn)
    here, name = player or world.start, "The player" if player else "The start"
    x, y = here
    at = (x * wide, y * high)
    with_player = drawn[at[1] : at[1] + high, at[0] : at[0] + wide].copy()
    # In yellow, unlike in the game, where nobody has to find it among 441 squares.
    cross = tuple(line._replace(color=_YELLOW) for line in drawings.here())
    canvas(cross, SQUARE, pixels=with_player)
    pieces = drawn.reshape(WORLD_SIDE, high, WORLD_SIDE, wide).swapaxes(1, 2)
    tiles = [_colored(piece) for piece in pieces.reshape(-1, high, wide)]
    signs = {
        LANDS[land]: _colored(fitted(lines, _SIGN))
        for land, lines in lands.items()
        if lines
    }
    return [
        Area(
            np.arange(WORLD_SIDE**2).reshape(WORLD_SIDE, WORLD_SIDE),
            [*tiles, _colored(with_player)],
            standing=(
                Standing(x, y, len(tiles), name, _colored(fitted(cross, _SIGN))),
            ),
            legend=tuple((picture, words) for words, picture in signs.items()),
        )
    ]


def _level(drawings: Drawings, lucky: int, number: int) -> Area:
    level = make_level(lucky, number)
    area = plan(
        [[_CELLS[Square(value)] for value in row] for row in level.squares],
        f"Level {number}",
    )
    floor = np.asarray(plan([[Cell()]], "").tiles[0])
    pictures, standing = list(area.tiles), []
    for monster, (x, y) in level.monsters.items():
        lines = drawings.monster(monster, 1, _WHITE)
        picture = floor.copy()
        picture[2:-2, 2:-2][fitted(lines, CELL - 4) > 0] = 255
        sign = _colored(fitted(lines, _SIGN))
        standing.append(Standing(x, y, len(pictures), MONSTERS[monster - 1], sign))
        pictures.append(Image.fromarray(picture, "RGB"))
    return replace(area, tiles=pictures, standing=tuple(standing))


def _on_map(place: tuple[int, int]) -> bool:
    return all(0 <= at < WORLD_SIDE for at in place)


def game_maps(
    root: Path,
    save: Optional[Path] = None,
    lucky: Optional[int] = None,
) -> list[TileMap]:
    """The two maps for the install at *root*: of the number *lucky*, else of the one in
    *save*, else as :func:`titan.akalabeth.saves.lucky_number` has it."""
    if not file_in(root, "AK.EXE"):
        return []
    number, note = where_from(root, save, lucky)
    player = None
    if lucky is None and (played := save or saved_game(root)):
        try:
            player = read_player(played).place
        except (OSError, InvalidDataError):
            if save is not None:
                raise
        if player and not _on_map(player):
            player = None

    def levels() -> list[Area]:
        drawings = read_drawings(root)
        return [_level(drawings, number, n) for n in range(1, LAST_LEVEL + 1)]

    return [
        TileMap(
            WORLD,
            "The world",
            lambda: _world(read_drawings(root), number, player),
            (note,),
        ),
        TileMap(
            DUNGEON,
            "The dungeon",
            levels,
            (note, f"The first {LAST_LEVEL} levels; it goes on below them"),
        ),
    ]
