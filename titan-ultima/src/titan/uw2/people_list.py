"""Who is in an Ultima Underworld II install as a new game starts, and its kinds of creatures
(``titan._meta.list_placed`` provider)."""

from __future__ import annotations

__all__ = ["list_people"]

from pathlib import Path
from typing import Optional

from titan._archive_list import child, files, install_of
from titan._meta import Flavor, PlacedSetInfo
from titan._uw_people import uw_people
from titan.uw2.ark import ArkArchive
from titan.uw2.map_list import list_maps
from titan.uw2.placed_list import level_title


def list_people(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    install = install_of(flavor, config)
    data = child(install.root, "DATA") if install else None
    levels = files(data, "LEV.ARK")
    if data is None or not levels:
        return []

    def block(slot: int) -> bytes:
        return ArkArchive.from_file(levels[0]).get_decoded_block(slot)

    return uw_people(
        data,
        levels[0],
        [
            (info, lambda slot=int(info.args["slots"]): block(slot))  # type: ignore[misc]
            for info in list_maps(flavor, config)
        ],
        level_title,
    )
