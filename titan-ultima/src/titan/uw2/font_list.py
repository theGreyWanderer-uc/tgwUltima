"""The fonts an Ultima Underworld II install has (a ``titan._meta.list_pictures`` provider)."""

from __future__ import annotations

__all__ = ["list_fonts"]

from titan._meta import Flavor, PictureSetInfo
from titan._uw_fonts import list_uw_fonts


def list_fonts(flavor: Flavor, config: dict) -> list[PictureSetInfo]:
    return list_uw_fonts(flavor, config)
