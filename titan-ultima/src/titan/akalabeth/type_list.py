"""What one can buy and find in Akalabeth, and the spells of its magic amulet (a
``titan._meta.list_placed`` provider).

What they cost and do is in the code of the program, not in a table of it. These facts are from
the public project ``u0-decompiled``; no code or text is from there.
"""

from __future__ import annotations

__all__ = ["GOODS", "list_types"]

from pathlib import Path
from typing import Iterator, Optional

from titan._archive_list import install_of
from titan._early_install import file_in
from titan._meta import Flavor, PlacedSetInfo
from titan._placed_list import listed_set, type_of
from titan.placed import Thing

GOODS = ("Food", "Rapier", "Axe", "Shield", "Bow and Arrow", "Magic Amulet")
"""In the order of the game's lists, from 0."""
_BY_STRENGTH = "+ a fifth of the strength"
_RANGE = 5


def _goods() -> Iterator[Thing]:
    food, rapier, axe, shield, bow, amulet = enumerate(GOODS)
    yield type_of(
        *food,
        "10 for 1 gold",
        price="1 gold for 10",
        special="each turn takes some; without any one starves",
    )
    yield type_of(
        *rapier,
        "weapon",
        "0 to 9 damage",
        price="8 gold",
        damage=f"0 to 9 {_BY_STRENGTH}",
        special="mages can buy it but not fight with it",
    )
    yield type_of(
        *axe,
        "weapon",
        "0 to 4 damage",
        "can be thrown",
        price="5 gold",
        damage=f"0 to 4 {_BY_STRENGTH}",
        range=f"{_RANGE} when thrown, which loses it",
    )
    yield type_of(
        *shield,
        "armour",
        price="6 gold",
        damage=f"0 {_BY_STRENGTH}",
        special="monsters miss one time in twenty more; a second shield changes nothing",
    )
    yield type_of(
        *bow,
        "weapon",
        "0 to 3 damage",
        f"range {_RANGE}",
        price="3 gold",
        damage=f"0 to 3 {_BY_STRENGTH}",
        range=_RANGE,
        special="never runs out of arrows; mages can buy it but not fight with it",
    )
    yield type_of(
        *amulet,
        "casts four spells",
        price="15 gold",
        special="a mage chooses the spell, a fighter gets any of the four; each use is the "
        "last one 24% of the time",
    )


def _spells() -> Iterator[Thing]:
    yield type_of(
        1,
        "Ladder up",
        "makes a ladder up where one stands",
        special="on the first level it leads out",
    )
    yield type_of(2, "Ladder down", "makes a ladder down where one stands")
    yield type_of(
        3,
        "Magic attack",
        "hits the first monster ahead",
        damage=f"0 to 9 + level {_BY_STRENGTH}",
        range=_RANGE,
    )
    yield type_of(
        4,
        "Bad??",
        "one of three things, each as often",
        toad="strength, dexterity, stamina and wisdom become 3",
        lizard_man="those four and the hit points grow to two and a half times as much",
        backfire="half the hit points are lost",
    )


def list_types(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    install = install_of(flavor, config)
    program = file_in(install.root, "AK.EXE") if install else None
    if program is None:
        return []
    return [
        listed_set("types", "objects", "Goods", program, _goods),
        listed_set(
            "types",
            "spells",
            "Spells of the magic amulet",
            program,
            _spells,
            noun="spell",
        ),
    ]
