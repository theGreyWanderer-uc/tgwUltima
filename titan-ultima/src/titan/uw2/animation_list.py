"""What moves in an Ultima Underworld II install (``titan._meta.list_animations`` provider)."""

from __future__ import annotations

__all__ = ["list_animations"]

from titan._meta import AnimationSetInfo, Flavor
from titan._uw_animations import list_uw_animations
from titan._uw_critters import read_uw2_critters
from titan.uw2.palette import UW2Palette


def list_animations(flavor: Flavor, config: dict) -> list[AnimationSetInfo]:
    return list_uw_animations(flavor, config, UW2Palette.from_file, read_uw2_critters)
