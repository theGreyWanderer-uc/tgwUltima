"""What weapons, shields and armour do in Ultima IX.

No file but ``u9.exe`` has this. The program finds its rows by the types of the things, and so does
titan, which reads the numbers from the player's own file: a program with changed numbers shows its
own. Every release of version 1.19F has the same ones. What they mean is in
``reference/u9/weapons/u9_weapons_reference.md``.

Example::

    from titan.u9.weapons import read_armour, read_weapons

    program = Path("C:/GOG Games/Ultima 9/u9.exe").read_bytes()
    for weapon in read_weapons(program):
        print(weapon.type_id, weapon.damage)
"""

from __future__ import annotations

__all__ = [
    "ARMOUR_SLOTS",
    "BOW",
    "LIGHT",
    "SHIELD",
    "U9Attack",
    "U9Weapon",
    "read_armour",
    "read_weapons",
]

import struct
from dataclasses import dataclass
from itertools import product
from typing import Sequence

from titan.errors import InvalidDataError

BOW, SHIELD, LIGHT = 4, 5, 6
"""Places in :data:`titan.u9.npc.WEAPON_CATEGORY_NAMES`."""
ARMOUR_SLOTS = ("head", "hands", "legs", "arms", "chest", "feet")

_NO_SHIELD = 9999
"""The row for a hand without one."""
_WEAPONS = {
    1: (
        1042, 5388, 2657, 2673, 4789, 4777, 4792, 4732, 4773, 4762, 4940, 4942, 5682, 5217,
    ),
    2: (2640, 2642, 5458, 4565, 2638, 4829, 5677),
    3: (3692, 4832, 4835, 4830, 3463, 5389, 5249, 5614, 5676, 5683),
    BOW: (4836, 4841, 1299, 4846, 5689, 5671),
    SHIELD: (_NO_SHIELD, 752, 753, 754, 755, 2660, 2661, 2662, 5426, 4936),
    LIGHT: (574, 575, 863, 864, 576),
}  # fmt: skip
"""The types of each category, in the program's order."""
_BLOODIED = {
    1: (3780, 4807, 4809, 4815, 4813, 4941, 4943),
    2: (4812, 4811, 5459, 4721),
    3: (4814, 5694),
}
"""The same for weapons with blood on them."""
_WEAPON = "<H2xI", "2I2fI"
"""What a row is known by, and the rest of it."""

_OWN_ATTACKS = {
    4773: 3, 5682: 3, 5677: 3, 5676: 4, 5683: 4, 5671: 4, 4777: 4, 5217: 4,
}  # fmt: skip
"""How many of the four attacks are not those of the category, by type."""
_ATTACK = "<2i", "B3x2I"
_LEVELS = 4

_ARMOUR = (
    (0, 4634, 4629, 4616, 4622, 4758, 4752, 5424, 0, 0, 0, 0),
    (0, 4633, 4628, 4639, 4621, 4757, 4751, 5423, 4780, 4957, 5108, 0),
    (0, 4635, 4630, 4644, 4623, 4759, 4753, 5425, 4793, 4958, 5109, 0),
    (0, 4631, 4624, 4636, 4618, 4754, 4748, 5420, 4779, 4957, 5106, 0),
    (0, 4632, 4626, 4638, 4620, 4756, 4750, 5422, 4779, 4957, 4900, 0),
    (0, 4882, 4625, 4637, 4619, 4755, 4749, 5421, 4778, 4958, 5107, 5216),
)
"""The types for each of :data:`ARMOUR_SLOTS`. A shirt and a doublet cover more than one."""
_PIECE = "<3I", "2B2x"


@dataclass(frozen=True)
class U9Attack:
    """What one of the four attacks with a weapon does besides its damage."""

    damage_kinds: int
    """A bit for each kind: ``0x40`` fire, ``0x80`` cold, ``0x400`` lightning; of the others 1 and 4
    are what blades do, 2 is blunt and 8 an arrow. Without any, the attack does no damage."""
    effect: int
    """What happens to somebody it hits (5 falls, 6 is pushed back, 11 is stunned, ...)."""
    can_be_blocked: bool


@dataclass(frozen=True)
class U9Weapon:
    """A thing that is held to fight with, a shield or a light."""

    type_id: int
    category: int
    """The place in :data:`titan.u9.npc.WEAPON_CATEGORY_NAMES`."""
    damage: tuple[int, int]
    """The least and the most a blow does. A shield takes a tenth of it off a blow, and does the
    whole when one strikes with it."""
    reach: float
    """In world units. For a bow how far it shoots."""
    attacks: tuple[U9Attack, ...]
    """The plain one, and the three that have to be learned. None for a light."""
    bloodied: bool = False
    """The same weapon with blood on it is a thing of its own."""

    @property
    def protection(self) -> tuple[int, int]:
        """What a shield takes off a blow."""
        least, most = self.damage if self.category == SHIELD else (0, 0)
        return least // 10, most // 10


def _table(
    program: bytes, row: tuple[str, str], keys: Sequence[tuple[int, ...]], what: str
) -> list[tuple]:
    """The rest of the rows that are known by *keys*, which follow each other."""
    key, whole = struct.Struct(row[0]), struct.Struct("".join(row))
    width, size = len(keys[0]), whole.size * len(keys)
    first = key.pack(*keys[0])
    start = program.find(first)
    while 0 <= start <= len(program) - size:
        rows = [*whole.iter_unpack(program[start : start + size])]
        if [values[:width] for values in rows] == [*keys]:
            return [values[width:] for values in rows]
        start = program.find(first, start + 1)
    raise InvalidDataError(
        f"titan doesn't find the {what} in this program: it may be another version"
    )


def _attacks(program: bytes) -> dict[int, tuple[U9Attack, ...]]:
    """The attacks of the categories that have any, and of the types with their own."""
    keys = [*product(range(SHIELD + 1), range(_LEVELS))]
    keys += [(thing, level) for thing, n in _OWN_ATTACKS.items() for level in range(n)]
    found: dict[int, dict[int, U9Attack]] = {}
    for (of, level), (blocked, kinds, effect) in zip(
        keys, _table(program, _ATTACK, keys, "attacks")
    ):
        found.setdefault(of, {})[level] = U9Attack(kinds, effect, bool(blocked))
    return {of: tuple(attacks.values()) for of, attacks in found.items()}


def read_weapons(program: bytes) -> list[U9Weapon]:
    """The weapons, shields and lights in the program, in its order. Those with blood on them
    are last."""
    attacks = _attacks(program)
    found = []
    for table in (_WEAPONS, _BLOODIED):
        keys = [(thing, n) for n, things in table.items() for thing in things]
        for (thing, category), (least, most, reach, _, _) in zip(
            keys, _table(program, _WEAPON, keys, "weapons")
        ):
            if thing == _NO_SHIELD:
                continue
            usual = attacks.get(category, ())
            own = attacks.get(thing, ())
            found.append(
                U9Weapon(
                    thing,
                    category,
                    (least, most),
                    reach,
                    own + usual[len(own) :],
                    table is _BLOODIED,
                )
            )
    return found


def read_armour(program: bytes) -> dict[int, dict[str, int]]:
    """The most that armour and clothes take off a blow, by type and by which of
    :data:`ARMOUR_SLOTS` they cover. How much it is each time, from nothing up, is chance."""
    keys = [
        (thing, slot, level)
        for slot, things in enumerate(_ARMOUR)
        for level, thing in enumerate(things)
    ]
    found: dict[int, dict[str, int]] = {}
    for (thing, slot, _), (_, most) in zip(
        keys, _table(program, _PIECE, keys, "armour")
    ):
        if thing:
            found.setdefault(thing, {})[ARMOUR_SLOTS[slot]] = most
    return found
