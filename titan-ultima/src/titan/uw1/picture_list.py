"""The pictures an Ultima Underworld I install has (``titan._meta.list_pictures`` provider)."""

from __future__ import annotations

__all__ = ["list_pictures"]

from titan._meta import Flavor, PictureSetInfo
from titan._uw_pictures import list_uw_pictures
from titan.uw1.palette import UW1Palette


def list_pictures(flavor: Flavor, config: dict) -> list[PictureSetInfo]:
    return list_uw_pictures(flavor, config, UW1Palette.from_file)
