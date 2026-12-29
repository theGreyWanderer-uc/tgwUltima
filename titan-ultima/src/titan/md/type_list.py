"""What the things of Martian Dreams are (a ``titan._meta.list_placed`` provider). The game has
Ultima VI's engine (:func:`titan.u6.type_list.engine_types`)."""

from __future__ import annotations

__all__ = ["list_types"]

from pathlib import Path
from typing import Optional

from titan._archive_list import install_of
from titan._meta import Flavor, PlacedSetInfo
from titan.md.game_profile import resolve_martian_directory
from titan.md.references import read_martian_names
from titan.md.weapons import MD_WEAPONS
from titan.u6.type_list import engine_types

_LIGHT = (
    0x18,
    *range(0x39, 0x3D),
    0x3F,
    0x40,
    0x49,
    0x4A,
    0x4B,
    0x4D,
    0x5B,
    0x5C,
    0x5D,
)
_LIGHT += (0x6B, 0x83, 0x84, 0x14B)
"""Of these, ten weigh as much as ``TILEFLAG`` says, as the game's program has it."""


def list_types(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    try:
        root = resolve_martian_directory(install.root)
    except ValueError:
        return []
    return engine_types(root, lambda: read_martian_names(root), _LIGHT, MD_WEAPONS)
