"""Martian Dreams' kinds of creatures, for :mod:`titan.md.people_list`.

Its program has the tables of Ultima VI's (:mod:`titan.u6.monster_list`), with other flags and
nothing that creatures bring with them. What the flags do is from the public project
``u6md-decompiled``; no code or text is from there.
"""

from __future__ import annotations

__all__ = ["MD_MONSTERS", "MD_TABLES"]

from typing import Mapping

from titan.md.animation_list import CREATURES
from titan.md.placed_list import EGG_OBJ_N, hatches
from titan.u6.monster_list import EngineMonsters
from titan.u6.monsters import MonsterKind, MonsterTables

MD_TABLES = MonsterTables(
    first=(0x157, 0x158, 0x156, 0x159, 0x15A, 0x15B, 0x15C, 0x15D),
    count=49,
    strength=0x65,
    dexterity=0x97,
    intelligence=0xC9,
    armour=0xFB,
    damage=0x12D,
    health=0x15F,
    alignment=0x191,
    flags=0x1C4,
)
_PARALYSES, _BY_STRENGTH, _PLANT, _OVER_ALL = 0x04, 0x20, 0x80, 0x100
_SWIMS, _FLIES, _EXPLODES, _ANIMAL, _DIGS = 0x200, 0x400, 0x800, 0x4000, 0x8000
_REACH = {0x16E: 3, 0x182: 4, 0x16C: 3, 0x180: 2}
"""How many squares off some hit: the cave worm, the sand trapper, the proto martian and the
pod devil."""
_IMMORTAL = (0x166, 0x17D, 0x187)
"""The mechanical man, the dust devil, and "your mother"."""
_WALKING_TREE = 0x1A8
"""What a tree is while it walks: the same again, and without a name."""


def _traits(monster: MonsterKind, spells: Mapping[int, str]) -> dict[str, object]:
    flags = monster.flags
    plant = flags & _PLANT and not flags & _ANIMAL
    weak = ["weed sprayer"] if plant else []
    if flags & (_PLANT | _ANIMAL):
        weak.append("freeze ray gun")
    return {
        "flies": bool(flags & (_FLIES | _OVER_ALL)),
        "swims": bool(flags & _SWIMS),
        "stays_on": "ground one can dig in" if flags & _DIGS else None,
        "hits_by": "strength" if flags & _BY_STRENGTH else "dexterity",
        "reach": _REACH.get(monster.obj_n),
        "paralyses": "one blow in four" if flags & _PARALYSES else None,
        "special": "explodes when killed" if flags & _EXPLODES else None,
        "vulnerable_to": weak,
    }


def _experience(monster: MonsterKind) -> int:
    aim = monster.strength if monster.flags & _BY_STRENGTH else monster.dexterity
    tough = (monster.health + monster.armour) * monster.dexterity
    return (aim * monster.damage + tough) // 16


MD_MONSTERS = EngineMonsters(
    MD_TABLES,
    _traits,
    _experience,
    CREATURES,
    immortal=_IMMORTAL,
    egg=EGG_OBJ_N,
    hatches=hatches,
    left_out=(_WALKING_TREE,),
    names={"yourself": "Avatar"},
)
