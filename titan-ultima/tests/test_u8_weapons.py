"""The weapons and armour in Ultima VIII's program (titan.u8.weapons). The list that says
what they do is in test_types.py."""

from __future__ import annotations

import struct
from typing import Mapping

import pytest

from titan.errors import InvalidDataError
from titan.u8.weapons import U8Weapon, read_armour, read_weapons

SHAPES = (540, 541, 542, 420, 419, 418, 417, 815, 822, 816, 821, 820, 819, 818, 817)
"""The weapons in the order every version's program has them."""
ARMOUR = {
    539: (4, 3), 532: (2, 3), 531: (4, 2, 2, 3, 3), 523: (4, 3, 2), 530: (2, 2, 1, 3),
    841: (8,), 64: (6,), 842: (5,), 844: (4,), 845: (4,), 843: (5,), 823: (1,) * 13,
}  # fmt: skip


def weapons_and_armour(weapons: Mapping[int, tuple[int, ...]] = {}) -> bytes:
    """A program with all armour and these *weapons*: how much chance adds, the least
    damage, dexterity in attack and defence, protection and what they hit with."""
    armour = b"".join(bytes(values) + b"\x80" for values in ARMOUR.values())
    records = b"".join(
        struct.pack("<H6BH", shape, 9, *weapons.get(shape, (0,) * 6))
        for shape in SHAPES
    )
    # The first weapon's shape is somewhere else too.
    alone = struct.pack("<H", 540)
    return b"MZ" + bytes(50) + armour + alone + bytes(200) + records + bytes(3)


def test_the_weapons_of_a_program() -> None:
    found = read_weapons(weapons_and_armour({540: (14, 8, 2, 3, 4, 0x126)}))
    assert [weapon.shape for weapon in found] == [*SHAPES]
    assert found[0] == U8Weapon(540, (8, 22), 2, 3, 4, 0x126)
    assert found[1] == U8Weapon(541, (0, 0), 0, 0, 0, 0)


def test_the_armour_of_a_program() -> None:
    assert read_armour(weapons_and_armour()) == ARMOUR


@pytest.mark.parametrize("read", [read_weapons, read_armour])
def test_a_program_with_other_things(read) -> None:
    program = weapons_and_armour()
    for other in (b"", program[:60], program[:300], bytes(5000)):
        if read is read_armour and len(other) == 300:
            continue  # its armour is all there
        with pytest.raises(InvalidDataError, match="another version"):
            read(other)
