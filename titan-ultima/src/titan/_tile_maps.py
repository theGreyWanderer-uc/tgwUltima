"""Maps made of a grid of tiles, for Akalabeth and Ultima I to V.

A game's ``maps`` module gives a list of :class:`TileMap`: the world, a town with its floors, a
dungeon with its levels. Each is made of :class:`Area`\\ s, grids of tile numbers with the
pictures of the tiles, and with who and what stands on them. :func:`draw_map` draws them beside
each other in one image.

The dungeons of these games are seen from inside, and have no pictures of how they look from
above: :mod:`titan._dungeon_plan` makes some.
"""

from __future__ import annotations

__all__ = [
    "Area",
    "Standing",
    "TileMap",
    "draw_map",
    "find_map",
]

import math
from dataclasses import dataclass, field
from functools import cached_property
from typing import Callable, Iterable, Optional, Sequence

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from titan.errors import InvalidDataError

_GAP = 8
_CAPTION = 14
_INK, _GROUND, _LINE = (230, 230, 230), (24, 24, 28), (255, 255, 255, 90)


@dataclass(frozen=True)
class Standing:
    """Somebody or something on a map, drawn over the ground."""

    x: int
    y: int
    tile: int
    name: str = ""
    sign: Optional[Image.Image] = None
    """Its picture beside its name in the legend, if that is to have it."""


@dataclass(frozen=True)
class Area:
    """A grid of tiles: a world, one floor of a house, one level of a dungeon."""

    cells: np.ndarray
    """The number of the tile at ``[y, x]``."""
    tiles: Sequence[Image.Image]
    """What each number looks like, all of one size."""
    title: str = ""
    standing: tuple[Standing, ...] = ()
    legend: tuple[tuple[Image.Image, str], ...] = ()
    """What the pictures mean, where they are titan's and not the game's."""


@dataclass(frozen=True)
class TileMap:
    """One map of a game. Nothing is read before :attr:`areas` is asked for."""

    key: str
    """Stable: ``"world"``, ``"britain"``, ``"dungeon:3"``."""
    title: str
    read: Callable[[], Sequence[Area]] = field(repr=False)
    notes: tuple[str, ...] = ()
    columns: int = 0
    """How many areas go beside each other; ``0`` for about as many as below each other."""

    @cached_property
    def areas(self) -> tuple[Area, ...]:
        return tuple(self.read())


def find_map(maps: Iterable[TileMap], name: str) -> TileMap:
    """The map called *name*, by its key or title; ``ValueError`` names those there are."""
    found = list(maps)
    for info in found:
        if name.casefold() in (info.key.casefold(), info.title.casefold()):
            return info
    known = ", ".join(info.key for info in found)
    raise ValueError(f"no map called {name!r} (there is {known})")


def draw_area(area: Area, standing: bool = True, grid: int = 0) -> Image.Image:
    """One area alone. *grid* draws a line every so many tiles, with their coordinates."""
    size = area.tiles[0].size
    height, width = area.cells.shape
    if area.cells.size and int(area.cells.max()) >= len(area.tiles):
        raise InvalidDataError(
            f"{area.title or 'the map'} has tile {int(area.cells.max())}; "
            f"there are {len(area.tiles)} tiles"
        )
    sheet = np.stack([np.asarray(tile.convert("RGB")) for tile in area.tiles])
    pixels = sheet[area.cells]  # height, width, tile height, tile width, 3
    pixels = pixels.swapaxes(1, 2).reshape(height * size[1], width * size[0], 3)
    image = Image.fromarray(np.ascontiguousarray(pixels), "RGB")
    if standing:
        for one in area.standing:
            if 0 <= one.x < width and 0 <= one.y < height:
                if not 0 <= one.tile < len(area.tiles):
                    raise InvalidDataError(f"there is no tile {one.tile} to draw")
                tile = area.tiles[one.tile]
                image.paste(tile.convert("RGB"), (one.x * size[0], one.y * size[1]))
    if grid > 0:
        image = _with_grid(image, size, (width, height), grid)
    return image


def _with_grid(
    image: Image.Image, size: tuple[int, int], cells: tuple[int, int], step: int
) -> Image.Image:
    lines = Image.new("RGBA", image.size)
    draw = ImageDraw.Draw(lines)
    font = ImageFont.load_default()
    for x in range(0, cells[0], step):
        draw.line([(x * size[0], 0), (x * size[0], image.height)], fill=_LINE)
    for y in range(0, cells[1], step):
        draw.line([(0, y * size[1]), (image.width, y * size[1])], fill=_LINE)
    for y in range(0, cells[1], step):
        for x in range(0, cells[0], step):
            at = (x * size[0] + 2, y * size[1] + 1)
            draw.text(at, f"{x},{y}", font=font, fill=(255, 255, 255, 200),
                      stroke_width=1, stroke_fill=(0, 0, 0, 200))  # fmt: skip
    return Image.alpha_composite(image.convert("RGBA"), lines).convert("RGB")


def draw_map(
    info: TileMap,
    *,
    standing: bool = True,
    grid: int = 0,
    only: Optional[int] = None,
) -> Image.Image:
    """The areas of *info* in one image, or *only* one of them, counted from 1."""
    areas = list(info.areas)
    if only is not None:
        if not 1 <= only <= len(areas):
            count = f"{len(areas)} part" + "s" * (len(areas) != 1)
            raise ValueError(f"{info.title} has {count}, no part {only}")
        areas = [areas[only - 1]]
    drawn = [draw_area(area, standing, grid) for area in areas]
    legend = _legend(areas, standing)
    if len(drawn) == 1 and legend is None:
        return drawn[0]
    wide = max(image.width for image in drawn)
    high = max(image.height for image in drawn) + _CAPTION
    columns = info.columns or math.ceil(math.sqrt(len(drawn) * high / wide))
    columns = max(1, min(len(drawn), columns))
    rows = math.ceil(len(drawn) / columns)
    width = columns * (wide + _GAP) + _GAP
    below = 0
    if legend is not None:
        width = max(width, legend.width + 2 * _GAP)
        below = legend.height + _GAP
    sheet = Image.new("RGB", (width, rows * (high + _GAP) + _GAP + below), _GROUND)
    draw, font = ImageDraw.Draw(sheet), ImageFont.load_default()
    for number, (area, image) in enumerate(zip(areas, drawn)):
        row, column = divmod(number, columns)
        x, y = _GAP + column * (wide + _GAP), _GAP + row * (high + _GAP)
        draw.text((x, y), area.title, font=font, fill=_INK)
        sheet.paste(image, (x, y + _CAPTION))
    if legend is not None:
        sheet.paste(legend, (_GAP, sheet.height - below))
    return sheet


def _legend(areas: Iterable[Area], standing: bool) -> Optional[Image.Image]:
    """The pictures of all *areas* that need words, each once; those of what stands on them
    last."""
    entries: dict[str, Image.Image] = {}
    found = list(areas)
    for area in found:
        for picture, words in area.legend:
            entries.setdefault(words, picture)
    for one in (one for area in found if standing for one in area.standing):
        if one.sign is not None:
            entries.setdefault(one.name, one.sign)
    if not entries:
        return None
    font = ImageFont.load_default()
    measure = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    size = 16
    columns = 4 if len(entries) > 3 else len(entries)
    wide = max(int(measure.textlength(words, font=font)) for words in entries)
    wide += size + 14
    rows = math.ceil(len(entries) / columns)
    sheet = Image.new("RGB", (columns * wide, rows * (size + 4)), _GROUND)
    draw = ImageDraw.Draw(sheet)
    for number, (words, picture) in enumerate(entries.items()):
        column, row = divmod(number, rows)
        x, y = column * wide, row * (size + 4)
        small = picture.convert("RGB").resize((size, size), Image.Resampling.BOX)
        sheet.paste(small, (x, y))
        draw.text((x + size + 5, y + 2), words, font=font, fill=_INK)
    return sheet
