"""What is on an Ultima VIII flavor's maps (``titan._meta.list_placed`` provider).

``FIXED.DAT`` has what never changes. The rest is in a save's ``NONFIXED.DAT``, and for the map
the Avatar was on in its ``ITEMCACH.DAT``, which holds all of that map. A new game starts from
the save the game brings, ``SAVEGAME/U8SAVE.000``.

The ground is stamped from globs, many things at a time; neither those nor what they bring is
listed. What people carry is listed with them, not here.
"""

from __future__ import annotations

__all__ = ["PlacedReader", "list_placed", "map_reader"]

from collections import defaultdict
from pathlib import Path
from typing import Callable, Mapping, Optional, Union

from titan._archive_list import child, files, install_of
from titan._meta import Flavor, PlacedSetInfo
from titan._placed_list import map_sets, words
from titan.errors import InvalidDataError
from titan.placed import Thing
from titan.u8.egg_search import describe_u8_egg_trigger
from titan.u8.itemcach import U8CachedItem, U8ItemCache
from titan.u8.map_items import U8MapItem, U8MapItems
from titan.u8.map_list import list_maps
from titan.u8.save_state import U8SaveSnapshot
from titan.u8.shape_names import load_u8_shape_names
from titan.u8.typeflag import U8TypeFlags

Item = Union[U8MapItem, U8CachedItem]

_CONTAINER = 6
_GLOB = 3
_AMOUNTS = (2, 9)
"""Shape families whose quality is how many there are: quantities and reagents."""
_EGGS = (4, 7, 8)
_PEOPLE = 256
"""The save's items below this are people."""
_STAMPED = 0x82
"""The status of what a glob brought."""
_STATUS = {"disposable", "owned", "invisible", "flipped", "ethereal", "hanging"}
"""The status bits that say something of a thing, not of how the game handles it."""


def _egg(item: Item, frame: int, family: int) -> tuple[str, str, dict]:
    """What an egg is called, what it does in a few words, and all that's known of it."""
    found = describe_u8_egg_trigger(
        {
            "family": family,
            "frame": frame,
            "shape_flags_raw": 0,
            "archive_kind": "",
            "quality": item.quality,
            "npc_num": item.npc_num,
            "map_num_raw": item.map_num_raw,
            "world_x": None,
            "diagnostics": [],
        }
    )
    assert found is not None
    kind = found["trigger_kind"]
    name = f"{kind} egg"
    note = ""
    more: dict[str, object] = {}
    if kind == "usecode":
        number = found["usecode_class"]
        note = found["usecode_name"] or f"class {number}"
        more = {"usecode_class": number, "usecode_name": found["usecode_name"]}
    elif kind == "teleport":
        note = f"to {found['destination_id']} on map {found['destination_map']}"
        more = {
            "to_map": found["destination_map"],
            "to_destination": found["destination_id"],
        }
    elif kind == "destination":
        name = "teleport destination"
        note = f"number {found['destination_id']}"
        more = {"destination": found["destination_id"]}
    elif kind == "monster":
        monster = found["monster_shape_name"] or f"#{found['monster_shape']}"
        count, chance = found["monster_count"], found["probability_percent"]
        note = f"up to {count} {monster}" if count > 1 else monster
        if chance is not None and chance < 100:
            note += f", {chance}% of the time"
        more = {
            "monster": found["monster_shape"],
            "monster_count": count,
            "chance_percent": chance,
            "activity": found["monster_activity"],
        }
    else:
        name = "teleport egg"
    return (
        name,
        note,
        words(
            type=kind.replace("_", " "),
            **more,
            reach_x=found["range_x_units"],
            reach_y=found["range_y_units"],
        ),
    )


class PlacedReader:
    """Makes things of the items of FIXED.DAT, NONFIXED.DAT or ITEMCACH.DAT."""

    def __init__(self, shapes: list[U8TypeFlags.ShapeEntry]) -> None:
        self.shapes = shapes
        self.names: Mapping[int, str] = load_u8_shape_names()

    @classmethod
    def of(cls, typeflag: Path) -> PlacedReader:
        return cls(U8TypeFlags.from_file(str(typeflag)))

    def family(self, item: Item) -> int:
        return self.shapes[item.shape].family if item.shape < len(self.shapes) else -1

    def thing(self, item: Item, inside: Mapping[int, list[Item]], top: bool) -> Thing:
        """*item* with what's in it. *inside* goes by the number of what holds them."""
        if isinstance(item, U8CachedItem):
            number, frame = item.item_id, item.frame_low
        else:
            number, frame = item.record_index, item.frame
        family = self.family(item)
        name = self.names.get(item.shape, "")
        role = "container" if family == _CONTAINER else ""
        if family in _EGGS:
            role = "egg"
            name, note, details = _egg(item, frame, family)
        else:
            amount = item.quality if family in _AMOUNTS else 0
            note = f"{amount:,}" if amount > 1 else ""
            details = words(
                amount=amount or None,
                quality=None if amount or role else item.quality or None,
            )
        status = _STATUS.intersection(item.status_names())
        return Thing(
            item.shape,
            name,
            (item.x, item.y, item.z) if top else None,
            frame,
            role=role,  # type: ignore[arg-type]
            note=note,
            details={
                **details,
                **words(**{bit: True for bit in sorted(status)}),
                **words(fixed=getattr(item, "archive_kind", "") == "fixed"),
            },
            contents=tuple(
                self.thing(i, inside, False) for i in inside.get(number, ())
            ),
            picture=(item.shape, frame),
        )

    def stored(self, items: tuple[U8MapItem, ...]) -> list[Thing]:
        """The things of a map of FIXED.DAT or NONFIXED.DAT."""
        inside: dict[int, list[Item]] = defaultdict(list)
        tops = []
        for item in items:
            if self.family(item) == _GLOB:
                continue
            if item.is_world_object:
                tops.append(item)
            elif item.parent_record_index is not None:
                inside[item.parent_record_index].append(item)
        return [self.thing(item, inside, True) for item in tops]

    def live(self, cache: U8ItemCache) -> list[Thing]:
        """The things of the map the Avatar is on."""
        inside: dict[int, list[Item]] = defaultdict(list)
        tops = []
        for item in cache.iter_items():
            if (
                item.item_id < _PEOPLE
                or not item.shape
                or item.status & _STAMPED == _STAMPED
                or self.family(item) == _GLOB
            ):
                continue
            if item.container_id is not None:
                inside[item.container_id].append(item)
            elif item.location_kind == "world_stored":
                tops.append(item)
        return [self.thing(item, inside, True) for item in tops]


def map_reader(
    fixed: Path, typeflag: Path, save: Optional[Path]
) -> Callable[[int], list[Thing]]:
    """Reads what is on a map by its number, as in *save* or only what never changes."""
    reader = PlacedReader.of(typeflag)
    snapshot = U8SaveSnapshot.from_path(save) if save is not None else None
    if snapshot is not None:
        for name in ("NONFIXED.DAT", "ITEMCACH.DAT"):
            if name in snapshot.decode_errors:
                raise InvalidDataError(snapshot.decode_errors[name])
    stays = U8MapItems.from_file(fixed, kind="fixed")

    def read(number: int) -> list[Thing]:
        cache = snapshot.item_cache if snapshot is not None else None
        if cache is not None and cache.metadata.map_in == number:
            return reader.live(cache)
        found = reader.stored(stays.get_map(number))
        if snapshot is not None:
            if snapshot.nonfixed is None:
                raise InvalidDataError(f"{save}: no NONFIXED.DAT in it")
            found += reader.stored(snapshot.nonfixed.get_map(number))
        return found

    return read


def list_placed(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    """Every map of the flavor."""
    install = install_of(flavor, config)
    fixed = install.resources.get("fixed") if install else None
    typeflag = files(fixed.parent if fixed else None, "TYPEFLAG.DAT")
    if fixed is None or not fixed.is_file() or not typeflag:
        return []
    note = ""
    if save is None:
        start = files(child(fixed.parent.parent, "SAVEGAME"), "U8SAVE.000")
        save = start[0] if start else None
        note = "New game" if start else "Only what never changes: no U8SAVE.000"
    found: list[PlacedSetInfo] = []
    for info in list_maps(flavor, config):
        found += map_sets(
            info.key,
            info.title,
            save or fixed,
            lambda number=int(info.key): map_reader(fixed, typeflag[0], save)(number),
            fixed.name if save else "",
            note,
            units="world units",
            pictures="objects",
            saves=True,
        )
    return found
