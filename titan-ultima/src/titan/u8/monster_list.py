"""Ultima VIII's kinds of creatures, for :mod:`titan.u8.people_list`.

How strong they are is in ``U8.EXE`` (:mod:`titan.u8.monsters`). What they leave behind is in
that program too, but in what it does, not in a table, so it's written down here; so is what
only one kind can do. Both are from the public project ``Ultima8_DecompPort``: facts only, no
code or text.

People the game has only one of are among them, as they hit by the same table; their health is
their own (``npcset-list``). Kinds without a picture are left out, and so is the Avatar's: its
numbers are for a changeling that looks like the Avatar.
"""

from __future__ import annotations

__all__ = ["monster_things"]

from collections import Counter, defaultdict
from pathlib import Path
from typing import Collection, Iterable, Iterator, Mapping, Optional

from titan._meta import MapInfo
from titan._placed_list import words
from titan.placed import Thing
from titan.u8.anim import DIRECTION_NAMES, U8AnimData
from titan.u8.monsters import U8MonsterKind, read_monsters

_AVATAR, _GHOST, _SKELETON, _DAEMON, _SORCERER = 1, 411, 119, 96, 200
_UNNAMED = {_SORCERER: "sorcerer", 377: "whirlwind", 808: "red eyes"}
"""Those the game has no name for, by who or what they are."""
_CAN = {
    _GHOST: "calls ghouls and ghost heads",
    _SKELETON: "gets up again after 2 to 25 seconds, unless fire killed it",
    357: "takes the Avatar's looks",
    413: "explodes next to the Avatar",
    509: "goes for children too",
}
_SIDES = {
    1: "townspeople",
    2: "the Avatar",
    4: "monsters (side 4)",
    8: "monsters (side 8)",
}
_BLADE, _FIRE, _UNDEAD, _MAGIC, _SLAYER, _PIERCING = 2, 8, 0x10, 0x20, 0x40, 0x80
_BLOWS = {
    1: "plain blows",
    _BLADE: "cuts",
    4: "blunt blows",
    _FIRE: "fire",
    _MAGIC: "magic",
    _PIERCING: "piercing blows",
}
_HARM = {_BLADE: "blades", _FIRE: "fire"}
_STAND, _TO_VIEWER = 2, DIRECTION_NAMES.index("SE")
_PLACEHOLDER = (1, 1)
"""The health in the records of people the game has only one of."""


def monster_things(
    program: Path,
    names: Mapping[int, str],
    classes: Mapping[int, str],
    drawn: Optional[Collection[int]],
    moves: Optional[Path],
    people: Iterable[Thing],
    eggs: Iterable[tuple[int, Thing]],
    maps: Mapping[int, MapInfo],
) -> Iterator[tuple[int, Thing]]:
    """Each kind with the number of its shape. *names* are what the game calls things,
    *classes* its usecode, *drawn* the shapes with a picture if that is known, *moves* the file
    that says how they stand; *people* and *eggs* (each with its map) are a new game's."""
    there: dict[int, list[Thing]] = defaultdict(list)
    where: dict[int, set[int]] = defaultdict(set)
    by_key = {info.key: number for number, info in maps.items()}
    for person in people:
        if person.map:
            there[person.kind].append(person)
            where[person.kind].add(by_key[person.map])
    brought: Counter[int] = Counter()
    for number, egg in eggs:
        kind = egg.details.get("monster")
        if isinstance(kind, int):
            brought[kind] += 1
            where[kind].add(number)
    table = U8AnimData.from_file(moves) if moves else None

    def looks(shape: int) -> int:
        """The frame in which it stands and looks out of the picture."""
        stands = table.get_action(shape, _STAND) if table else None
        steps = stands.directions[_TO_VIEWER] if stands else ()
        return steps[0].frame if steps else 0

    for monster in sorted(read_monsters(program.read_bytes()), key=lambda m: m.shape):
        shape = monster.shape
        if shape == _AVATAR or drawn is not None and shape not in drawn:
            continue
        own = monster.health == _PLACEHOLDER
        alone = there[shape][0].name if own and len(there[shape]) == 1 else ""
        name = names.get(shape) or _UNNAMED.get(shape) or alone
        health = "" if own else _between(*monster.health)
        damage = _between(*monster.damage)
        frame = looks(shape)
        yield (
            shape,
            Thing(
                shape,
                name or classes.get(shape, ""),
                frame=frame,
                role="monster",
                note=", ".join(
                    filter(
                        None, (f"health {health}" if health else "", f"damage {damage}")
                    )
                ),
                details=words(
                    usecode_class=classes.get(shape),
                    health=health,
                    damage=damage,
                    armour=monster.armour or None,
                    dexterity="" if own else _between(*monster.dexterity),
                    **_traits(monster),
                    standing_there=len(there[shape]) or None,
                    brought_by=brought[shape] or None,
                    maps=[maps[n].title for n in sorted(where[shape]) if n in maps],
                ),
                contents=tuple(_remains(monster, names)),
                picture=(shape, frame),
            ),
        )


def _between(least: int, most: int) -> str:
    return f"{least} to {most}" if least < most else f"{least}"


def _traits(monster: U8MonsterKind) -> dict[str, object]:
    stands = monster.withstands
    harmless = [name for bit, name in _HARM.items() if stands & bit]
    if stands & _MAGIC:
        harmless = ["everything but magic"]
    if stands & _SLAYER:
        harmless.append("the Slayer's killing blow")
    whole = [name for bit, name in _HARM.items() if not stands & bit]
    undead = bool(stands & _UNDEAD)
    return {
        "side": _SIDES.get(monster.alignment & 15),
        "in_a_fight_against": [
            name for bit, name in _SIDES.items() if monster.alignment >> 4 & bit
        ],
        "undead": undead,
        "hits_with": [n for bit, n in _BLOWS.items() if monster.hits_with & bit]
        if monster.damage[1]
        else None,
        "special": _CAN.get(monster.shape),
        "wanders_in_a_fight": monster.wanders,
        "immune_to": harmless,
        "takes_half_damage": "but from " + ", ".join([*whole, "falls and lava"])
        if stands & _PIERCING
        else None,
        "hard_to_interrupt": bool(stands & _PIERCING),
        "not_fooled_by": "feigned death"
        if undead or monster.shape == _DAEMON
        else None,
    }


# -- what they leave behind -----------------------------------------------------------------

_COINS, _FIRE_GEM, _OIL, _WEAPONS, _RIBS, _POTIONS, _FOCI, _BONES = (
    1 << bit for bit in range(8)
)
_LEAVES = {
    _SKELETON: _COINS | _FIRE_GEM | _OIL | _WEAPONS | _POTIONS,
    83: _COINS | _FIRE_GEM | _OIL | _WEAPONS | _POTIONS,  # the troll
    214: _COINS | _FIRE_GEM,  # the golem
    357: _COINS | _FIRE_GEM | _OIL,  # the changeling
    574: _COINS | _FIRE_GEM | _OIL | _WEAPONS,  # the guard
    _GHOST: _COINS | _FIRE_GEM | _POTIONS,
    120: _RIBS,  # the torax
    _SORCERER: _FOCI | _POTIONS,
    269: _COINS | _POTIONS,  # the theurgist
    _DAEMON: _FIRE_GEM | _BONES,
}
_ARMS = ((540, 7), (541, 5), (542, 3), (420, 2), (419, 1), (418, 15), (417, 9))
"""Weapons with their chances in percent, one after the other. Whenever there is one, the
rest are left out half of the time."""
_REAGENT, _FOCUS = 398, 397
_SPELLS = (
    "ignite, extinguish, flash, flame bolt, endure heat, fire shield, armor of flames"
)
_RODS = (
    ("wand", 0, 32, "3 to 6 times", ", ".join(_SPELLS.split(", ")[:4])),
    ("wand", 15, 48, "", ""),
    ("rod", 3, 12, "3 to 6 times", _SPELLS),
    ("rod", 16, 48, "", ""),
    ("talisman", 9, 2, "once or twice", "summon daemon, banish daemon"),
    ("talisman", 18, 18, "", ""),
    ("symbol", 12, 50, "once", "summon daemon, banish daemon"),
    ("symbol", 19, 50, "", ""),
)
"""What sorcerers cast with: name, frame, chance, how often, and one of which spells. Those
without a spell are used up."""


def _remains(monster: U8MonsterKind, names: Mapping[int, str]) -> Iterator[Thing]:
    """What the program puts on one that dies. The healthier the kind, the more."""
    leaves = _LEAVES.get(monster.shape, 0)
    wealth = monster.health[0]

    def left(
        shape: int, percent: Optional[float], amount: str = "", name: str = "", frame: int = 0,
        note: str = "", **details: object,
    ) -> Thing:  # fmt: skip
        often = ""
        if percent is not None:
            percent = round(percent, 1)
            often = "always" if percent == 100 else f"{percent:g}% of the time"
        return Thing(
            shape,
            name or names.get(shape, ""),
            frame=frame,
            note=", ".join(filter(None, (amount, note, often))),
            details=words(chance_percent=percent, amount=amount, **details),
            picture=(shape, frame),
        )

    if leaves & _COINS:
        least = wealth // 5
        yield left(143, 50, _between(least, least + wealth // 4))
    if leaves & _FIRE_GEM:
        yield left(592, 100 / 3, _between(1, min(3, wealth // 25 + 2)))
    if leaves & _OIL:
        most = wealth // 10 + 1  # any number up to it, or none
        yield left(579, 100 / 3 * most / (most + 1), _between(1, most))
    if leaves & _WEAPONS:
        still = 1.0
        for shape, percent in _ARMS:
            yield left(shape, still * percent)
            still *= 1 - percent / 200
    if leaves & _RIBS:
        yield left(537, 100, name="Torax ribs", frame=2)
    if leaves & _BONES:
        yield left(_REAGENT, 80, name="daemon bone", frame=18)
        yield left(_REAGENT, 70, name="daemon bone", frame=19)
        yield left(_REAGENT, 75, "1 to 2", "daemon bone", 20)
    if leaves & _FOCI:
        yield left(_REAGENT, 100 * 8 / 9, "1 to 8", "ash, pumice, obsidian or iron")
        yield left(_REAGENT, 80, "1 to 4", "brimstone or daemon bone", 14)
        for name, frame, percent, casts, spells in _RODS:
            yield left(
                _FOCUS,
                percent,
                name=name,
                frame=frame,
                note=f"casts {casts}" if casts else "used up",
                one_of=spells,
            )
    if leaves & _POTIONS:
        yield left(766, 50)
    if monster.shape == _GHOST:
        yield left(821, None, note="on map 54 only")
