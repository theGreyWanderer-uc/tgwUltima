"""What the things of Savage Empire are (a ``titan._meta.list_placed`` provider). The game has
Ultima VI's engine (:func:`titan.u6.type_list.engine_types`)."""

from __future__ import annotations

__all__ = ["list_types"]

from pathlib import Path
from typing import Optional

from titan._archive_list import install_of
from titan._meta import Flavor, PlacedSetInfo
from titan.se.game_profile import resolve_savage_directory
from titan.se.references import read_savage_names
from titan.se.weapons import SE_WEAPONS
from titan.u6.type_list import engine_types

_LIGHT = (
    *(0x29, 0x30, 0x36, 0x37, 0x38, 0x40, 0x45, 0x47, 0x48, 0x49, 0x4A),
    *(0x78, 0x7B, 0x81, 0x82, 0x86, 0xBF),
)
"""Of these, ten weigh as much as ``TILEFLAG`` says, as the game's program has it."""


def list_types(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    try:
        root = resolve_savage_directory(install.root)
    except ValueError:
        return []
    return engine_types(root, lambda: read_savage_names(root), _LIGHT, SE_WEAPONS)
