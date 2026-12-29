"""What moves in an Ultima Underworld I install (``titan._meta.list_animations`` provider)."""

from __future__ import annotations

__all__ = ["list_animations"]

from titan._meta import AnimationSetInfo, Flavor
from titan._uw_animations import list_uw_animations
from titan._uw_critters import read_uw1_critters
from titan.uw1.palette import UW1Palette


def list_animations(flavor: Flavor, config: dict) -> list[AnimationSetInfo]:
    return list_uw_animations(flavor, config, UW1Palette.from_file, read_uw1_critters)
