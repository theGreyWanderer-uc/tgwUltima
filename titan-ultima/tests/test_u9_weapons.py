"""The weapons, shields and armour in Ultima IX's program (titan.u9.weapons). The list that says
what they do is in test_types.py."""

from __future__ import annotations

import struct
from typing import Mapping

import pytest

from titan.errors import InvalidDataError
from titan.u9.npc import WEAPON_CATEGORY_NAMES
from titan.u9.weapons import (
    BOW,
    LIGHT,
    SHIELD,
    U9Attack,
    U9Weapon,
    read_armour,
    read_weapons,
)

WEAPONS = {
    1: (
        1042, 5388, 2657, 2673, 4789, 4777, 4792, 4732, 4773, 4762, 4940, 4942, 5682, 5217,
    ),
    2: (2640, 2642, 5458, 4565, 2638, 4829, 5677),
    3: (3692, 4832, 4835, 4830, 3463, 5389, 5249, 5614, 5676, 5683),
    4: (4836, 4841, 1299, 4846, 5689, 5671),
    5: (9999, 752, 753, 754, 755, 2660, 2661, 2662, 5426, 4936),
    6: (574, 575, 863, 864, 576),
}  # fmt: skip
"""The weapons in the order every program has them. 9999 is a hand without a shield."""
BLOODIED = {
    1: (3780, 4807, 4809, 4815, 4813, 4941, 4943),
    2: (4812, 4811, 5459, 4721),
    3: (4814, 5694),
}
OWN = {4773: 3, 5682: 3, 5677: 3, 5676: 4, 5683: 4, 5671: 4, 4777: 4, 5217: 4}
ARMOUR = (
    (0, 4634, 4629, 4616, 4622, 4758, 4752, 5424, 0, 0, 0, 0),
    (0, 4633, 4628, 4639, 4621, 4757, 4751, 5423, 4780, 4957, 5108, 0),
    (0, 4635, 4630, 4644, 4623, 4759, 4753, 5425, 4793, 4958, 5109, 0),
    (0, 4631, 4624, 4636, 4618, 4754, 4748, 5420, 4779, 4957, 5106, 0),
    (0, 4632, 4626, 4638, 4620, 4756, 4750, 5422, 4779, 4957, 4900, 0),
    (0, 4882, 4625, 4637, 4619, 4755, 4749, 5421, 4778, 4958, 5107, 5216),
)


def fighting(
    weapons: Mapping[int, tuple[int, int, float]] = {},
    attacks: Mapping[tuple[int, int], tuple[int, int, int]] = {},
    armour: Mapping[tuple[int, int], int] = {},
) -> bytes:
    """A program with all weapons, attacks and armour, of which these do something: a weapon's
    least and most damage and its reach; whether an attack, by category or type and level,
    can be blocked, its kinds of damage and effect; the most a type takes off in a slot."""

    def rows(table: Mapping[int, tuple[int, ...]]) -> bytes:
        return b"".join(
            struct.pack("<H2x3I2fI", thing, n, *weapons.get(thing, (0, 0, 0)), 20, 0)
            for n, things in table.items()
            for thing in things
        )

    keys = [(n, level) for n in range(6) for level in range(4)]
    keys += [(thing, level) for thing, n in OWN.items() for level in range(n)]
    blows = b"".join(
        struct.pack("<2iB3x2I", *key, *attacks.get(key, (1, 2, 0))) for key in keys
    )
    pieces = b"".join(
        struct.pack("<3I2B2x", thing, slot, level, 0, armour.get((thing, slot), 0))
        for slot, things in enumerate(ARMOUR)
        for level, thing in enumerate(things)
    )
    # The first weapon's row starts somewhere else too.
    alone = struct.pack("<H2xI", 1042, 1)
    return b"".join(
        (b"MZ", bytes(41), pieces, alone, bytes(300), rows(WEAPONS), rows(BLOODIED),
         bytes(8), blows, bytes(5))
    )  # fmt: skip


def test_the_weapons_of_a_program() -> None:
    plain, hard, usual = (1, 1, 0), (0, 4, 0), U9Attack(2, 0, True)
    found = read_weapons(
        fighting(
            {1042: (35, 45, 30), 3780: (35, 45, 30), 752: (50, 85, 1)},
            {(1, 0): plain, (1, 3): hard, (4773, 0): (1, 0x41, 12)},
        )
    )
    assert [weapon.type_id for weapon in found] == [
        thing
        for table in (WEAPONS, BLOODIED)
        for things in table.values()
        for thing in things
        if thing != 9999
    ]
    by_type = {weapon.type_id: weapon for weapon in found}
    attacks = (U9Attack(1, 0, True), usual, usual, U9Attack(4, 0, False))
    assert by_type[1042] == U9Weapon(1042, 1, (35, 45), 30, attacks)
    assert by_type[3780] == U9Weapon(3780, 1, (35, 45), 30, attacks, bloodied=True)
    # Three attacks of its own, and the fourth of its category.
    assert by_type[4773].attacks == (
        U9Attack(0x41, 12, True), usual, usual, U9Attack(4, 0, False),
    )  # fmt: skip
    assert by_type[1042].protection == (0, 0) and by_type[752].protection == (5, 8)
    assert by_type[574].category == LIGHT and by_type[574].attacks == ()


def test_the_categories_are_those_of_people() -> None:
    names = WEAPON_CATEGORY_NAMES
    assert (names[BOW], names[SHIELD], names[LIGHT]) == ("ranged", "shield", "light")


def test_the_armour_of_a_program() -> None:
    found = read_armour(fighting(armour={(4634, 0): 2, (4779, 3): 2, (4779, 4): 6}))
    assert set(found) == {thing for slot in ARMOUR for thing in slot if thing}
    assert found[4634] == {"head": 2}
    assert found[4779] == {"arms": 2, "chest": 6}
    assert found[4957] == {"hands": 0, "arms": 0, "chest": 0}


@pytest.mark.parametrize("read", [read_weapons, read_armour])
def test_a_program_with_other_things(read) -> None:
    program = fighting()
    for other in (b"", program[:900], program[1300:2000], bytes(5000)):
        with pytest.raises(InvalidDataError, match="another version"):
            read(other)


def test_a_program_without_the_attacks() -> None:
    program = fighting()
    with pytest.raises(InvalidDataError, match="the attacks"):
        read_weapons(program[:-200])
