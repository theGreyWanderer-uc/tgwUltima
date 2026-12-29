"""The places of Ultima VII (a ``titan._meta.list_placed`` provider).

The towns, buildings, dungeons and other named places of the Black Gate are those of
:mod:`titan.u7.places`: found in the game's own files, and named by the data that comes with
titan. Serpent Isle has none of that yet, but its scripts ask in which part of the world one is,
and the game's own spell In Wis names most of those parts (:mod:`titan.u7.zones`). A mod can change the map, so nothing is
said of one.
"""

from __future__ import annotations

__all__ = ["list_places"]

from functools import partial
from pathlib import Path
from typing import Iterable, Iterator, Mapping, Optional

from titan._meta import (
    Flavor,
    MapInfo,
    PlacedSetInfo,
    configured_install,
    flavor_config,
)
from titan._placed_list import area, listed_set
from titan.placed import Thing
from titan.u7.map_list import list_maps
from titan.u7.places import (
    MapScan,
    assemble_document,
    available_games,
    find_buildings,
    find_dungeons,
    load_place_data,
)
from titan.u7.places.dungeons import DungeonFinds
from titan.u7.places.buildings import BuildingFinds
from titan.u7.zones import zones

_GAMES = {"u7bg": "bg", "u7si": "si"}
_MODS = ("mod", "exult-game")


def _people(record: Mapping) -> list[str]:
    """Who is there on some day of a new game."""
    return [str(person["name"]).replace("_", " ") for person in record["npcs_at_start"]]


def _signs(record: Mapping) -> list[str]:
    texts = (sign["text"] for sign in record["signs"])
    return list(dict.fromkeys(" ".join(text.split()) for text in texts if text))


def _towns(game: str, info: Optional[MapInfo]) -> Iterator[Thing]:
    data = load_place_data(game)
    towns = [r for r in data["regions"] if r.get("kind") == "town" and r.get("rects")]
    for number, town in enumerate(towns, 1):
        yield area(number, town["name"], town["rects"], info)


def _buildings(scan: MapScan, info: Optional[MapInfo]) -> Iterator[Thing]:
    data = load_place_data(scan.game)
    found = assemble_document(
        scan, data, find_buildings(scan, data["places"]), DungeonFinds([])
    )
    for number, place in enumerate((*found["buildings"], *found["areas"]), 1):
        is_area = "anchor" in place
        yield area(
            number,
            place["name"] or "",
            [place["bbox"]] if place.get("bbox") else place["rects"],
            info,
            place["town"] or "",
            middle=tuple(place["anchor" if is_area else "center"]),  # type: ignore[arg-type]
            kind="open place" if is_area else "building",
            rooms=None if is_area else place["rooms"],
            doors=None if is_area else len(place["doors"]) or None,
            sign=None if is_area else _signs(place),
            people=None if is_area else _people(place),
        )


def _dungeons(scan: MapScan, info: Optional[MapInfo]) -> Iterator[Thing]:
    data = load_place_data(scan.game)
    found = assemble_document(
        scan, data, BuildingFinds([]), find_dungeons(scan, data["regions"])
    )
    for number, place in enumerate(found["dungeons"], 1):
        ways_in = [f"{spot['tx']}, {spot['ty']}" for spot in place["entrances"]]
        yield area(
            number,
            place["name"] or "",
            [place["bbox"]],
            info,
            place["town"] or "",
            middle=tuple(place["center"]),  # type: ignore[arg-type]
            tiles=place["tile_count"],
            ways_in="; ".join(ways_in),
            doors=place["door_count"] or None,
            sign=_signs(place),
            people=_people(place),
        )


def _zones(profile: str, info: Optional[MapInfo]) -> Iterator[Thing]:
    for number, zone in enumerate(zones(profile), 1):
        boxes = [
            [box[side] for side in ("tx0", "ty0", "tx1", "ty1")]
            for box in zone["rects"]
        ]
        yield area(number, zone["name"], boxes, info, id=str(zone["id"]))


def list_places(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    install = configured_install(flavor.game_id, flavor_config(flavor, config))
    static = install.resources.get("static") if install else None
    if static is None or flavor.kind in _MODS:
        return []
    game = _GAMES[flavor.game_id]
    info = next((info for info in list_maps(flavor, config) if info.key == "0"), None)

    def scanned(read, ireg: bool = True) -> Iterable[Thing]:  # type: ignore[no-untyped-def]
        return read(MapScan.load(None, game, 0, read_ireg=ireg, install=install), info)

    if game in available_games():
        found = [
            ("towns", "Towns", partial(_towns, game, info)),
            ("buildings", "Buildings", partial(scanned, _buildings)),
            ("dungeons", "Dungeons and caves", partial(scanned, _dungeons)),
        ]
    else:
        found = [("zones", "Zones", partial(_zones, f"{game}_zones", info))]
    nouns = {"buildings": "building", "dungeons": "dungeon", "zones": "zone"}
    return [
        listed_set("places", key, title, static, load, noun=nouns.get(key, "town"))
        for key, title, load in found
    ]
