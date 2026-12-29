"""The fonts of both Ultima Underworld games, which have the same files
(:mod:`titan.uw2.font`)."""

from __future__ import annotations

__all__ = ["list_uw_fonts"]

from pathlib import Path

from titan._archive_list import child, files, install_of
from titan._font_list import font_set, make_font, stencil
from titan._meta import Flavor, PictureSetInfo
from titan.pictures import Font, Frame
from titan.uw2.font import UW2Font

_TITLES = {
    "FONT5X6P.SYS": ("normal", "Normal text"),
    "FONT5X6I.SYS": ("italic", "Normal text, slanted"),
    "FONT4X5P.SYS": ("small", "Small text"),
    "FONTBIG.SYS": ("big", "Big letters"),
    "FONTBUTN.SYS": ("buttons", "Buttons"),
    "FONTCHAR.SYS": ("character", "Creating a character"),
}
"""The files, those of the most text first: key and title."""


def _open(path: Path) -> Font:
    font = UW2Font.from_file(path)
    return make_font(
        range(len(font)),
        lambda code, _palette: Frame(stencil(font.glyph_array(code))),
        font.width,
        height=font.height,
        space=font.space,
    )


def list_uw_fonts(flavor: Flavor, config: dict) -> list[PictureSetInfo]:
    install = install_of(flavor, config)
    there = files(child(install.root, "DATA") if install else None, *_TITLES)
    order = list(_TITLES)
    there.sort(key=lambda path: order.index(path.name.upper()))
    return [
        font_set(*_TITLES[path.name.upper()], path, lambda path=path: _open(path))
        for path in there
    ]
