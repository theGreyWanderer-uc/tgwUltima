"""The places of Ultima IX (a ``titan._meta.list_placed`` provider).

Rooms and other closed spaces have the names their makers gave them (``spaces.flx``). The zones
(``areas.flx``) have none: they're boxes in which something is set off, or in which monsters
may turn up, and are called after those. The points on the roads (``highway.dat``) are what
people find their way along in Britannia.
"""

from __future__ import annotations

__all__ = ["list_places"]

from collections import Counter
from functools import partial
from pathlib import Path
from typing import Iterator, Mapping, Optional

from titan._archive_list import child, files, install_of
from titan._meta import Flavor, MapInfo, PlacedSetInfo
from titan._picture_list import listed_names
from titan._placed_list import area, listed_set, place_at
from titan.placed import Thing
from titan.u9.gameplay_zones import U9Areas
from titan.u9.highway import U9Highway
from titan.u9.map_list import list_maps, region_name
from titan.u9.spaces import U9Spaces
from titan.u9.typename import U9TypeNames

_BRITANNIA = 9
"""The region the roads are in."""

Regions = Mapping[int, MapInfo]


def _on(regions: Regions, number: int) -> MapInfo:
    """The map of region *number*. The files also know regions the game has no ground for."""
    return regions.get(number) or MapInfo("", region_name(number)[0], {})


def _rooms(path: Path, regions: Regions) -> Iterator[Thing]:
    for room in U9Spaces.from_file(path).spaces():
        corners = [wall.reference_point for wall in room.boundaries]
        xs, ys, zs = zip(*corners) if corners else ((), (), ())
        yield area(
            room.space_id,
            " ".join(room.name.split()),
            [tuple(map(round, (min(xs), min(ys), max(xs), max(ys))))]
            if corners
            else [],
            _on(regions, room.world_map_id),
            height=round(min(zs)) if corners else 0,
            walls=len(room.boundaries) or None,
            openings=room.portal_count or None,
            sound=room.sound_template_id,
            echo=room.acoustic_environment_id,
            hides_what_is_outside=room.hide_outside,
        )


def _zones(path: Path, regions: Regions, names: Optional[Path]) -> Iterator[Thing]:
    called = U9TypeNames.from_file(names) if names else None

    def name(number: int) -> str:
        return (called and called.name_for(number)) or f"type {number}"

    for zone in U9Areas.from_file(path).zones():
        table = zone.encounter_table
        choices = Counter[str]()
        for choice in table.active_choices if table else ():
            choices[name(choice.object_type_id)] += choice.selection_weight
        total = sum(choices.values())
        yield area(
            zone.zone_id,
            f"Monsters: {listed_names(choices)}"
            if choices
            else "Sets something off"
            if zone.trigger_enabled
            else "",
            [(*box.minimum[:2], *box.maximum[:2]) for box in zone.boxes],
            _on(regions, zone.world_map_id),
            height=zone.boxes[0].minimum[2] if zone.boxes else 0,
            monsters=[
                f"{monster} ({share * 100 / total:.0f}%)"
                if len(choices) > 1
                else monster
                for monster, share in choices.items()
            ],
            chance_percent=zone.encounter_chance_percent if choices else None,
            sets_something_off=zone.trigger_enabled,
        )


def _roads(path: Path, regions: Regions) -> Iterator[Thing]:
    roads = U9Highway.from_file(path)
    neighbors = roads.neighbors()
    for point in sorted(roads.points, key=lambda point: point.link):
        link = point.link
        yield place_at(
            link,
            "",
            (point.x, point.y, 0),
            _on(regions, _BRITANNIA),
            leads_to=sorted(neighbors.get(link, ())),
            routes=len(roads.routes_through(link)) or None,
        )


def list_places(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    install = install_of(flavor, config)
    static = child(install.root, "static") if install else None
    if static is None:
        return []
    regions = {
        int(info.key.partition(":")[2]): info for info in list_maps(flavor, config)
    }
    names = next(iter(files(static, "TYPENAME.FLX")), None)
    sets = (
        ("rooms", "Rooms", "spaces.flx", "room", _rooms),
        ("zones", "Zones", "areas.flx", "zone", partial(_zones, names=names)),
        ("roads", "Points on the roads", "highway.dat", "point", _roads),
    )
    return [
        listed_set(
            "places",
            key,
            title,
            path,
            partial(read, path, regions),
            noun=noun,
            units="world units",
        )
        for key, title, file, noun, read in sets
        for path in files(static, file)
    ]
