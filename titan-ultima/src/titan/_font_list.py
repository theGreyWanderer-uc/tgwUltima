"""What the games' font lists share.

Each game's ``font_list`` module (a provider of :func:`titan._meta.list_pictures`) says which
fonts an install has and how to open them as :class:`titan.pictures.Font`; these helpers make
them.
"""

from __future__ import annotations

__all__ = ["character_name", "font_set", "line_height", "make_font", "stencil"]

from dataclasses import replace
from pathlib import Path
from typing import Callable, Iterable, Optional

import numpy as np
from PIL import Image

from titan._meta import PictureSetInfo
from titan._picture_list import picture_set
from titan.pictures import ColorTable, Font, Frame, Picture

Draw = Callable[[int, Optional[ColorTable]], Frame]


def font_set(
    key: str,
    title: str,
    path: Path,
    load: Callable[[], Font],
    *notes: str,
    palette: str = "",
) -> PictureSetInfo:
    """The font *key* found in *path*."""
    info = picture_set(key, title, path, load, *notes, palette=palette, subject="fonts")
    return replace(info, args={**info.args, "text": ""})


def character_name(code: int, encoding: str = "ascii") -> str:
    """The character *code* stands for: ``"A"``, ``"space"``; ``""`` for one that can't be
    shown. *encoding* says which the 256 of a small font are."""
    if code > 0xFF:
        character = chr(code)
    else:
        character = bytes([code]).decode(encoding, "replace")
    if character == " ":
        return "space"
    shown = character.isprintable() and character != "\N{REPLACEMENT CHARACTER}"
    return character if shown else ""


def make_font(
    codes: Iterable[int],
    draw: Draw,
    advance: Callable[[int], int],
    *,
    height: int,
    space: int,
    encoding: str = "ascii",
) -> Font:
    """A font with the characters *codes*, each of which *draw* gives."""
    return Font(
        (Picture(code, character_name(code, encoding)) for code in codes),
        lambda code, palette: [draw(code, palette)],
        height=height,
        advance=advance,
        space=space,
    )


def line_height(sizes: Iterable[tuple[int, int]]) -> int:
    """How high a line must be for characters of these heights, each with how far down in it
    the line is they stand on."""
    above = below = 0
    for height, line in sizes:
        above, below = max(above, line), max(below, height - line)
    return max(1, above + below)


def stencil(ink: np.ndarray) -> Image.Image:
    """A character stored without a colour, in white: *ink* is true where it is."""
    pixels = np.zeros((*ink.shape, 4), np.uint8)
    pixels[ink != 0] = 255
    return Image.fromarray(pixels, "RGBA")
