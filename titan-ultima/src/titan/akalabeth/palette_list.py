"""The colours Akalabeth is drawn in (``titan._meta.list_palettes`` provider)."""

from __future__ import annotations

__all__ = ["PALETTE_COMMAND", "all_palettes_args", "list_palettes"]

from typing import Optional

from titan._archive_list import install_of
from titan._early_palettes import list_early_palettes
from titan._meta import Flavor

PALETTE_COMMAND = ("akalabeth", "palette-export")
list_palettes = list_early_palettes


def all_palettes_args(flavor: Flavor, config: dict) -> Optional[dict[str, str]]:
    return {"palette_name": ""} if install_of(flavor, config) else None
