"""The palettes an Ultima VIII flavor has (``titan._meta.list_palettes`` provider).

``U8PAL.PAL`` is the only palette file. The rest are what the game turns it into for
a storm, a flash and so on (:data:`titan.u8.palette_browser.U8_PALETTE_EFFECTS`).
"""

from __future__ import annotations

__all__ = ["PALETTE_COMMAND", "all_palettes_args", "list_palettes"]

from typing import Optional

from titan._meta import Flavor, PaletteInfo
from titan._palettes import listed, palette_file
from titan.u8.palette_browser import (
    U8_PALETTE_EFFECT_KEYS,
    U8_PALETTE_EFFECTS,
    U8PaletteSource,
)

PALETTE_COMMAND = ("u8", "palette-export")
ROLES = {
    255: "transparent in sprites",
    **{
        index: "see-through tint, where Pentagram draws translucent art"
        for index in range(8, 15)
    },
}


def list_palettes(flavor: Flavor, config: dict) -> list[PaletteInfo]:
    path = palette_file(flavor, config)
    if path is None:
        return []
    return [
        listed(
            f"effect:{key}",
            U8_PALETTE_EFFECTS[effect] if effect else "Game palette",
            lambda effect=effect: U8PaletteSource.load(path).palette(effect).colors,  # type: ignore[misc]
            {"file": str(path), "effect": key},
            ("Effect the game computes",) if effect else (path.name,),
            roles=ROLES,
        )
        for effect, key in enumerate(U8_PALETTE_EFFECT_KEYS)
    ]


def all_palettes_args(flavor: Flavor, config: dict) -> Optional[dict[str, str]]:
    path = palette_file(flavor, config)
    return {"file": str(path), "effect": "all"} if path else None
