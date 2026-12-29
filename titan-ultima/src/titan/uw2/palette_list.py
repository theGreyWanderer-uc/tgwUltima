"""The palettes an Ultima Underworld II flavor has (``titan._meta.list_palettes``
provider): every one in ``DATA/PALS.DAT``. Neither the game's names for them nor
what each is for is known; 0 is the one titan draws textures with."""

from __future__ import annotations

__all__ = ["PALETTE_COMMAND", "all_palettes_args", "list_palettes"]

from typing import Optional

from titan._meta import Flavor, PaletteInfo
from titan._uw_palettes import all_uw_palettes_args, list_uw_palettes
from titan.uw2.palette import UW2Palette

PALETTE_COMMAND = ("uw2", "palette-export")


def list_palettes(flavor: Flavor, config: dict) -> list[PaletteInfo]:
    return list_uw_palettes(
        flavor, config, lambda path, index: UW2Palette.from_file(path, index).colors
    )


def all_palettes_args(flavor: Flavor, config: dict) -> Optional[dict[str, str]]:
    return all_uw_palettes_args(flavor, config)
