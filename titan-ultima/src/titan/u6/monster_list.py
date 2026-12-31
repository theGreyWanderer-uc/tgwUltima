"""The kinds of creatures of a game with Ultima VI's engine: the ``monsters`` of
:mod:`titan.u6.people_list` and of the modules like it of Martian Dreams and Savage Empire.

How strong they are and what they may have with them is in ``GAME.EXE`` (:mod:`titan.u6.monsters`);
where they stand and which eggs bring them, in the files of a new game. People are among them,
as the program has them all in one table. What people ride and the stocks they sit in are too, but
are left out here.
"""

from __future__ import annotations

__all__ = ["U6_MONSTERS", "EngineMonsters", "monster_things"]

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Collection, Iterator, Mapping, Optional, Sequence

from titan._dos_program import program_image
from titan._meta import MapInfo
from titan._placed_list import words
from titan.placed import Thing
from titan.u6.actor import U6Actor
from titan.u6.animation_list import CREATURES, Gait
from titan.u6.look import U6ObjectNames
from titan.u6.monsters import (
    U6_TABLES,
    MonsterKind,
    MonsterTables,
    read_monsters,
)
from titan.u6.object import EGG_OBJ_N, U6WorldObjects, read_basetile
from titan.u6.picture_list import object_frame_bytes, object_frame_finder
from titan.u6.spells import spell_names

_SOUTH = 2
"""Creatures have frames for each side, north first and on clockwise."""
_CERTAIN = 255
"""That much damage is always the same, and no armour helps."""


@dataclass(frozen=True)
class EngineMonsters:
    """What differs between the games."""

    tables: MonsterTables
    traits: Callable[[MonsterKind, Mapping[int, str]], Mapping[str, object]]
    """What is special about a kind, given the names of the spells."""
    experience: Callable[[MonsterKind], Optional[int]]
    """What killing one is worth; ``None`` if nobody gets anything for it."""
    gaits: Mapping[int, tuple[Gait, ...]]
    immortal: Collection[int]
    """Those that no blow kills, by their objects."""
    egg: int
    hatches: Callable[[int], bool] = lambda quality: True
    """Whether an egg of some quality ever brings anything."""
    left_out: Collection[int] = ()
    names: Mapping[str, str] = field(default_factory=dict)
    """What to call those whose own name says nothing in a list."""
    always_has: Mapping[int, tuple[tuple[int, int], ...]] = field(default_factory=dict)
    """What a creature always has with it, by its object: other objects, and how many."""


def monster_things(
    program: Path,
    game: EngineMonsters,
    names: U6ObjectNames,
    maps: Sequence[MapInfo],
    world: U6WorldObjects,
    actors: Sequence[U6Actor],
) -> Iterator[tuple[int, Thing]]:
    """Each kind with its number in the program. *world* and *actors* are a new game's."""
    image = program_image(program.read_bytes())
    spells = spell_names(image)
    basetile = read_basetile(program.parent / "BASETILE")
    frames = object_frame_bytes(program.parent)
    find = object_frame_finder(program.parent)
    there, brought, where = _places(game, world, actors)
    titles = [info.title for info in maps]

    def name_of(number: int, frame: int = 0) -> str:
        entry = names.get_entry(basetile[number] + frame)
        name = entry.singular() if entry else ""
        return game.names.get(name, name)

    for monster in read_monsters(image, game.tables):
        kind = monster.obj_n
        if kind in game.left_out:
            continue
        seen = frames.get(kind) or [0]
        gait = game.gaits.get(kind)
        side = _SOUTH * gait[0].stride if gait else 0
        frame = seen[side if side < len(seen) else 0]
        blow = f"{monster.damage}"
        if 1 < monster.damage < _CERTAIN:
            blow = f"1 to {monster.damage}"
        immortal = kind in game.immortal
        yield (
            monster.number,
            Thing(
                kind,
                name_of(kind),
                frame=frame,
                role="monster",
                note=f"{monster.alignment}, health {monster.health}, damage {blow}",
                details=words(
                    alignment=monster.alignment,
                    health=monster.health,
                    damage=blow,
                    strength=monster.strength,
                    dexterity=monster.dexterity,
                    intelligence=monster.intelligence,
                    **game.traits(monster, spells),
                    cannot_die=immortal,
                    experience=None if immortal else game.experience(monster),
                    standing_there=there[kind] or None,
                    brought_by=brought[kind] or None,
                    maps=[t for n, t in enumerate(titles) if n in where.get(kind, ())],
                ),
                contents=(
                    *(
                        Thing(
                            obj_n,
                            name_of(obj_n),
                            frame=0,
                            note="always" if amount == 1 else f"always {amount}",
                            details=words(amount=amount if amount > 1 else None),
                            picture=find(obj_n, 0),
                        )
                        for obj_n, amount in game.always_has.get(kind, ())
                    ),
                    *_belongings(monster, name_of, find),
                ),
                picture=find(kind, frame),
            ),
        )


def _places(
    game: EngineMonsters, world: U6WorldObjects, actors: Sequence[U6Actor]
) -> tuple[Counter[int], Counter[int], dict[int, set[int]]]:
    """By their objects: how many stand somewhere, how many eggs bring some, and on which
    maps."""
    there: Counter[int] = Counter()
    brought: Counter[int] = Counter()
    where: dict[int, set[int]] = {}
    # The first is what the party rides or sails in.
    for actor in actors[1:]:
        if actor.is_active:
            there[actor.obj_n] += 1
            where.setdefault(actor.obj_n, set()).add(actor.z)
    levels = [world.iter_surface(), *map(world.iter_dungeon, range(5))]
    for level, objects in enumerate(levels):
        for obj in objects:
            if obj.obj_n != game.egg or not game.hatches(obj.quality):
                continue
            for kind in {inner.obj_n for inner in obj.contains}:
                brought[kind] += 1
                where.setdefault(kind, set()).add(level)
    return there, brought, where


# -- what they have with them ---------------------------------------------------------------

_BOW, _CROSSBOW, _TRIPLE_CROSSBOW, _MAGIC_BOW = 0x29, 0x2A, 0x32, 0x36
_ARROW, _BOLT = 0x37, 0x38
_SHOTS = {_BOW: _ARROW, _MAGIC_BOW: _ARROW, _CROSSBOW: _BOLT, _TRIPLE_CROSSBOW: _BOLT}
_THROWN = (0x24, 0x25, 0x26)
"""Spears, throwing axes and daggers."""
_GOLD, _TORCH, _GEM, _POTION, _CHEST = 0x58, 0x5A, 0x4D, 0x113, 0x62
_FOOD = (0x81, 0x85, 0x80)
_POUCH = 0x3A
"""Stands for a few things people have in their pockets."""
_WITHOUT_GOLD = 0x13
"""The kind whose pockets have none: the winged gargoyle."""
_WITHOUT_TRAP = 0x00
_CLOSED = 1


def _belongings(
    monster: MonsterKind,
    name_of: Callable[..., str],
    find: Callable[[int, int], Optional[tuple[int, int]]],
) -> Iterator[Thing]:
    """What a creature may have when it comes, as the program hands it out."""

    def has(
        number: int,
        percent: float,
        amount: str = "",
        *,
        one_of: int = 1,
        name: str = "",
        frame: int = 0,
        contents: tuple[Thing, ...] = (),
        **details: object,
    ) -> Thing:
        percent = round(percent / one_of, 1)
        said = [
            amount,
            f"one of {one_of}" if one_of > 1 else "",
            f"{percent:g}% of the time",
        ]
        return Thing(
            number,
            name or name_of(number, frame),
            frame=frame,
            note=", ".join(filter(None, said)),
            details=words(chance_percent=percent, amount=amount, **details),
            contents=contents,
            picture=find(number, frame),
        )

    def food(percent: float) -> list[Thing]:
        return [has(n, percent, "1 to 10", one_of=len(_FOOD)) for n in _FOOD]

    def chances(numbers: tuple[int, ...]) -> Iterator[tuple[int, float]]:
        return ((number, 100 / 2**n) for n, number in enumerate(numbers, 1))

    for number, percent in chances(monster.weapons):
        yield has(number, percent, "6 to 12" if number in _THROWN else "")
        if number in _SHOTS:
            comes_with = name_of(number)
            yield has(_SHOTS[number], percent, "12 to 24", comes_with=comes_with)
    for number, percent in chances(monster.armours):
        yield has(number, percent)
    for number, percent in chances(monster.treasures):
        if number == _CHEST:
            yield has(
                number,
                percent,
                frame=_CLOSED,
                trapped_percent=None if monster.number == _WITHOUT_TRAP else 50,
                contents=(
                    has(_GOLD, 75, "1 to 100"),
                    *food(75),
                    has(_TORCH, 25, "1 to 6"),
                    has(_GEM, 100 / 11, "1 to 4"),
                ),
            )
        elif number == _POUCH:
            if monster.number != _WITHOUT_GOLD:
                yield has(_GOLD, percent * 0.75, "1 to 100")
            yield from food(percent * 0.25)
            # Their names differ only by the colour: "blue potion".
            potion = name_of(_POTION).rpartition(" ")[2]
            yield has(_POTION, percent * 0.25, name=potion)
        else:
            yield has(number, percent, "2 to 60" if number == _GOLD else "")


# -- Ultima VI -----------------------------------------------------------------------------

_IMMUNE = {0x01: "sleep", 0x02: "death and fear", 0x04: "poison", 0x08: "fire"}
_BURNS, _BY_STRENGTH, _POISONS, _UNDEAD = 0x10, 0x20, 0x40, 0x80
_FLIES, _SWIMS, _THROUGH_WALLS, _HUMAN = 0x100, 0x200, 0x400, 0x4000
_VANISHES, _TELEPORTS = 0x80, 0x81
"""Spells that only creatures have, without a name."""
_SLUG, _CORPSER, _GAZER, _GREMLIN, _SLIME = 0x00, 0x08, 0x15, 0x17, 0x30
_DOES = {
    _SLUG: "dissolves armour and weapons",
    _CORPSER: "drags whoever it hits underground",
    _GAZER: "turns into insects when killed",
    _GREMLIN: "steals food",
    _SLIME: "divides when wounded",
}
_NOT_CREATURES = (0x19C, 0x19E, 0x19F, 0x1A7, 0x107)
"""The ship, the skiff, the raft, the balloon and the stocks."""
_LORD_BRITISH = 0x199


def _traits(monster: MonsterKind, spells: Mapping[int, str]) -> dict[str, object]:
    flags = monster.flags
    return {
        "human": bool(flags & _HUMAN),
        "undead": bool(flags & _UNDEAD),
        "flies": bool(flags & _FLIES),
        "swims": bool(flags & _SWIMS),
        "walks_through_walls": bool(flags & _THROUGH_WALLS),
        "hits_by": "strength" if flags & _BY_STRENGTH else "dexterity",
        "poisons": "one blow in four" if flags & _POISONS else None,
        "special": _DOES.get(monster.number),
        "casts": [spells.get(n, f"{n:02X}") for n in monster.spells if n < _VANISHES],
        "turns_invisible": _VANISHES in monster.spells,
        "teleports": _TELEPORTS in monster.spells,
        "immune_to": [name for bit, name in _IMMUNE.items() if flags & bit],
        "vulnerable_to": "fire" if flags & _BURNS else None,
        "takes_half_damage": "but from glass swords, triple crossbows and magic bows"
        if flags & _UNDEAD
        else None,
    }


def _experience(monster: MonsterKind) -> int:
    strengths = monster.strength + monster.dexterity + monster.intelligence
    return (strengths + monster.armour + monster.damage + monster.health) // 4


U6_MONSTERS = EngineMonsters(
    U6_TABLES,
    _traits,
    _experience,
    CREATURES,
    immortal=(_LORD_BRITISH,),
    egg=EGG_OBJ_N,
    left_out=_NOT_CREATURES,
)
