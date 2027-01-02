"""The fonts an Akalabeth install has (a ``titan._meta.list_pictures`` provider): the one of 8x8
pixels that everything in the game is written in, which is in its program, and two in ``AK.DAT``
that it never uses."""

from __future__ import annotations

__all__ = ["list_fonts"]

import struct
from functools import partial
from pathlib import Path
from typing import Optional

import numpy as np
from PIL import Image

from titan._archive_list import install_of
from titan._early_install import file_in
from titan._font_list import font_set, make_font, stencil
from titan._meta import Flavor, PictureSetInfo
from titan.akalabeth.datafile import Datafile
from titan.akalabeth.program import read_program
from titan.errors import InvalidDataError
from titan.pictures import ColorTable, Font, Frame

_SPACE, _LETTERS = 32, 224
"""The first character, and how many the game's own font has."""
_SIDE = 8
_ANY_SIZE = b"\xff\xff"
"""How a font starts whose letters are pictures of any size."""
_FAINTEST = 128
_UNUSED = (("ARIAL_BLACK", "Arial Black"), ("NEAT_FONT", "Large letters"))


def _own(root: Path) -> Font:
    program = read_program(root)
    start = program.find("_font_8x8")
    rows = np.frombuffer(program.memory, np.uint8, _LETTERS * _SIDE, start)
    letters = np.unpackbits(rows.reshape(_LETTERS, _SIDE, 1), axis=2)
    return make_font(
        range(_SPACE, _SPACE + _LETTERS),
        lambda code, _colors: Frame(stencil(letters[code - _SPACE])),
        lambda _code: _SIDE,
        height=_SIDE,
        space=_SIDE,
        encoding="cp437",
    )


def _letters(data: bytes) -> list[np.ndarray]:
    """The letters of a font of ``AK.DAT``: each with its width and height, then a byte for
    each pixel. That is a colour, but of a palette that isn't there; the letters show that they
    are shades, from :data:`_FAINTEST` up to 254."""
    if data[:2] != _ANY_SIZE:
        raise InvalidDataError("not a font with letters of any size")
    found, at = [], 2
    while at + 4 <= len(data):
        width, height = struct.unpack_from(">2H", data, at)
        at += 4
        if at + width * height > len(data):
            raise InvalidDataError("the font ends in the middle of a letter")
        pixels = np.frombuffer(data, np.uint8, width * height, at)
        found.append(pixels.reshape(height, width))
        at += width * height
    return found


def _unused(path: Path, name: str) -> Font:
    held = Datafile.from_file(path).find(name)
    if held is None:
        raise InvalidDataError(f"{path.name} has no font {name}")
    letters = dict(enumerate(_letters(held.data), _SPACE))

    def draw(code: int, _colors: Optional[ColorTable]) -> Frame:
        shades = letters[code].astype(int)
        pixels = np.full((*shades.shape, 4), 255, np.uint8)
        pixels[..., 3] = np.clip((shades - _FAINTEST) * 2 + 3, 0, 255) * (shades > 0)
        return Frame(Image.fromarray(pixels, "RGBA"))

    return make_font(
        letters,
        draw,
        lambda code: letters[code].shape[1],
        height=max((len(shades) for shades in letters.values()), default=_SIDE),
        space=letters[_SPACE].shape[1] if letters else _SIDE,
    )


def list_fonts(flavor: Flavor, config: dict) -> list[PictureSetInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    root, found = install.root, []
    if program := file_in(root, "AK.EXE"):
        found.append(
            font_set("normal", "All text in the game", program, partial(_own, root))
        )
    if texts := file_in(root, "AK.DAT"):
        found += [
            font_set(
                name.lower().replace("_", "-"),
                title,
                texts,
                partial(_unused, texts, name),
                "The game doesn't use it",
            )
            for name, title in _UNUSED
        ]
    return found
