"""The tiles of Ultima V, what they show, and how the game stores its pictures.

``TILES.16`` has 512 tiles of 16x16 pixels with four bits a pixel, and ``TILES.4`` the same with
two for CGA. Both are packed as Ultima VI's files are. The game's own word for each tile is in
``LOOK2.DAT``, which is what its Look command says.
"""

from __future__ import annotations

__all__ = ["FRAMES", "read_look", "read_tiles", "tile_names", "unpacked"]

import struct
from pathlib import Path

from titan._dos_pixels import CGA, EGA, Sheet, packed2, packed4, rows_of
from titan._early_install import file_in
from titan.errors import InvalidDataError
from titan.u6.lzw import U6Lzw

SIDE, TILES = 16, 512
FIRST_FIGURE = 0x140
FRAMES = 4
"""Who moves has four tiles one after the other, from :data:`FIRST_FIGURE` on."""
_NOTHING = ("", "*", "x")


def unpacked(path: Path) -> bytes:
    """The contents of a packed file: ``.16``, ``.4`` and most ``.BIT``."""
    return U6Lzw.decompress(path.read_bytes())


def read_tiles(root: Path, graphics: str = "ega") -> Sheet:
    """The 512 tiles, in 16 colours (``ega``) or four (``cga``)."""
    name = "TILES.4" if graphics == "cga" else "TILES.16"
    path = file_in(root, name)
    if path is None:
        raise FileNotFoundError(f"File not found: {root / name}")
    data = unpacked(path)
    if graphics == "cga":
        return Sheet.cut(packed2(rows_of(data, 4, SIDE * TILES)), SIDE, CGA)
    return Sheet.cut(packed4(rows_of(data, 8, SIDE * TILES)), SIDE, EGA)


def read_look(path: Path) -> dict[int, str]:
    """Tile number -> what Look says of it, from ``LOOK2.DAT``; without those it has no
    words for."""
    data = path.read_bytes()
    if len(data) < 2 * TILES:
        raise InvalidDataError(f"{path.name} is too short for {TILES} tiles")
    names = {}
    for tile, start in enumerate(struct.unpack_from(f"<{TILES}H", data)):
        words = data[start : data.find(b"\0", start)].decode("cp437").strip()
        if words not in _NOTHING:
            names[tile] = words
    return names


def tile_names(root: Path) -> dict[int, str]:
    """:func:`read_look` of the game in *root*; nothing if the file is missing."""
    path = file_in(root, "LOOK2.DAT")
    return read_look(path) if path is not None else {}
