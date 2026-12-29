"""What weapons, armour and clothes do in Martian Dreams, whose program keeps them as
Ultima VI's does (:mod:`titan.u6.weapons`)."""

from __future__ import annotations

__all__ = ["MD_WEAPONS"]

from titan.u6.weapons import EngineWeapons, ValueTable

_GUNS = (0x29, 0x2A, 0x2B, 0x2C, 0x2D, 0x2E, 0x2F, 0x30)
"""The guns, the sling and the bow, which two tables begin with."""
_SHELL = 0x3A
_SLOTS = (
    ("head", range(0x01, 0x06)),
    ("neck", (*range(0x06, 0x09), 0xEA)),
    ("feet", range(0x09, 0x10)),
    ("body", (*range(0x11, 0x18), 0x5A)),
    ("legs", range(0x19, 0x1F)),
    ("hands", range(0x21, 0x28)),
    (
        "two hands",
        (
            *(0x28, *range(0x2B, 0x31), 0x34, *range(0x41, 0x49)),
            *(0xA1, 0xA2, 0xF0, 0xF1, 0x139, 0x191),
        ),
    ),
    (
        "right hand",
        (
            *(0x10, 0x29, 0x2A, 0x31, 0x32, 0x33, 0x36, 0x37, 0x38),
            *(0x66, 0x81, 0x88, 0xF2, 0x105),
        ),
    ),
    ("left hand", range(0x6D, 0x77)),
)
_WORN = {number: where for where, numbers in _SLOTS for number in numbers}


def _sprays(damage: int) -> dict[str, object]:
    return {
        "special": f"can spray: 1 to {damage} damage to all in front of it, up to 4 "
        "squares away"
    }


_SPRAYER = {
    "special": "hurts plants only; loaded with paint, it shows what can't be seen instead"
}

MD_WEAPONS = EngineWeapons(
    damage=ValueTable((*_GUNS, 0x31, 0x32), 32),
    reach=ValueTable((*_GUNS, 0xF0, 0xF1), 18),
    protection=ValueTable((0x03, 0x04, 0x0B, 0x0E, 0x0D, 0x15), 14),
    worn=lambda number, tile: _WORN.get(number, ""),
    warmth=ValueTable((*range(0x01, 0x0C), 0x0E, 0x0D), 34),
    # In between are the picture of each missile and its sound.
    loaded_with=ValueTable((0x29, 0x2A, 0x2C, 0x2D, 0x2E, 0x2F), 17, "h", 4 * 17),
    ammunition={0x2B: (_SHELL,), 0x2D: (_SHELL,)},
    facts={
        0x28: {"special": "makes a friend for a while instead of a wound"},
        0x2B: {
            "special": "hits all in front of it who don't dodge, up to 4 squares away",
            "hits_by": None,
        },
        0x2D: _sprays(20),
        0x81: _SPRAYER,
        0xF0: _sprays(25),
        0xF1: {
            "special": "paralyses what lives, and hurts plants only; can spray: 1 to 10 "
            "damage, up to 4 squares away"
        },
        0x105: _SPRAYER,
        0x139: {"always_hits": True, "hits_by": None},
    },
)
