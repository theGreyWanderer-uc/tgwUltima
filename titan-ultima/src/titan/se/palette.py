"""The palettes of Savage Empire: ``SEPAL`` in play, and the three of ``SAVAGE.PAL``, which the
menu and the story are drawn with.

``SEPAL`` is like Ultima VI's. ``SAVAGE.PAL`` is a library with one entry: three palettes of 256
colours in a row, whose values go to 255. In play, colours move as they do in Martian Dreams.
"""

from __future__ import annotations

__all__ = ["SCENE_PALETTES", "build_savage_palette", "read_savage_palettes"]

from pathlib import Path

from titan.archives import open_archive
from titan.md.palette import build_martian_palette
from titan.u6.palette import PALETTE_DATA_SIZE, U6Palette, U6PaletteError

SCENE_PALETTES = {
    "introduction": "Introduction and main menu",
    "story": "Creating a character, the story so far and the ending",
    "title": "Title sequence",
}
"""Key -> title of each palette of ``SAVAGE.PAL``, in its order, as the game's program uses
them (the public project ``u6se-decompiled``)."""


def read_savage_palettes(path: Path) -> list[U6Palette]:
    """Every palette of a file: the three of ``SAVAGE.PAL``, or the one of ``SEPAL``."""
    data = path.read_bytes()
    if int.from_bytes(data[:4], "little") != len(data):
        return [U6Palette.parse(data)]
    with open_archive(path) as library:
        raw = library.read(0)
    if len(raw) < PALETTE_DATA_SIZE:
        raise U6PaletteError(f"{path}: there is no palette in it")
    found = []
    for at in range(0, len(raw) - PALETTE_DATA_SIZE + 1, PALETTE_DATA_SIZE):
        palette = U6Palette()
        one = raw[at : at + PALETTE_DATA_SIZE]
        palette.colors = list(zip(one[::3], one[1::3], one[2::3]))
        found.append(palette)
    return found


def build_savage_palette(base: U6Palette, tick: int = 0) -> U6Palette:
    """The game's palette after its colours moved *tick* times; 0 is the palette as stored."""
    return build_martian_palette(base, tick)
