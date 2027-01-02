"""The places of Akalabeth's world (a ``titan._meta.list_placed`` provider): the castle, the
towns and the entrances to the dungeon, as the lucky number has them
(:mod:`titan.akalabeth.land`). Only the castle has a name."""

from __future__ import annotations

__all__ = ["list_places"]

from itertools import count
from pathlib import Path
from typing import Iterator, Optional

import numpy as np

from titan._archive_list import install_of
from titan._early_install import file_in
from titan._meta import Flavor, MapInfo, PlacedSetInfo
from titan._placed_list import listed_set, place_at
from titan.akalabeth.land import LANDS, Land, make_world
from titan.akalabeth.map_list import list_maps
from titan.akalabeth.maps import WORLD, where_from
from titan.akalabeth.picture_list import LAND
from titan.placed import Thing

_KINDS = {
    Land.CASTLE: "gives quests",
    Land.TOWN: "Adventure Shop",
    Land.DUNGEON: "every entrance leads to the same dungeon",
}


def _places(lucky: int, info: Optional[MapInfo]) -> Iterator[Thing]:
    world = make_world(lucky)
    numbers = count(1)
    for land, note in _KINDS.items():
        for nth, (y, x) in enumerate(np.argwhere(world.squares == land).tolist(), 1):
            starts = ", where a new game starts" if (x, y) == world.start else ""
            yield place_at(
                next(numbers),
                LANDS[land] if land is Land.CASTLE else f"{LANDS[land]} {nth}",
                (x, y, 0),
                info,
                note + starts,
                picture=(int(land), 0),
            )


def list_places(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    install = install_of(flavor, config)
    program = file_in(install.root, "AK.EXE") if install else None
    if install is None or program is None:
        return []
    lucky, note = where_from(install.root, save)
    world = next(
        (info for info in list_maps(flavor, config) if info.key == WORLD), None
    )
    return [
        listed_set(
            "places",
            "places",
            "Places",
            program,
            lambda: _places(lucky, world),
            note,
            units="squares",
            pictures=LAND,
        )
    ]
