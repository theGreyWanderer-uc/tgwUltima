"""What the things of Ultima Underworld II are (a ``titan._meta.list_placed`` provider)."""

from __future__ import annotations

__all__ = ["list_types"]

from pathlib import Path
from typing import Optional

from titan._meta import Flavor, PlacedSetInfo
from titan._uw_types import uw_types


def list_types(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    return uw_types(flavor, config)
