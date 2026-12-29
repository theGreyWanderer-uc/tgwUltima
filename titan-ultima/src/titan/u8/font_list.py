"""The fonts an Ultima VIII flavor has (a ``titan._meta.list_pictures`` provider): the shapes
of ``U8FONTS.FLX``, a frame for each character."""

from __future__ import annotations

__all__ = ["list_fonts"]

from pathlib import Path
from typing import Optional

from titan._archive_list import files, install_of
from titan._font_list import font_set, line_height, make_font
from titan._meta import Flavor, PictureSetInfo
from titan._palettes import palette_file
from titan.archives import open_archive
from titan.errors import InvalidDataError
from titan.pictures import ColorTable, Font, Frame
from titan.u8.palette import U8Palette
from titan.u8.shape import U8Shape

_TITLES = (
    "Light blue, outlined",
    "Narrow, black",
    "Small capitals, blue",
    "Small capitals, white",
    "Small, brown",
    "Orange, outlined",
    "Red, outlined",
    "Green, outlined",
    "Yellow, outlined",
    "Small, blue",
    "Capitals and digits, gold",
    "Capitals and digits, silver",
    "Digits, green",
    "Digits, red",
    "Black, outlined",
    "Black, outlined, second",
)
"""What each font looks like, by its number."""


def _open(path: Path, number: int, colors: Path) -> Font:
    with open_archive(path) as archive:
        shape = U8Shape.from_data(archive.read(number))
    if not shape.frames:
        raise InvalidDataError(f"{path}: font {number} is empty")
    palette = U8Palette.from_file(str(colors))

    def draw(code: int, given: Optional[ColorTable]) -> Frame:
        frame = shape.frames[code]
        alone = U8Shape()
        alone.frames.append(frame)
        (image,) = alone.to_pngs(given or palette)  # type: ignore[arg-type]
        return Frame(image, (frame.xoff, frame.yoff))

    return make_font(
        range(len(shape.frames)),
        draw,
        lambda code: shape.frames[code].width,
        height=line_height((f.height, f.yoff) for f in shape.frames),
        space=shape.frames[min(32, len(shape.frames) - 1)].width,
    )


def list_fonts(flavor: Flavor, config: dict) -> list[PictureSetInfo]:
    colors = palette_file(flavor, config)
    if colors is None or install_of(flavor, config) is None:
        return []
    return [
        font_set(
            f"font-{number}",
            title,
            path,
            lambda path=path, number=number: _open(path, number, colors),  # type: ignore[misc]
            f"Number {number}",
            palette="effect:normal",
        )
        for path in files(colors.parent, "U8FONTS.FLX")
        for number, title in enumerate(_TITLES)
    ]
