"""What weapons and armour do in the games with Ultima VI's engine: how much harm, how far they
reach, how much they protect from, and where they are worn.

No file but ``GAME.EXE`` has the numbers. Each table there is a list of objects with the value
of each behind it, and titan finds it by how it begins. What the program does with some of them
only its code says, so that is written down here (:data:`U6_WEAPONS`) and in
:mod:`titan.md.weapons` and :mod:`titan.se.weapons`. Where the tables are and what the code does
is from the public projects ``u6-decompiled``, ``u6md-decompiled`` and ``u6se-decompiled``; no
code or text is from there, and the numbers are read from the player's own file.

Example::

    from titan._dos_program import program_image
    from titan.u6.weapons import U6_WEAPONS, read_weapons

    image = program_image(Path("C:/Ultima/Ultima6/GAME.EXE").read_bytes())
    for obj_n, damage in read_weapons(image, U6_WEAPONS).damage.items():
        print(obj_n, damage)
"""

from __future__ import annotations

__all__ = [
    "OWN_CHARGES",
    "U6_WEAPONS",
    "EngineWeapons",
    "ValueTable",
    "Weapons",
    "read_weapons",
]

import struct
from dataclasses import dataclass, field
from typing import Callable, Collection, Mapping, Optional

from titan.errors import InvalidDataError

OWN_CHARGES = -2
"""What a weapon that has its charges in itself is loaded with."""


@dataclass(frozen=True)
class ValueTable:
    """A list of objects in the program, and one value for each behind it."""

    first: tuple[int, ...]
    """The first objects, which the list is found by."""
    count: int
    code: str = "B"
    """How a value is stored, as in :mod:`struct`."""
    skipped: int = 0
    """How many bytes of other values are in between."""


@dataclass(frozen=True)
class EngineWeapons:
    """What differs between the games."""

    damage: ValueTable
    reach: ValueTable
    """Of the weapons that hit from afar. All others reach one square."""
    protection: ValueTable
    worn: Callable[[int, int], str]
    """Where an object goes, by its number and its first tile."""
    warmth: Optional[ValueTable] = None
    loaded_with: Optional[ValueTable] = None
    ammunition: Mapping[int, tuple[int, ...]] = field(default_factory=dict)
    """What else is needed to shoot, by the weapon."""
    by_strength: Collection[int] = ()
    """The weapons that hit by the fighter's strength, not dexterity."""
    does_instead: Mapping[int, int] = field(default_factory=dict)
    """The most that something does, where the program doesn't use its table for it."""
    facts: Mapping[int, Mapping[str, object]] = field(default_factory=dict)
    """What is special about some, in words. It goes before what the tables say."""
    can_miss: bool = True
    """Whether a blow can miss, by the fighter's dexterity or strength."""


@dataclass(frozen=True)
class Weapons:
    """What the program has of its weapons and armour, by their object numbers."""

    damage: Mapping[int, int]
    """The most a blow does; it does anything from 1. 255 is always 255."""
    reach: Mapping[int, int]
    protection: Mapping[int, int]
    """Up to this much is taken off a blow."""
    warmth: Mapping[int, int]
    loaded_with: Mapping[int, int]
    """An object, :data:`OWN_CHARGES`, or less than that for nothing."""


def _values(image: bytes, table: Optional[ValueTable]) -> dict[int, int]:
    if table is None:
        return {}
    start = image.find(struct.pack(f"<{len(table.first)}H", *table.first))
    if start < 0:
        raise InvalidDataError(
            "titan doesn't find the weapons and armour in this program: it may be another "
            "version"
        )
    behind = start + 2 * table.count + table.skipped
    try:
        numbers = struct.unpack_from(f"<{table.count}H", image, start)
        values = struct.unpack_from(f"<{table.count}{table.code}", image, behind)
    except struct.error:
        raise InvalidDataError(
            "the program ends within its tables of weapons and armour"
        ) from None
    return dict(zip(numbers, values))


def read_weapons(image: bytes, game: EngineWeapons) -> Weapons:
    """The tables in the program *image* (:func:`titan._dos_program.program_image`)."""
    return Weapons(
        _values(image, game.damage),
        _values(image, game.reach),
        _values(image, game.protection),
        _values(image, game.warmth),
        _values(image, game.loaded_with),
    )


# -- Ultima VI ------------------------------------------------------------------------------

_ARROW, _BOLT = 0x37, 0x38
_ALWAYS: dict[str, object] = {"always_hits": True, "hits_by": None}
_THROWN = {"thrown": True}
_SELDOM = {"special": "one shot in 100 makes it vanish"}
_SLOTS = (
    ("feet", (0x21A, 0x21B)),
    ("finger", (0x258, *range(0x37D, 0x380))),
    ("neck", (0x101, 0x217, 0x219, *range(0x250, 0x253))),
    ("head", range(0x200, 0x208)),
    ("body", (*range(0x210, 0x217), 0x218, 0x257, 0x28C, 0x28E, 0x29D)),
    ("two hands", (0x228, 0x229, *range(0x22B, 0x22F), 0x231, 0x235)),
    ("left hand", (*range(0x208, 0x210), 0x222)),
    (
        "right hand",
        (
            *(0x220, 0x221, *range(0x223, 0x228), 0x22A, 0x22F, 0x230, 0x238),
            *(0x254, 0x255, 0x256, 0x259, 0x262, 0x263, 0x264, *range(0x270, 0x276)),
            *(0x279, *range(0x27D, 0x282), 0x2A2, 0x2A3, 0x2B9),
        ),
    ),
)
"""Ultima VI goes by a thing's tile. What is for one hand also goes to the other one if that is
free."""
_WORN = {tile: where for where, tiles in _SLOTS for tile in tiles}

U6_WEAPONS = EngineWeapons(
    damage=ValueTable((0x04, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27), 37),
    reach=ValueTable((0x28, 0x2F, 0x26, 0x53, 0x21, 0x25, 0x24, 0x29), 18),
    protection=ValueTable((1, 2, 3, 4, 5, 6, 7, 8), 26),
    worn=lambda number, tile: _WORN.get(tile, ""),
    ammunition={
        0x29: (_ARROW,),
        0x2A: (_BOLT,),
        0x32: (_BOLT,),
        0x36: (_ARROW,),
    },
    by_strength=(0x04, 0x22, 0x27, 0x2C),
    does_instead={0xDD: 60},
    facts={
        0x24: _THROWN,
        0x25: _THROWN,
        0x26: _THROWN,
        0x30: {**_ALWAYS, "special": "breaks with the first hit"},
        0x31: {"comes_back": True},
        0x32: {"special": "shoots up to 3 bolts at once"},
        0x4F: _SELDOM,
        0x50: _SELDOM,
        0x53: {"special": "is used up and leaves a fire"},
        0x5B: {"special": "is used up and may put to sleep"},
        0xDD: {"range": 5, **_ALWAYS, "special": "the game says 90 damage"},
    },
)
