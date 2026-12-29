"""The fonts an Ultima V install has (a ``titan._meta.list_pictures`` provider): letters and
runes, both also in the size for a Hercules card, and the font the story is told in."""

from __future__ import annotations

__all__ = ["list_fonts"]

from titan._archive_list import install_of
from titan._early_install import file_in
from titan._early_pictures import letters_of
from titan._font_list import font_set
from titan._meta import Flavor, PictureSetInfo
from titan.u5.pictures import read_letters, read_stencils

_FONTS = (
    ("normal", "Normal text", "IBM.CH"),
    ("runic", "Runes", "RUNES.CH"),
    ("normal-hercules", "Normal text (Hercules)", "IBM.HCS"),
    ("runic-hercules", "Runes (Hercules)", "RUNES.HCS"),
)


def list_fonts(flavor: Flavor, config: dict) -> list[PictureSetInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    found = [
        font_set(
            key,
            title,
            path,
            lambda path=path: letters_of(read_letters(path)),  # type: ignore[misc]
        )
        for key, title, name in _FONTS
        if (path := file_in(install.root, name))
    ]
    if story := file_in(install.root, "PROPORT.PCS"):
        found.append(
            font_set(
                "story",
                "The story at the start and the end",
                story,
                lambda: letters_of(read_stencils(story), first=ord(" ")),
            )
        )
    return found
