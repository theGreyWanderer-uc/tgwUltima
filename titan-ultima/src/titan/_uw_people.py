"""Who is on the levels of the two Ultima Underworld games, and their kinds of creatures.

People and animals are objects of a level like others. Those with a number of their own have a
name, a portrait and a conversation; the rest are just one of their kind. What all of a kind
have in common is in ``OBJECTS.DAT``. Neither game has schedules: people have a goal, and stay
about their place.
"""

from __future__ import annotations

__all__ = ["creature_names", "uw_people"]

from dataclasses import replace
from pathlib import Path
from typing import Callable, Iterator, Optional, Sequence

from titan._archive_list import files
from titan._meta import MapInfo, PlacedSetInfo
from titan._placed_list import people_set, words
from titan._uw_pictures import object_names
from titan._uw_placed import uw_creatures
from titan.placed import Thing
from titan.uw2.object_data import FIRST_FOOD_ITEM, UW2Creature, UW2CreatureTable
from titan.uw2.strings import GameStrings, clean_display_name

_SLOTS = 1000
"""A creature's number is its level times this, and its slot there."""
_RACE_NAMES, _FIRST_RACE = 1, 370
"""The block and string of the game's texts from which kinds of creatures are named, with an
article: ``"a goblin"``."""
_CHANCES = 16
_WHOLE_SETS = ("creatures", "Creatures")


def _portraits(data: Path) -> int:
    """How many portraits of people there are."""
    for path in files(data, "CHARHEAD.GR"):
        with open(path, "rb") as file:
            return int.from_bytes(file.read(3)[1:], "little")
    return 0


def _people(
    data: Path,
    levels: Sequence[tuple[MapInfo, Callable[[], Optional[bytes]]]],
    level_title: Callable[[int], str],
    named: bool,
) -> Iterator[tuple[int, Thing]]:
    """Those with a number of their own (*named*), or the others."""
    portraits = _portraits(data)
    races = _races(data)
    there = [(info, block()) for info, block in levels]
    read = [(info, block) for info, block in there if block]
    found = uw_creatures(data, [block for _, block in read], level_title)
    for (info, _), creatures in zip(read, found):
        level = int(info.key.partition(":")[2] or info.key)
        for slot, thing in sorted(creatures, key=lambda one: one[0]):
            person = int(thing.details.get("person_number", 0))
            if bool(person) != named:
                continue
            details = {k: v for k, v in thing.details.items() if k != "person"}
            looks = thing.name or races.get(thing.kind, "")
            yield (
                level * _SLOTS + slot,
                replace(
                    thing,
                    name=thing.note or looks,
                    note=looks if thing.note else "",
                    role="person",
                    details={"map": info.title, **details},
                    portrait=(person - 1, 0) if 0 < person <= portraits else None,
                    map=info.key,
                ),
            )


def _texts(data: Path) -> Optional[GameStrings]:
    return next(map(GameStrings.from_file, files(data, "STRINGS.PAK")), None)


def _race(creature: UW2Creature, texts: Optional[GameStrings]) -> str:
    if texts is None:
        return ""
    said = texts.get(_RACE_NAMES, _FIRST_RACE + creature.race)
    return clean_display_name(said, title_case=False)


def _races(data: Path) -> dict[int, str]:
    """What the kinds of creatures are, some of which have no name as an object."""
    texts = _texts(data)
    return {
        creature.item_id: _race(creature, texts)
        for path in files(data, "OBJECTS.DAT")
        for creature in UW2CreatureTable.from_file(path).records
    }


def creature_names(data: Path) -> dict[int, str]:
    """What the kinds of creatures are called, by their numbers as objects."""
    texts = _texts(data)
    names = object_names(texts) if texts else {}
    return {kind: names.get(kind) or race for kind, race in _races(data).items()}


def _monsters(data: Path, table: Path) -> Iterator[tuple[int, Thing]]:
    texts = _texts(data)
    names = object_names(texts) if texts else {}

    def item(number: int, chance: int = 0) -> Thing:
        percent = round(100 * chance / _CHANCES)
        return Thing(
            number,
            names.get(number) or ("food" if number == FIRST_FOOD_ITEM else ""),
            note=f"{percent}% of the time" if chance else "always",
            details=words(chance_percent=percent if chance else 100),
            picture=(number, 0),
        )

    for creature in UW2CreatureTable.from_file(table).records:
        if not creature.vitality:
            continue
        attacks = [
            f"{attack.damage} damage, skill {attack.skill}, {attack.percent}%"
            for attack in creature.attacks
        ]
        yield (
            creature.item_id,
            Thing(
                creature.item_id,
                names.get(creature.item_id, "") or _race(creature, texts),
                role="monster",
                note=f"health {creature.vitality}, armour {creature.armour}",
                details=words(
                    race=_race(creature, texts),
                    health=creature.vitality,
                    armour=creature.armour,
                    armour_elsewhere=creature.armour_parts,
                    strength=creature.strength or None,
                    dexterity=creature.dexterity,
                    intelligence=creature.intelligence,
                    speed=creature.speed,
                    swims=creature.swims,
                    flies=creature.flies,
                    attacks="; ".join(attacks),
                    poison=creature.poison or None,
                    treasure_percent=round(100 * creature.treasure_chance / _CHANCES)
                    or None,
                    experience=creature.experience,
                ),
                contents=(
                    *map(item, creature.carries),
                    *(item(number, chance) for number, chance in creature.may_carry),
                ),
                picture=(creature.item_id, 0),
            ),
        )


def uw_people(
    data: Path,
    path: Path,
    levels: Sequence[tuple[MapInfo, Callable[[], Optional[bytes]]]],
    level_title: Callable[[int], str],
) -> list[PlacedSetInfo]:
    """The people, the other creatures, and the kinds of creatures. *path* is the file with
    the *levels*, which come with what reads them."""
    key, title = _WHOLE_SETS
    found = [
        people_set(
            "npcs",
            path,
            lambda: _people(data, levels, level_title, True),
            pictures="objects",
            portraits="portraits" if files(data, "CHARHEAD.GR") else "",
        ),
        people_set(
            "npcs",
            path,
            lambda: _people(data, levels, level_title, False),
            key=key,
            title=title,
            pictures="objects",
        ),
    ]
    for table in files(data, "OBJECTS.DAT"):
        found.append(
            people_set(
                "monsters",
                table,
                lambda table=table: _monsters(data, table),
                pictures="objects",
            )
        )
    return found
