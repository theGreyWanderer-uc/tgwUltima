"""The font an Ultima III install has (a ``titan._meta.list_pictures`` provider)."""

from __future__ import annotations

__all__ = ["list_fonts"]

from pathlib import Path

from titan._archive_list import install_of
from titan._dos_pixels import even_rows_first, packed2, rows_of
from titan._early_install import file_in
from titan._early_pictures import CARDS, letters_of
from titan._font_list import font_set
from titan._meta import Flavor, PictureSetInfo
from titan.pictures import Font

_LETTERS, _SIDE = 128, 8


def _letters(path: Path) -> Font:
    rows = packed2(rows_of(path.read_bytes(), 2, _LETTERS * _SIDE))
    return letters_of(
        (even_rows_first(rows[n * _SIDE : (n + 1) * _SIDE]) for n in range(_LETTERS)),
        colors=CARDS["cga"].colors,
    )


def list_fonts(flavor: Flavor, config: dict) -> list[PictureSetInfo]:
    install = install_of(flavor, config)
    path = file_in(install.root, "CHARSET.ULT") if install else None
    if path is None:
        return []
    return [
        font_set("normal", "Normal text", path, lambda: _letters(path), palette="cga")
    ]
