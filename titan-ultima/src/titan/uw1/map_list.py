"""The maps an Ultima Underworld I flavor has (``titan._meta.list_maps`` provider): the nine
levels of ``DATA/LEV.ARK``. ``map-render --level N`` renders one."""

from __future__ import annotations

__all__ = ["MAP_COMMAND", "MAP_OPTIONS", "list_maps"]

from titan._archive_list import install_of
from titan._meta import Flavor, MapInfo
from titan.errors import InvalidDataError

MAP_COMMAND = ("uw1", "map-render")
MAP_OPTIONS = ("resolution",)


def list_maps(flavor: Flavor, config: dict) -> list[MapInfo]:
    from titan.uw1.ark import UW1ArkArchive
    from titan.uw1.levels import UW1Levels, level_title, world_name

    install = install_of(flavor, config)
    levels = install.resources.get("levels") if install else None
    if levels is None or not levels.is_file():
        return []
    try:
        archive = UW1ArkArchive.from_file(levels)
    except (OSError, InvalidDataError):
        return []
    return [
        MapInfo(
            f"level:{level}",
            level_title(level),
            {"level": str(level)},
            (world_name(level),),
        )
        for level in UW1Levels.slots
        if level <= archive.entry_count and archive.blocks[level - 1].size
    ]
