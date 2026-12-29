"""What is on the levels of the two Ultima Underworld games.

A level's objects are in 1,024 slots, linked in chains: each tile has the first of its objects,
each object the next one, and a second link to what is inside it, or to the trigger or trap it
sets off. What no chain reaches isn't in the level.
"""

from __future__ import annotations

__all__ = ["CREATURES", "uw_creatures", "uw_level"]

import struct
from collections import deque
from pathlib import Path
from typing import Callable, Iterable, Iterator, Optional

from titan._archive_list import files
from titan._placed_list import words
from titan._uw_pictures import CHARACTER_NAMES, object_names
from titan.errors import InvalidDataError
from titan.placed import Thing, contents_text
from titan.uw2.level import parse_free_lists, parse_objects
from titan.uw2.object_data import UW2CommonObjectTable
from titan.uw2.strings import GameStrings, clean_display_name

LEVEL_SIZE = 0x7C08
"""The least a level takes: its tiles, objects and lists."""
_TILES = 64
_STEPS = 8
"""How many places a tile has in each direction."""

CREATURES = range(0x40, 0x80)
"""The items that are people, animals and monsters."""
_LOCK, _SPELL = 0x10F, 0x120
"""What a link leads to that isn't inside a thing: its lock, and the magic it has."""
_TRAPS = range(0x180, 0x1A0)
_TRIGGERS = range(0x1A0, 0x1C0)
_TELEPORT, _CREATE, _DELETE = 0x181, 0x187, 0x18B
_FIRST_PERSON = 16
"""The game's texts have the names of people from this one on."""
_ATTITUDES = ("hostile", "upset", "mellow", "friendly")


def _is_egg(item: int) -> bool:
    return item in _TRAPS or item in _TRIGGERS


Spot = tuple[float, float, float]


class _Level:
    def __init__(
        self,
        block: bytes,
        names: Callable[[int], str],
        people: Callable[[int], str],
        holds: Callable[[int], bool],
        level_title: Callable[[int], str],
    ) -> None:
        if len(block) < LEVEL_SIZE:
            raise InvalidDataError(
                f"a level of {len(block)} bytes; it needs {LEVEL_SIZE}"
            )
        self.tiles = struct.unpack_from(f"<{_TILES * _TILES * 2}H", block)
        self.objects = parse_objects(block, [], parse_free_lists(block))
        self.names, self.people, self.holds = names, people, holds
        self.level_title = level_title
        self.found: set[int] = set()
        self.linked: deque[tuple[dict, Spot]] = deque()
        """Triggers and traps that only a link leads to, with the place of what has it."""
        self.setters: dict[int, str] = {}
        for obj in self.objects:
            if not obj["free"]:
                for slot in self.linked_eggs(obj):
                    self.setters.setdefault(slot, self.name(obj))

    def is_egg(self, slot: int) -> bool:
        return slot < len(self.objects) and _is_egg(self.objects[slot]["item_id"])

    def linked_eggs(self, obj: dict) -> list[int]:
        """The triggers and traps *obj* sets off: the one its link leads to, and for anything
        else than a trigger or trap also those after that one, or after its lock."""
        slot = obj["special_link"] or 0
        if _is_egg(obj["item_id"]):
            return [slot] if self.is_egg(slot) else []
        chain: list[int] = []
        while 0 < slot < len(self.objects) and slot not in chain:
            chain.append(slot)
            slot = self.objects[slot]["next"]
        return [slot for slot in chain if self.is_egg(slot)]

    def name(self, obj: dict) -> str:
        return self.names(obj["item_id"])

    def chain(self, slot: int) -> Iterator[dict]:
        """The objects of the chain from *slot* on, up to one that was found before."""
        while 0 < slot < len(self.objects) and slot not in self.found:
            self.found.add(slot)
            yield self.objects[slot]
            slot = self.objects[slot]["next"]

    def effect(self, obj: dict) -> str:
        """``"to 12, 40 on Level 3"``: what a trap is set to, in a few words."""
        if obj["item_id"] != _TELEPORT:
            return ""
        level = f" on {self.level_title(obj['zpos'])}" if obj["zpos"] else ""
        return f"to {obj['quality']}, {obj['owner']}{level}"

    def sets_off(self, slot: Optional[int]) -> str:
        """``"use trigger, then door trap"``: what is set off from *slot* on."""
        said = []
        seen: set[int] = set()
        while slot and slot not in seen and self.is_egg(slot):
            seen.add(slot)
            obj = self.objects[slot]
            said.append(f"{self.name(obj)} {self.effect(obj)}".strip())
            slot = obj["special_link"]
        return ", then ".join(said)

    def egg(self, obj: dict, contents: tuple[Thing, ...]) -> tuple[str, dict]:
        """What a trigger or trap does, and how it's set."""
        item, link = obj["item_id"], obj["special_link"] or 0
        then = self.sets_off(link)
        if item in _TRIGGERS:
            note = then
            details = {"target_x": obj["quality"], "target_y": obj["owner"]}
        else:
            note = self.effect(obj)
            if item == _CREATE and contents:
                note = f"brings {contents_text(contents)}"
            elif item == _DELETE and 0 < link < len(self.objects):
                note = f"takes away {self.name(self.objects[link])}"
            note = ", then ".join(filter(None, (note, then)))
            details = {"quality": obj["quality"], "owner": obj["owner"]}
        return note, {**details, "set_off_by": self.setters.get(obj["slot"])}

    def thing(self, obj: dict, spot: Spot, top: bool = True) -> Thing:
        item = obj["item_id"]
        inner = []
        locked = magic = False
        does = ""
        for other in self.chain(obj["special_link"] or 0):
            if _is_egg(other["item_id"]):
                self.linked.append((other, spot))
            elif other["item_id"] == _LOCK:
                locked = True
            elif other["item_id"] == _SPELL:
                magic = True
            else:
                inner.append(self.thing(other, spot, False))
        contents = tuple(inner)
        details: dict[str, object]
        role = ""
        if _is_egg(item):
            role = "egg"
            note, details = self.egg(obj, contents)
        else:
            role = "container" if self.holds(item) else ""
            does = "; ".join(dict.fromkeys(map(self.sets_off, self.linked_eggs(obj))))
            amount = obj["quantity_value"] or 0
            note = f"{amount}" if amount > 1 else "locked" if locked else ""
            details = {
                "amount": amount if amount > 1 else None,
                "quality": obj["quality"],
                "owner": obj["owner"] or None,
                "locked": locked,
                "enchanted": obj["enchanted"] or magic,
            }
            creature = obj["mobile_extra"] if item in CREATURES else None
            if creature:
                note = self.people(creature["npc_whoami"])
                details = {
                    "person": note,
                    "person_number": creature["npc_whoami"] or None,
                    "level": creature["npc_level"],
                    "health": creature["npc_hp"],
                    "attitude": _ATTITUDES[creature["attitude"]],
                    "met": creature["talked_to"],
                }
        return Thing(
            item,
            self.name(obj),
            spot if top else None,
            role=role,  # type: ignore[arg-type]
            note=note,
            does=does,
            details=words(**details, invisible=obj["hidden"]),
            contents=contents,
            picture=(item, 0),
        )

    def lying(self) -> Iterator[tuple[dict, Spot]]:
        """All that is on a tile, with its place."""
        for tile in range(_TILES * _TILES):
            for obj in self.chain(self.tiles[tile * 2 + 1] >> 6):
                x = tile % _TILES + obj["in_tile_x"] / _STEPS
                y = tile // _TILES + obj["in_tile_y"] / _STEPS
                yield obj, (x, y, float(obj["zpos"]))

    def creatures(self) -> list[tuple[int, Thing]]:
        lying = list(self.lying())
        return [
            (obj["slot"], self.thing(obj, spot))
            for obj, spot in lying
            if obj["item_id"] in CREATURES
        ]

    def things(self) -> list[Thing]:
        lying = list(self.lying())  # first, for links lead to some of it too
        things = [self.thing(obj, spot) for obj, spot in lying]
        while self.linked:
            obj, spot = self.linked.popleft()
            things.append(self.thing(obj, spot))
        return things


def uw_level(
    data: Path, block: bytes, level_title: Callable[[int], str]
) -> list[Thing]:
    """The things of the level *block*. *data* is the game's ``DATA`` folder, *level_title*
    names a level by its number, from 1."""
    return _reader(data, level_title)(block).things()


def uw_creatures(
    data: Path, blocks: Iterable[bytes], level_title: Callable[[int], str]
) -> list[list[tuple[int, Thing]]]:
    """Who is on each of the levels *blocks*, with the number of the slot they're in. What
    they carry is in them."""
    read = _reader(data, level_title)
    return [read(block).creatures() for block in blocks]


def _reader(data: Path, level_title: Callable[[int], str]) -> Callable[[bytes], _Level]:
    strings = next(iter(files(data, "STRINGS.PAK")), None)
    common = next(iter(files(data, "COMOBJ.DAT")), None)
    texts = GameStrings.from_file(strings) if strings else None
    names = object_names(texts) if texts else {}
    known = texts.blocks.get(CHARACTER_NAMES, []) if texts else []
    people = {
        number: clean_display_name(name, title_case=False)
        for number, name in enumerate(known[_FIRST_PERSON:])
    }
    table = UW2CommonObjectTable.from_file(common) if common else None

    def holds(item: int) -> bool:
        return (
            table is not None
            and item < len(table.records)
            and table.records[item].is_container
        )

    return lambda block: _Level(
        block,
        lambda item: names.get(item, ""),
        lambda number: people.get(number, "") if number else "",
        holds,
        level_title,
    )
