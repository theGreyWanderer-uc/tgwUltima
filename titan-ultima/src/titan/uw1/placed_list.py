"""What is on an Ultima Underworld install's levels (``titan._meta.list_placed`` provider),
as a new game starts."""

from __future__ import annotations

__all__ = ["list_placed"]

from pathlib import Path
from typing import Optional

from titan._archive_list import child, files, install_of
from titan._meta import Flavor, PlacedSetInfo
from titan._placed_list import map_sets
from titan._uw_placed import uw_level
from titan.errors import InvalidDataError
from titan.placed import Thing
from titan.uw1.ark import UW1ArkArchive
from titan.uw1.levels import LEVELS, level_title


def _things(data: Path, levels: Path, level: int) -> list[Thing]:
    block = UW1ArkArchive.from_file(levels).read(level - 1)
    if block is None:
        raise InvalidDataError(f"{levels}: level {level} is empty")
    return uw_level(data, block, level_title)


def list_placed(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    install = install_of(flavor, config)
    data = child(install.root, "DATA") if install else None
    levels = files(data, "LEV.ARK")
    if data is None or not levels:
        return []
    found: list[PlacedSetInfo] = []
    for level in range(1, LEVELS + 1):
        found += map_sets(
            f"level:{level}",
            level_title(level),
            levels[0],
            lambda level=level: _things(data, levels[0], level),
            pictures="objects",
            nouns={"eggs": "trigger"},
        )
    return found
