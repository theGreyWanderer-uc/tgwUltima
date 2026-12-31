"""The kinds of creatures in the programs with Ultima VI's engine: how strong each is
when it comes, whose side it's on, what is special about it, and what it may have with it.

No file but ``GAME.EXE`` has this. The tables stand one after the other there, first the
object number of each kind, and titan finds them by how that one begins. Where each table is
and what the flags mean is from the public projects ``u6-decompiled``, ``u6md-decompiled`` and
``u6se-decompiled``; no code or text is from there, and the numbers are read from the player's own file.

Example::

    from titan._dos_program import program_image
    from titan.u6.monsters import U6_TABLES, read_monsters

    image = program_image(Path("C:/Ultima/Ultima6/GAME.EXE").read_bytes())
    for monster in read_monsters(image, U6_TABLES):
        print(monster.number, monster.obj_n, monster.health)
"""

from __future__ import annotations

__all__ = ["U6_TABLES", "MonsterKind", "MonsterTables", "read_monsters"]

import struct
from dataclasses import dataclass
from typing import Optional

from titan.errors import InvalidDataError
from titan.u6.actor import ALIGNMENT_NAMES


@dataclass(frozen=True)
class MonsterTables:
    """Where the tables of a game are, counted from the first kind's object number."""

    first: tuple[int, ...]
    """The object numbers of the first kinds, which the tables are found by."""
    count: int
    strength: int
    dexterity: int
    intelligence: int
    armour: int
    damage: int
    health: int
    alignment: int
    flags: int
    """Two bytes for each kind; the others have one."""
    belongings: Optional[tuple[int, int]] = None
    """Where each kind's belongings are among them all (two bytes), and all of them."""


U6_TABLES = MonsterTables(
    first=(0x16C, 0x1AD, 0x1AB, 0x19A, 0x158, 0x180, 0x164, 0x17D),
    count=64,
    strength=0x82,
    dexterity=0xC2,
    intelligence=0x102,
    armour=0x142,
    damage=0x182,
    health=0x1C2,
    alignment=0x202,
    flags=0x242,
    belongings=(0x2C2, 0x342),
)


@dataclass(frozen=True)
class MonsterKind:
    """One kind of creature. Those that come have up to half more or less strength,
    dexterity, intelligence and health."""

    number: int
    obj_n: int
    strength: int
    dexterity: int
    intelligence: int
    armour: int
    """Protects from nothing: the program only reckons the experience with it."""
    damage: int
    """The most that one blow does without a weapon."""
    health: int
    alignment: str
    flags: int
    spells: tuple[int, ...] = ()
    """Numbers of :mod:`titan.u6.spells`, and two that only creatures have."""
    weapons: tuple[int, ...] = ()
    """Object numbers: the first comes half of the time, each next one half as often."""
    armours: tuple[int, ...] = ()
    treasures: tuple[int, ...] = ()


def read_monsters(image: bytes, tables: MonsterTables) -> list[MonsterKind]:
    """The kinds in the program *image* (:func:`titan._dos_program.program_image`)."""
    start = image.find(struct.pack(f"<{len(tables.first)}H", *tables.first))
    if start < 0:
        raise InvalidDataError(
            "titan doesn't find the creatures in this program: it may be another version"
        )
    count = tables.count

    def table(at: int, code: str = "B") -> tuple[int, ...]:
        try:
            return struct.unpack_from(f"<{count}{code}", image, start + at)
        except struct.error:
            raise InvalidDataError(
                "the program ends within its table of creatures"
            ) from None

    columns = [
        table(at)
        for at in (
            tables.strength,
            tables.dexterity,
            tables.intelligence,
            tables.armour,
            tables.damage,
            tables.health,
        )
    ]
    sides, flags = table(tables.alignment), table(tables.flags, "H")
    where = table(tables.belongings[0], "H") if tables.belongings else (0,) * count
    found = []
    for number, obj_n in enumerate(table(0, "H")):
        lists: list[tuple[int, ...]] = []
        if tables.belongings:
            lists = _lists(image, start + tables.belongings[1] + where[number])
        strength, dexterity, intelligence, armour, damage, health = (
            column[number] for column in columns
        )
        found.append(
            MonsterKind(
                number,
                obj_n,
                strength,
                dexterity,
                intelligence,
                armour,
                damage,
                health,
                ALIGNMENT_NAMES[(sides[number] >> 5 & 3) + 1],
                flags[number],
                *lists,
            )
        )
    return found


def _lists(image: bytes, at: int) -> list[tuple[int, ...]]:
    """Four lists of bytes, each up to a 0: spells, weapons, armour and treasures."""
    found = []
    for _ in range(4):
        end = image.find(b"\0", at)
        if end < 0:
            raise InvalidDataError("the program ends within what its creatures have")
        found.append(tuple(image[at:end]))
        at = end + 1
    return found
