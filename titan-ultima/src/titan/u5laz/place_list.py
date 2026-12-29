"""The places of Ultima V: Lazarus (a ``titan._meta.list_placed`` provider): those its makers
gave a name to find their way back to (``info/bookmarks.gas``), and where a new game starts.

A place is a piece of ground (a node) and how far it is from its middle, so it has a region but
no coordinates of its own: those take the layout of the whole world, which is a minute's work.
"""

from __future__ import annotations

__all__ = ["list_places"]

from pathlib import Path
from typing import Iterator, Optional

from titan._meta import (
    Flavor,
    MapInfo,
    PlacedSetInfo,
    configured_install,
    flavor_config,
)
from titan._placed_list import listed_set, place_at
from titan.dungeon_siege.gas import GasSection, parse_gas
from titan.placed import Thing
from titan.u5laz.map_list import list_maps
from titan.u5laz.maps import LazarusMap


def _node(place: GasSection) -> str:
    """The ground the place is on: the last of ``x,y,z,0x5ead98f8``."""
    return place.get("position").rpartition(",")[2].strip().lower()


def _regions(
    lazarus: LazarusMap, maps: dict[str, MapInfo], nodes: set[str]
) -> dict[str, MapInfo]:
    """Which region each of *nodes* is in. The regions' lists of nodes are only searched for
    them: reading them properly takes ten times as long."""
    found: dict[str, MapInfo] = {}
    for region, info in maps.items():
        path = f"{lazarus.map.root}regions/{region}/terrain_nodes/nodes.gas"
        if path in lazarus.files:
            text = lazarus.files.read(path).lower()
            for node in nodes - found.keys():
                if f"t:snode,n:{node}]".encode() in text:
                    found[node] = info
    return found


def _places(flavor: Flavor, config: dict) -> Iterator[Thing]:
    install = configured_install("u5laz", flavor_config(flavor, config))
    assert install is not None
    maps = {
        info.args["region"]: info
        for info in list_maps(flavor, config)
        if info.args["region"]
    }
    with LazarusMap(install) as lazarus:

        def sections(file: str, kind: str) -> list[GasSection]:
            path = f"{lazarus.map.root}info/{file}.gas"
            if path not in lazarus.files:
                return []
            (top, *_) = parse_gas(lazarus.files.read(path)).children
            return [section for section in top.children if section.type == kind]

        starts = [
            place
            for group in sections("start_positions", "start_group")
            for place in group.children
            if place.header.strip().lower() == "start_position"
        ]
        known = sorted(sections("bookmarks", "bookmark"), key=lambda place: place.name)
        places = [("a new game starts here", place) for place in starts]
        places += [(place.name, place) for place in known]
        regions = _regions(lazarus, maps, {_node(place) for _, place in places})
    for number, (name, place) in enumerate(places):
        yield place_at(
            number,
            name,
            None,
            regions.get(_node(place)),
            place.get("description").strip(),
            ground=_node(place),
        )


def list_places(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    install = configured_install("u5laz", flavor_config(flavor, config))
    path = install.resources.get("map") if install else None
    if path is None:
        return []
    return [
        listed_set(
            "places", "places", "Named places", path, lambda: _places(flavor, config)
        )
    ]
