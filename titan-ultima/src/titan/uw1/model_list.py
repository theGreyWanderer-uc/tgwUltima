"""The 3D models an Ultima Underworld I install has (``titan._meta.list_models`` provider)."""

from __future__ import annotations

__all__ = ["list_models"]

from titan._meta import Flavor, ModelSetInfo
from titan._uw_models import list_uw_models
from titan.uw1.palette import UW1Palette


def list_models(flavor: Flavor, config: dict) -> list[ModelSetInfo]:
    return list_uw_models(flavor, config, UW1Palette.from_file)
