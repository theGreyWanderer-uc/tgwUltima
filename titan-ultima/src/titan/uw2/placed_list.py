"""What is on an Ultima Underworld II install's levels (``titan._meta.list_placed``
provider), as a new game starts."""

from __future__ import annotations

__all__ = ["level_title", "list_placed"]

from pathlib import Path
from typing import Optional

from titan._archive_list import child, files, install_of
from titan._meta import Flavor, PlacedSetInfo
from titan._placed_list import map_sets
from titan._uw_placed import uw_level
from titan.placed import Thing
from titan.uw2.ark import ArkArchive
from titan.uw2.level import level_name_for_slot
from titan.uw2.map_list import list_maps


def level_title(level: int) -> str:
    """Levels are counted from 1 in the game's data."""
    return level_name_for_slot(level - 1) or f"level slot {level - 1}"


def _things(data: Path, levels: Path, slot: int) -> list[Thing]:
    return uw_level(
        data, ArkArchive.from_file(levels).get_decoded_block(slot), level_title
    )


def list_placed(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    install = install_of(flavor, config)
    data = child(install.root, "DATA") if install else None
    levels = files(data, "LEV.ARK")
    if data is None or not levels:
        return []
    found: list[PlacedSetInfo] = []
    for info in list_maps(flavor, config):
        found += map_sets(
            info.key,
            info.title,
            levels[0],
            lambda slot=int(info.args["slots"]): _things(data, levels[0], slot),
            pictures="objects",
            nouns={"eggs": "trigger"},
        )
    return found
