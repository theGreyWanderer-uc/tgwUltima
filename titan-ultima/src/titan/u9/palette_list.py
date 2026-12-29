"""The palette an Ultima IX flavor has (``titan._meta.list_palettes`` provider).

``static/ankh.pal`` colours the paletted textures.
"""

from __future__ import annotations

__all__ = ["PALETTE_COMMAND", "all_palettes_args", "list_palettes"]

from typing import Optional

from titan._meta import Flavor, PaletteInfo
from titan._palettes import listed, palette_file
from titan.u9.palette import PALETTE_TRANSPARENCY_INDEX, U9Palette

PALETTE_COMMAND = ("u9", "palette-export")


def list_palettes(flavor: Flavor, config: dict) -> list[PaletteInfo]:
    path = palette_file(flavor, config)
    if path is None:
        return []
    return [
        listed(
            "game",
            "Texture palette",
            lambda: U9Palette.from_file(path).colors,
            {"file": str(path)},
            (path.name,),
            roles={PALETTE_TRANSPARENCY_INDEX: "transparent in textures"},
        )
    ]


def all_palettes_args(flavor: Flavor, config: dict) -> Optional[dict[str, str]]:
    path = palette_file(flavor, config)
    return {"file": str(path)} if path else None
