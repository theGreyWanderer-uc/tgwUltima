"""What the ``map_list`` modules of Akalabeth and Ultima I to V share (providers of
``titan._meta.list_maps``): each lists what the game's ``maps`` module finds."""

from __future__ import annotations

__all__ = ["EARLY_MAP_OPTIONS", "list_early_maps"]

from importlib import import_module

from titan._archive_list import install_of
from titan._meta import Flavor, MapInfo

EARLY_MAP_OPTIONS = ("resolution", "part", "no_people", "grid")


def list_early_maps(flavor: Flavor, config: dict) -> list[MapInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    maps = import_module(f"titan.{flavor.game_id}.maps").game_maps(install.root)
    return [
        MapInfo(info.key, info.title, {"map_name": info.key}, info.notes)
        for info in maps
    ]
