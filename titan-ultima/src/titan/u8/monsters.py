"""The kinds of creatures in the program of Ultima VIII: how strong each is, whom it fights,
and what hurts it.

No other file has this. In ``U8.EXE`` there is a list of the creatures' shapes and right behind
it a record for each, which the three languages' programs of the last version have alike. Titan
finds them by how the list begins. Where they are and what the numbers mean is from the public
project ``Ultima8_DecompPort``; no code or text is from there, and the numbers are read from the
player's own file.

Example::

    from titan.u8.monsters import read_monsters

    for monster in read_monsters(Path("C:/ULTIMA8/ENGLISH/U8.EXE").read_bytes()):
        print(monster.shape, monster.health, monster.damage)
"""

from __future__ import annotations

__all__ = ["U8MonsterKind", "read_monsters"]

import struct
from dataclasses import dataclass

from titan.errors import InvalidDataError

_FIRST = (142, 411, 119, 120, 83, 96, 214, 509, 413, 357, 574, 807, 806, 707, 76, 861)
"""The shapes of the first kinds. Another list begins with the same, but for the last."""
_COUNT = 31
_RECORD = struct.Struct("<9B2H")


@dataclass(frozen=True)
class U8MonsterKind:
    """One kind of creature. One that comes has a health and a dexterity between the two of
    each, and so does the damage of every blow."""

    shape: int
    health: tuple[int, int]
    dexterity: tuple[int, int]
    damage: tuple[int, int]
    armour: int
    alignment: int
    """Its side in the lower four bits, those it fights in the upper: 1 people, 2 the Avatar,
    4 and 8 monsters."""
    wanders: bool
    """Whether it walks about in the middle of a fight, one time in ten."""
    hits_with: int
    """Bits: 1 plain, 2 blades, 4 blunt, 8 fire, 0x10 against undead, 0x20 magic, 0x40 the
    Slayer's, 0x80 piercing, 0x100 falls, 0x200 whoever is near, not only in front of it."""
    withstands: int
    """The same bits. 0x10 says that it is undead."""


def read_monsters(program: bytes) -> list[U8MonsterKind]:
    """The kinds in the program, in its order."""
    start = program.find(struct.pack(f"<{len(_FIRST)}H", *_FIRST))
    if start < 0:
        raise InvalidDataError(
            "titan doesn't find the creatures in this program: it may be another version"
        )
    records = start + 2 * _COUNT + _RECORD.size  # the first is nobody's
    if len(program) < records + _COUNT * _RECORD.size:
        raise InvalidDataError("the program ends within its table of creatures")
    if any(program[records - _RECORD.size : records]):
        raise InvalidDataError("the table of creatures isn't where it should be")
    found = []
    for number, shape in enumerate(struct.unpack_from(f"<{_COUNT}H", program, start)):
        if not shape:
            continue
        low, high, *others = _RECORD.unpack_from(
            program, records + number * _RECORD.size
        )
        quick, quicker, least, most, armour, alignment, flags, deals, stands = others
        found.append(
            U8MonsterKind(
                shape,
                (low, high),
                (quick, quicker),
                (least, most),
                armour,
                alignment,
                bool(flags & 1),
                deals,
                stands,
            )
        )
    return found
