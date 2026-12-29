"""The font an Ultima IV install has, for EGA and for CGA (a ``titan._meta.list_pictures``
provider)."""

from __future__ import annotations

__all__ = ["list_fonts"]

from pathlib import Path

from titan._archive_list import install_of
from titan._dos_pixels import packed2, packed4, rows_of
from titan._early_install import file_in
from titan._early_pictures import CARDS, letters_of
from titan._font_list import font_set
from titan._meta import Flavor, PictureSetInfo
from titan.pictures import Font

_LETTERS, _SIDE = 128, 8


def _letters(path: Path, graphics: str) -> Font:
    few = graphics == "cga"
    rows = rows_of(path.read_bytes(), 2 if few else 4, _LETTERS * _SIDE)
    pixels = packed2(rows) if few else packed4(rows)
    return letters_of(
        (pixels[n * _SIDE : (n + 1) * _SIDE] for n in range(_LETTERS)),
        colors=CARDS[graphics].colors,
    )


def list_fonts(flavor: Flavor, config: dict) -> list[PictureSetInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    return [
        font_set(
            "normal" + card.key,
            "Normal text" + card.title,
            path,
            lambda path=path, graphics=graphics: _letters(path, graphics),  # type: ignore[misc]
            palette=card.palette,
        )
        for graphics, card in CARDS.items()
        if (path := file_in(install.root, f"CHARSET.{graphics.upper()}"))
    ]
