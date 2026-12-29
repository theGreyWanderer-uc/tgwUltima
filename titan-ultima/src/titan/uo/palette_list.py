"""The hues an Ultima Online flavor (client) has (``titan._meta.list_palettes`` provider).

UO's art has no palette. ``hues.mul`` holds 32-colour ramps that recolour it, shown
here by the number the game and its servers use, one above their place in the file.
"""

from __future__ import annotations

__all__ = ["PALETTE_COMMAND", "all_palettes_args", "list_palettes"]

from typing import Optional

from titan._meta import Flavor, PaletteInfo
from titan._palettes import listed, palette_file
from titan.uo.art import expand_color16_rgb
from titan.uo.hue import UOHuesFile

PALETTE_COMMAND = ("uo", "hue-export")


def list_palettes(flavor: Flavor, config: dict) -> list[PaletteInfo]:
    path = palette_file(flavor, config, "hues")
    if path is None:
        return []
    try:
        hues = UOHuesFile.from_file(path).hues
    except (OSError, ValueError):
        return []
    return [
        listed(
            f"hue:{hue.client_id}",
            f"Hue {hue.client_id}",
            lambda hue=hue: [expand_color16_rgb(color) for color in hue.colors],  # type: ignore[misc]
            {
                "range_start": str(hue.index),
                "range_end": str(hue.index + 1),
                "limit": "",
            },
            (hue.name.strip(),) if hue.name.strip() else (),
        )
        for hue in hues
    ]


def all_palettes_args(flavor: Flavor, config: dict) -> Optional[dict[str, str]]:
    if palette_file(flavor, config, "hues") is None:
        return None
    return {"range_start": "", "range_end": "", "limit": ""}
