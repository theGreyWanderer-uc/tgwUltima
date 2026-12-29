"""Who is in an Ultima Underworld install as a new game starts, and its kinds of creatures
(``titan._meta.list_placed`` provider)."""

from __future__ import annotations

__all__ = ["list_people"]

from pathlib import Path
from typing import Optional

from titan._archive_list import child, files, install_of
from titan._meta import Flavor, MapInfo, PlacedSetInfo
from titan._uw_people import uw_people
from titan.uw1.ark import UW1ArkArchive
from titan.uw1.levels import LEVELS, level_title


def list_people(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    install = install_of(flavor, config)
    data = child(install.root, "DATA") if install else None
    levels = files(data, "LEV.ARK")
    if data is None or not levels:
        return []

    def block(level: int) -> Optional[bytes]:
        return UW1ArkArchive.from_file(levels[0]).read(level - 1)

    return uw_people(
        data,
        levels[0],
        [
            (MapInfo(f"level:{n}", level_title(n), {}), lambda n=n: block(n))  # type: ignore[misc]
            for n in range(1, LEVELS + 1)
        ],
        level_title,
    )
