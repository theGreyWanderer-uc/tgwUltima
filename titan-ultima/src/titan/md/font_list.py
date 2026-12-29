"""The fonts a Martian Dreams install has (a ``titan._meta.list_pictures`` provider): an item
of ``SYSTEM.LZC`` like one of Ultima VI's ``U6.CH``, and one of ``FONTS.LZC`` like its
``U6.SET``."""

from __future__ import annotations

__all__ = ["list_fonts"]

from pathlib import Path
from typing import Callable

from titan._archive_list import files, install_of
from titan._font_list import font_set
from titan._meta import Flavor, PictureSetInfo
from titan.md.game_profile import resolve_martian_directory
from titan.pictures import Font
from titan.u6.font_list import letters, story_letters
from titan.u6.lib import U6Library

_FONTS: tuple[tuple[str, str, str, int, Callable[[bytes], Font]], ...] = (
    ("story", "Conversations and the story", "FONTS.LZC", 0, story_letters),
    ("normal", "Normal text", "SYSTEM.LZC", 3, letters),
)
"""Key, title, library, number in it, and what reads it."""


def _open(path: Path, item: int, read: Callable[[bytes], Font]) -> Font:
    library = U6Library.from_file(path, entry_size=4, has_size_header=True)
    return read(library.get_item(item))


def list_fonts(flavor: Flavor, config: dict) -> list[PictureSetInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    try:
        root = resolve_martian_directory(install.root)
    except ValueError:
        return []
    return [
        font_set(
            key,
            title,
            path,
            lambda path=path, item=item, read=read: _open(path, item, read),  # type: ignore[misc]
            f"Item {item}",
        )
        for key, title, name, item, read in _FONTS
        for path in files(root, name)
    ]
