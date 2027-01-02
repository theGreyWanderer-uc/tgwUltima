"""Plans of the dungeons of Akalabeth and Ultima II to V, as they would look from above.

These games show their dungeons from inside, so they have no tiles for them. Here each kind of
cell gets a sign of titan's own, and the map that :mod:`titan._tile_maps` draws has a legend.
"""

from __future__ import annotations

__all__ = ["CELL", "Cell", "plan"]

from dataclasses import dataclass
from functools import lru_cache
from typing import Sequence

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from titan._tile_maps import Area

CELL = 32
"""Pixels on each side of a cell."""

RGB = tuple[int, int, int]
_FLOOR, _EDGE = (58, 54, 50), (72, 68, 62)
_WALL, _MORTAR = (128, 122, 116), (92, 86, 82)
_WOOD, _METAL = (150, 92, 40), (235, 200, 90)
_LIGHT, _DARK = (235, 235, 235), (0, 0, 0)


@dataclass(frozen=True)
class Cell:
    """What a cell is: how it's drawn, and what the legend calls it."""

    sign: str = "floor"
    """``floor``, ``wall``, ``door``, ``secret``, ``up``, ``down``, ``both``, ``chest``,
    ``field``, ``fountain``, ``trap``, ``room``, ``altar`` or ``mark``."""
    words: str = ""
    """For the legend; ``""`` for what needs none."""
    text: str = ""
    """Letters or a number on it."""
    color: RGB = _LIGHT


def _wall(draw: ImageDraw.ImageDraw) -> None:
    draw.rectangle((0, 0, CELL, CELL), fill=_WALL)
    for number, y in enumerate(range(0, CELL, 8)):
        draw.line((0, y, CELL, y), fill=_MORTAR)
        for x in range(8 * (number % 2), CELL, 16):
            draw.line((x, y, x, y + 8), fill=_MORTAR)


def _arrow(draw: ImageDraw.ImageDraw, up: bool, x: int) -> None:
    rows = (6, 26) if up else (26, 6)
    draw.polygon([(x - 7, rows[1] - (10 if up else -10)),
                  (x + 7, rows[1] - (10 if up else -10)), (x, rows[0])],
                 fill=(120, 220, 120) if up else (240, 150, 70))  # fmt: skip
    draw.rectangle((x - 2, min(16, rows[1]), x + 2, max(16, rows[1])),
                   fill=(120, 220, 120) if up else (240, 150, 70))  # fmt: skip


def _centered(draw: ImageDraw.ImageDraw, text: str, color: RGB) -> None:
    font = ImageFont.load_default()
    left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
    at = ((CELL - right - left) // 2, (CELL - bottom - top) // 2)
    draw.text(at, text, font=font, fill=color)


@lru_cache(maxsize=512)
def _picture(cell: Cell) -> Image.Image:
    image = Image.new("RGB", (CELL, CELL), _FLOOR)
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, CELL - 1, CELL - 1), outline=_EDGE)
    sign = cell.sign
    if sign in ("wall", "door", "secret"):
        _wall(draw)
    if sign == "door":
        draw.rectangle((8, 6, 23, 31), fill=_WOOD, outline=_DARK)
        draw.rectangle((19, 18, 20, 19), fill=_METAL)
    elif sign == "secret":
        draw.rectangle((8, 6, 23, 31), outline=_METAL)
    elif sign in ("up", "down"):
        _arrow(draw, sign == "up", CELL // 2)
    elif sign == "both":
        _arrow(draw, True, 9)
        _arrow(draw, False, 22)
    elif sign == "chest":
        draw.rectangle((6, 12, 25, 25), fill=_WOOD, outline=_DARK)
        draw.line((6, 17, 25, 17), fill=_DARK)
        draw.rectangle((14, 15, 17, 19), fill=_METAL)
    elif sign == "field":
        for y in range(3, CELL, 6):
            for x in range(3 + y % 4, CELL, 6):
                draw.rectangle((x, y, x + 2, y + 2), fill=cell.color)
    elif sign == "fountain":
        draw.ellipse((5, 5, 26, 26), fill=_WALL, outline=_DARK)
        draw.ellipse((9, 9, 22, 22), fill=cell.color)
    elif sign == "trap":
        draw.polygon([(16, 5), (28, 27), (4, 27)], outline=cell.color)
    elif sign == "altar":
        draw.rectangle((6, 14, 25, 25), fill=_WALL, outline=_DARK)
        draw.ellipse((11, 5, 20, 14), fill=cell.color)
    elif sign == "room":
        draw.rectangle((3, 3, 28, 28), fill=(70, 84, 130), outline=_LIGHT)
    elif sign == "mark":
        draw.ellipse((5, 5, 26, 26), outline=cell.color)
    if cell.text:
        color = _LIGHT if sign in ("room", "wall") else cell.color
        _centered(draw, cell.text, color)
    return image


def plan(rows: Sequence[Sequence[Cell]], title: str) -> Area:
    """One level of a dungeon, from its cells."""
    kinds = list(dict.fromkeys(cell for row in rows for cell in row))
    number = {cell: index for index, cell in enumerate(kinds)}
    pictures = [_picture(cell) for cell in kinds]
    return Area(
        np.array([[number[cell] for cell in row] for row in rows]),
        pictures,
        title,
        legend=tuple(
            (picture, cell.words)
            for cell, picture in zip(kinds, pictures)
            if cell.words
        ),
    )
