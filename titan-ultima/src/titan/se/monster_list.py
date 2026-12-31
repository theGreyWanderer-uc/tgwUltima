"""Savage Empire's kinds of creatures, for :mod:`titan.se.people_list`.

Its program has the tables of Ultima VI's (:mod:`titan.u6.monster_list`), with other flags and
nothing that creatures may bring with them but what two of them always have. What the flags do
is from the public project ``u6se-decompiled``; no code or text is from there.
"""

from __future__ import annotations

__all__ = ["SE_MONSTERS", "SE_TABLES"]

from typing import Mapping, Optional

from titan.se.animation_list import CREATURES
from titan.se.placed_list import EGG_OBJ_N
from titan.u6.monster_list import EngineMonsters
from titan.u6.monsters import MonsterKind, MonsterTables

SE_TABLES = MonsterTables(
    first=(0x136, 0x137, 0x138, 0x139, 0x13A, 0x13B, 0x13C, 0x13E),
    count=47,
    strength=0x61,
    dexterity=0x91,
    intelligence=0xC1,
    armour=0xF1,
    damage=0x121,
    health=0x151,
    alignment=0x181,
    flags=0x1B2,
)
_FIREPROOF, _BURNS, _BY_STRENGTH, _POISONS = 0x08, 0x10, 0x20, 0x40
_FLIES, _SWIMS, _THROUGH_WALLS = 0x100, 0x200, 0x400
_TYRANNOSAURUS, _ON_TURTLE, _VINE = 0x126, 0x133, 0x11A
_MYRMIDEX = (0x143, 0x148)
_URAGUARD, _NAGUARD = 0x13C, 0x140
_BLOWGUN, _DART, _SWORD, _BARK_ARMOUR = 0x20, 0x24, 0x21, 0x09


def _traits(monster: MonsterKind, spells: Mapping[int, str]) -> dict[str, object]:
    flags = monster.flags
    weak = ["fire"] if flags & _BURNS else []
    if monster.obj_n in _MYRMIDEX:
        weak.append("black staff")
    huge = monster.obj_n == _TYRANNOSAURUS
    return {
        "flies": bool(flags & _FLIES),
        "swims": bool(flags & _SWIMS),
        "walks_through_walls": bool(flags & _THROUGH_WALLS),
        "poisons": "one blow in four" if flags & _POISONS else None,
        "immune_to": "fire" if flags & _FIREPROOF else None,
        "vulnerable_to": weak,
        "special": "only a falling boulder kills it; the spear of Shamap puts it to sleep"
        if huge
        else None,
    }


def _experience(monster: MonsterKind) -> Optional[int]:
    if monster.obj_n == _TYRANNOSAURUS:
        return None
    aim = monster.strength if monster.flags & _BY_STRENGTH else monster.dexterity
    tough = (monster.health + monster.armour) * monster.dexterity
    return (aim * monster.damage + tough) // 16


SE_MONSTERS = EngineMonsters(
    SE_TABLES,
    _traits,
    _experience,
    CREATURES,
    immortal=(),
    egg=EGG_OBJ_N,
    left_out=(_ON_TURTLE, _VINE),
    always_has={
        _NAGUARD: ((_SWORD, 1), (_BARK_ARMOUR, 1)),
        _URAGUARD: ((_BLOWGUN, 1), (_DART, 30)),
    },
)
