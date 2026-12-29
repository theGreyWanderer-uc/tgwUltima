"""The places of Ultima Online (a ``titan._meta.list_placed`` provider).

The client has no names for places: its server does. With a server profile
(:mod:`titan.uo.server_profile`) set up there are the regions of each map: towns, dungeons,
fields. The houses, ships and other things that are put down whole are in the client's own
files.
"""

from __future__ import annotations

__all__ = ["list_places"]

from collections import Counter
from functools import partial
from pathlib import Path
from typing import Iterator, Optional

from titan._archive_list import files, install_of
from titan._meta import Flavor, MapInfo, PlacedSetInfo
from titan._placed_list import area, listed_set, place_at
from titan.placed import Thing
from titan.uo.installs import resolve_install, server_references
from titan.uo.map_list import list_maps
from titan.uo.multi import UOMultis
from titan.uo.picture_list import house_names
from titan.uo.server_profile import ServerProfile
from titan.uo.tiledata import UOTileData

_REGION = "Region"
"""How the names of a server's kinds of regions end: ``TownRegion``."""


def _kind(name: str) -> str:
    """``"no housing"`` for ``NoHousingRegion``."""
    words = "".join(
        f" {c.lower()}" if c.isupper() else c for c in name.removesuffix(_REGION)
    )
    return words.strip()


def _regions(profile: ServerProfile, facet: str, info: MapInfo) -> Iterator[Thing]:
    for number, region in enumerate(profile.regions[facet], 1):
        rects = region["rects"]
        assert isinstance(rects, list)
        houses = "allowed" if region["allow"] else "not allowed"
        if region["allow"] and region["no_housing"]:
            houses = "allowed if its middle is outside"
        yield area(
            number,
            str(region["name"]),
            [(x, y, x + w - 1, y + h - 1) for x, y, w, h, *_ in rects],
            info,
            _kind(str(region["type"])),
            houses=houses,
        )


def _houses(client: Path, tiledata: Path) -> Iterator[Thing]:
    multis = UOMultis.from_client(client)
    items = UOTileData.from_file(tiledata)
    names = house_names(multis, items)
    for number, multi in sorted(multis.multis.items()):
        parts = multi.visible_components
        x0, x1, y0, y1, z0, z1 = multi.bounds
        made_of = Counter(
            items.statics[part.item_id].singular
            for part in parts
            if part.item_id < len(items.statics)
        )
        for name in [n for n in made_of if not n or n.lower().startswith("nodraw")]:
            del made_of[name]  # nothing that can be seen
        yield place_at(
            number,
            names.get(number, ""),
            note=""
            if number in names
            else ", ".join(n for n, _ in made_of.most_common(2)),
            picture=(number, 0),
            size=f"{x1 - x0 + 1} x {y1 - y0 + 1}",
            height=z1 - z0 or None,
            pieces=len(parts),
            made_of=[name for name, _ in made_of.most_common(5)],
        )


def list_places(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    client = resolve_install(flavor.args.get("client") or str(install.root), config)[1]
    path = server_references(config, client).get("server_profile")
    profile = ServerProfile.load(path) if path and Path(path).is_file() else None
    facets = {
        name.replace(" ", "").lower(): name
        for name in (profile.regions if profile else ())
    }
    found = []
    for info in list_maps(flavor, config):
        facet = facets.get(info.title.replace(" ", "").lower())
        if profile is not None and profile.path is not None and facet:
            found.append(
                listed_set(
                    "places",
                    info.key,
                    info.title,
                    profile.path,
                    partial(_regions, profile, facet, info),
                    profile.name,
                    noun="region",
                )
            )
    root = install.root
    for houses in files(root, "MultiCollection.uop") or files(root, "multi.mul"):
        for tiledata in files(root, "tiledata.mul"):
            found.append(
                listed_set(
                    "places",
                    "houses",
                    "Houses and ships",
                    houses,
                    partial(_houses, root, tiledata),
                    noun="house",
                    pictures="houses",
                )
            )
    return found
