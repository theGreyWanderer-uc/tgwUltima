"""What weapons and armour do in Ultima VIII.

No file but ``U8.EXE`` has this, and the three languages' programs of the last version have it
alike. The weapons are a table with their shapes, which titan finds it by. The armour's values
are lists without them, each closed by a mark, which titan finds by how long they are. Where they
are and what the numbers mean is from the public project ``Ultima8_DecompPort``; no code or text
is from there, and the numbers are read from the player's own file.

Example::

    from titan.u8.weapons import read_armour, read_weapons

    program = Path("C:/ULTIMA8/ENGLISH/U8.EXE").read_bytes()
    for weapon in read_weapons(program):
        print(weapon.shape, weapon.damage)
"""

from __future__ import annotations

__all__ = ["U8Weapon", "read_armour", "read_weapons"]

import re
import struct
from dataclasses import dataclass

from titan.errors import InvalidDataError

_WEAPONS = (540, 541, 542, 420, 419, 418, 417, 815, 822, 816, 821, 820, 819, 818, 817)
"""The shapes of the weapons, in the program's order."""
_RECORD = struct.Struct("<H6BH")
_ARMOUR = {
    539: 2,
    532: 2,
    531: 5,
    523: 3,
    530: 4,
    841: 1,
    64: 1,
    842: 1,
    844: 1,
    845: 1,
    843: 1,
    823: 13,
}
"""The shapes of armour and clothes in the program's order, and how many values each has."""
_LISTS = re.compile(
    b"".join(b"([\\0-\\x1f]{%d})\\x80" % count for count in _ARMOUR.values())
)


@dataclass(frozen=True)
class U8Weapon:
    """What the Avatar does with a weapon in hand."""

    shape: int
    damage: tuple[int, int]
    """The least and the most a blow does. A fifth of the Avatar's strength is added."""
    attack: int
    """How much dexterity it adds for hitting."""
    defence: int
    """How much dexterity it adds for not being hit."""
    protection: int
    hits_with: int
    """The bits of :attr:`titan.u8.monsters.U8MonsterKind.hits_with`."""


def read_weapons(program: bytes) -> list[U8Weapon]:
    """The weapons in the program, in its order."""
    size = _RECORD.size * len(_WEAPONS)
    first = struct.pack("<H", _WEAPONS[0])
    start = program.find(first)
    while 0 <= start <= len(program) - size:
        records = [*_RECORD.iter_unpack(program[start : start + size])]
        if tuple(record[0] for record in records) == _WEAPONS:
            return [
                U8Weapon(shape, (base, base + chance), attack, defence, armour, hits)
                for shape, _, chance, base, attack, defence, armour, hits in records
            ]
        start = program.find(first, start + 1)
    raise InvalidDataError(
        "titan doesn't find the weapons in this program: it may be another version"
    )


def read_armour(program: bytes) -> dict[int, tuple[int, ...]]:
    """The protection of armour and clothes, by shape: a value for each two of its frames.
    Each point takes 3% off a blow."""
    found = _LISTS.search(program)
    if found is None:
        raise InvalidDataError(
            "titan doesn't find the armour in this program: it may be another version"
        )
    return dict(zip(_ARMOUR, map(tuple, found.groups())))
