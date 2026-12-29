"""The clips of ``anim.flx`` that Ultima IX's creatures move with. The program sets them by class:
all with the same movement behaviour (``U9Npc``) have the same table of clips, whoever they are.

A table has a row for each way of getting along, and in it the numbers of the clips for standing,
going each way and turning. The tables are those of the retail executable (1.19F); they agree with
the ones it writes into saved games.
"""

from __future__ import annotations

__all__ = ["clip_families", "clip_uses", "moves_table"]

from typing import Mapping, Optional

from titan.u9.npc import U9Npc

Table = Mapping[str, tuple[int, ...]]
_ = -1  # no clip

_WAYS = {
    "walk": ("stands", "walks{}"),
    "run": ("stands", "runs{}"),
    "swim": ("treads water", "swims{}"),
    "dive": ("floats under water", "swims{} under water"),
    "fly": ("hovers", "flies{}"),
    "slide": ("stands", "slides{}"),
    "fall": ("stands", "falls{}"),
}
"""A row's name, and what somebody does who stays there or goes on in that way."""
_COLUMNS = (
    (1, " forward"),
    (0, ""),
    (2, " back"),
    (3, " left"),
    (4, " right"),
    (5, "turns left"),
    (6, "turns right"),
    (9, " on steep ground"),
)
"""What a row's clips are for, the first use first: 0 is for staying there. Of 7, 8, 10 and 11 it
isn't known."""

_PERSON: Table = {
    "walk": (172, 174, 179, 180, 181, 177, 178, _, _, 186),
    "run": (172, 173, 179, 175, 176, 177, 178, _, _, 173),
    "swim": (196, 193, 189, 194, 195),
    "dive": (192, 193, 189, 194, 195),
    "slide": (172, 197, 198, 199, 200),
    "fall": (172, 489),
}
_FISH: Table = {"dive": (359, 359, _, _, _, 359, 359, 359, _, 359)}
_TABLES: Mapping[str, Table] = {
    "humanoid": _PERSON,
    "avatar": {**_PERSON, "fly": (172, 174)},
    "skeleton": _PERSON,
    "npc": {**_PERSON, "walk": (172, 188, 179, 180, 181, 177, 178, _, _, 186)},
    "brute": {"walk": (172, 790, _, _, _, _, _, _, _, 790)},
    "goblin": {
        "walk": (172, 174, 179, 723, 726, 177, 178, _, _, 174, _, 208),
        "run": (491, 173, 179, 723, 726, 177, 178, _, _, 173, _, 208),
    },
    "daemon": {"walk": (172, 174, _, 180, 181, 177, 178, _, _, 790)},
    "winged_gargoyle": {
        "walk": (172, 174, 179, 180, 181, 177, 178, _, _, 186),
        "fly": (*[899] * 11, 1062),
    },
    "queen_gargoyle": {"walk": (890,)},
    "liche": {
        "walk": (856, 861, 859, 862, 863, _, _, _, _, 861),
        "run": (856, 860, 859, 862, 863, _, _, _, _, 861),
    },
    "ghost": {"fly": (989, 992, _, _, _, _, _, _, _, 992)},
    "slasher_of_veils": {
        "fly": (1049, 1049, 1049, 1049, 1049, 1049, 1049, _, 1049, 1049)
    },
    "dragon": {
        "walk": (837, _, _, _, _, 854, 855),
        "fly": (844, 841, 844, 841, 841, 841, 841, 842, 841),
    },
    "wolf": {
        "walk": (774, 788, 1119, 788, 788, 788, 949, _, 788, 788),
        "run": (774, 784, 784, 784, 784, 950, 949, _, 784, 784),
    },
    "goat": {"walk": (342, 236, _, _, _, 236, 236, _, _, 236)},
    "giant_rat": {
        "walk": (361, 366, _, _, _, _, _, _, _, 366),
        "run": (361, 366, _, _, _, _, _, _, _, 366),
    },
    "small_rat": {
        "walk": (787, 771, _, _, _, 771, 771, _, 771, 771),
        "run": (787, 770, _, _, _, 770, 770, _, 770, 770),
    },
    "spider": {"walk": (925, 934, _, _, _, 934, 934, _, _, 934)},
    "crusty": {"walk": (1028, 1046, 1040, 1041, 1042, 1043, 1044, _, 1046, 1046, 1046)},
    "chicken": {"walk": (1093, 1098, 1098, 1098, 1098, 1098, 1098, _, 1098, 1098)},
    "serpent": {"walk": (1071,)},
    "gazer": {"walk": (1063,)},
    "creeper": {"walk": (1058,)},
    "chest_mimic": {"walk": (1073,)},
    "bat": {
        "walk": (_, 590, _, _, _, _, _, _, _, 590),
        "fly": (505, 505),
    },
    "vulture": {"walk": (766, 763, 762, 764, 765), "fly": (754, 754)},
    "songbird": {"fly": (807, 807)},
    "butterfly": {"fly": (237, 237)},
    "dragonfly": {"fly": (1091,) * 12},
    "swan": {"swim": (1099, 1099, 1099, _, _, 1099, 1099, 1101, _, 1099)},
    "small_fish": _FISH,
    "fish_school": _FISH,
    "predatory_fish": {"dive": (945, 945, _, _, _, 946, 946, 945, _, 945, _, 941)},
    "sea_serpent": {
        "dive": (1001, 1001, 1000, _, _, 1004, 1007, 1001, _, 1001),
    },
}
"""By movement behaviour. The program also gives people's to darts and blorples, which have no
body to move, and none to ships."""
_WOMAN = {"npc": {**_TABLES["npc"], "walk": (172, 705, *_TABLES["npc"]["walk"][2:])}}
"""Women and girls walk as in a dress."""
_ZOMBIES: Mapping[str, Table] = {
    "zombie": {"walk": (912, 872, _, _, _, _, _, _, _, 872)},
    "zombie_legs": {"walk": (914, 881, _, _, _, _, _, _, _, 881)},
    "zombie_torso": {"walk": (913, 888, _, _, _, _, _, _, _, 888)},
}
"""Zombies share a movement behaviour, and differ by their combat behaviour."""
_FIGHTS_WITH = {"daemon": frozenset({"demon"})}
"""By combat behaviour: families of clips somebody fights with, beside those it moves with."""


def moves_table(npc: U9Npc) -> Optional[Table]:
    """The clips *npc* moves with: ``{"walk": (...), "fly": (...)}``, -1 = none; ``None`` when its
    class has no table."""
    moving = npc.movement_behavior_name or ""
    if moving == "zombie":
        return _ZOMBIES.get(npc.combat_behavior_name or "")
    return (_WOMAN.get(moving) if npc.is_female else None) or _TABLES.get(moving)


def clip_families(npc: U9Npc, families: Mapping[int, str]) -> frozenset[str]:
    """Which clips are for *npc*'s class, by what they were made for. *families* has that of each
    clip (``U9AnimationSourceHints.family``). Everything a class does, like fighting and dying, is
    of the same families as how it moves."""
    table = moves_table(npc)
    if table is None:
        return frozenset()
    moving = {
        families[clip] for row in table.values() for clip in row if clip in families
    }
    return frozenset(moving) | _FIGHTS_WITH.get(
        npc.combat_behavior_name or "", frozenset()
    )


def clip_uses(npc: U9Npc) -> dict[int, str]:
    """What *npc* does with the clips it moves with: ``{174: "walks forward"}``."""
    uses: dict[int, str] = {}
    for way, row in (moves_table(npc) or {}).items():
        stays, goes = _WAYS[way]
        for column, where in _COLUMNS:
            if column < len(row) and row[column] != _:
                use = where if column in (5, 6) else goes.format(where)
                uses.setdefault(row[column], use if column else stays)
    return uses
