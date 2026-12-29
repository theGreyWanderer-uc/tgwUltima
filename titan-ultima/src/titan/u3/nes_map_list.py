"""The maps of the NES version of Ultima III (``titan._meta.list_maps`` provider): its two
lands, which titan makes Ultima VII maps of. titan has their layout; the terrain is Serpent
Isle's."""

from __future__ import annotations

__all__ = ["MAP_COMMAND", "MAP_OPTIONS", "list_maps"]

from titan._meta import Flavor, MapInfo
from titan.u3.u3_nes_sosaria import LANDS

MAP_COMMAND = ("u3", "map-create")
MAP_OPTIONS = ("seed", "resolution", "map_num")


def list_maps(flavor: Flavor, config: dict) -> list[MapInfo]:
    return [
        MapInfo(
            key,
            land.title,
            {"land": key, "render": "true"},
            (
                "An Ultima VII map, made of Serpent Isle's "
                + ("snow and ice" if land.ice else "terrain"),
            ),
        )
        for key, land in LANDS.items()
    ]
