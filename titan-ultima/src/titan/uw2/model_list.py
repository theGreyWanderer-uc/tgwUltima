"""The 3D models an Ultima Underworld II install has (``titan._meta.list_models`` provider)."""

from __future__ import annotations

__all__ = ["list_models"]

from titan._meta import Flavor, ModelSetInfo
from titan._uw_models import list_uw_models
from titan.uw2.palette import UW2Palette


def list_models(flavor: Flavor, config: dict) -> list[ModelSetInfo]:
    return list_uw_models(flavor, config, UW2Palette.from_file)
