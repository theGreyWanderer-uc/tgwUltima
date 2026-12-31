"""What weapons and armour do in Savage Empire, whose program keeps them as Ultima VI's does
(:mod:`titan.u6.weapons`).

The program works out whether a blow hits, by the fighter's dexterity or strength, but then does
its damage either way: only armour helps.
"""

from __future__ import annotations

__all__ = ["SE_WEAPONS"]

from titan.u6.weapons import EngineWeapons, ValueTable

_SLOTS = (
    ("neck", (0x54, 0x55, 0x87)),
    ("body", (0x07, 0x08, 0x09)),
    (
        "two hands",
        (0x1F, 0x20, 0x22, 0x28, 0x32, 0x5E, 0x76, 0x80, 0x83, 0xAF, 0xD4),
    ),
    ("left hand", (0x02, 0x0D, 0x0E, 0x0F, 0x43)),
    (
        "right hand",
        (
            *(0x01, 0x15, *range(0x18, 0x1E), 0x21, 0x25, 0x27, 0x2C, 0x34, 0x77),
            *(0x89, 0x8A, 0xB1, 0xCE, 0xD0, 0xD1, 0xF0, 0xF1),
        ),
    ),
)
_WORN = {number: where for where, numbers in _SLOTS for number in numbers}

_THROWN = {"thrown": True}
_GRENADE = {
    "thrown": True,
    "special": "explodes: 1 to 20 damage to all around",
}
_DEVICE = {
    "thrown": True,
    "special": "explodes: 1 to 35 damage to all Myrmidex around",
}

SE_WEAPONS = EngineWeapons(
    damage=ValueTable((0x01, 0x18, 0x19, 0x1A, 0x1B, 0x1C, 0x1D, 0x1F), 27),
    reach=ValueTable((0x1A, 0x1B, 0x32, 0x89, 0x8A, 0x1F, 0x20, 0x25), 14),
    protection=ValueTable((0x07, 0x08, 0x09, 0x43, 0x02, 0x0D, 0x0E, 0x0F), 8),
    worn=lambda number, tile: _WORN.get(number, ""),
    ammunition={
        0x1F: (0x2D,),
        0x20: (0x24,),
        0x25: (0x1A,),
        0x28: (0x29,),
        0x32: (0xCC,),
    },
    facts={
        0x01: {
            "thrown": True,
            "special": "kills whoever it hits, but puts a tyrannosaurus to sleep; is a "
            "plain spear from then on",
        },
        0x15: {"special": "40 damage to Myrmidex, up to 7 squares away"},
        0x1A: _THROWN,
        0x1B: _THROWN,
        0x20: {"special": "poisons half of the time instead of a wound"},
        0x27: {"comes_back": True},
        0x2C: _THROWN,
        0x89: _GRENADE,
        0x8A: _GRENADE,
        0xF0: _DEVICE,
        0xF1: _DEVICE,
    },
    can_miss=False,
)
