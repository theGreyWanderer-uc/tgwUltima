"""The fonts an Ultima IX flavor has (a ``titan._meta.list_pictures`` provider): textures
among those of the windows with a frame for each character from the space on."""

from __future__ import annotations

__all__ = ["list_fonts"]

from pathlib import Path
from typing import Optional

from titan._archive_list import child, install_of
from titan._font_list import font_set, line_height, make_font
from titan._meta import Flavor, PictureSetInfo
from titan._palettes import palette_file
from titan.errors import InvalidDataError
from titan.pictures import ColorTable, Font, Frame
from titan.u9.picture_list import FONTS, Textures, stored_textures

_FIRST, _COUNT = 32, 224


def _open(
    path: Path, info: Optional[Path], colors: Optional[Path], number: int
) -> Font:
    frames = Textures(path, info, colors).draw(number)
    if len(frames) != _COUNT:
        raise InvalidDataError(
            f"{path}: texture {number} has {len(frames)} frames; a font has {_COUNT}"
        )

    def anchor(code: int) -> tuple[int, int]:
        return frames[code - _FIRST].anchor or (0, 0)

    def empty(code: int) -> bool:
        """The space is, and what the font has no picture of: one pixel, whose anchor lies
        about in the middle of the room it takes."""
        return frames[code - _FIRST].image.size == (1, 1)

    def draw(code: int, _palette: Optional[ColorTable]) -> Frame:
        return Frame(frames[code - _FIRST].image, anchor(code))

    def advance(code: int) -> int:
        return frames[code - _FIRST].image.width + 1

    return make_font(
        (code for code in range(_FIRST, _FIRST + _COUNT) if not empty(code)),
        draw,
        advance,
        height=line_height(
            (frame.image.height, (frame.anchor or (0, 0))[1]) for frame in frames
        ),
        space=max(4, 2 * anchor(_FIRST)[0]),
        encoding="cp1252",
    )


def list_fonts(flavor: Flavor, config: dict) -> list[PictureSetInfo]:
    install = install_of(flavor, config)
    path, info = stored_textures(child(install.root, "static") if install else None)
    if path is None:
        return []
    colors = palette_file(flavor, config)
    return [
        font_set(
            f"font-{number}",
            title,
            path,
            lambda number=number: _open(path, info, colors, number),  # type: ignore[misc]
            f"Texture {number}",
        )
        for number, title in FONTS.items()
    ]
