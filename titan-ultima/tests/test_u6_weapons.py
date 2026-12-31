"""The weapons and armour in the programs of Ultima VI, Martian Dreams and Savage Empire
(titan.u6.weapons), and what the lists say of them (titan.u6.type_list). The lists
themselves are in test_types.py."""

from __future__ import annotations

import struct
from typing import Mapping

import pytest

from titan.errors import InvalidDataError
from titan.md.weapons import MD_WEAPONS
from titan.se.weapons import SE_WEAPONS
from titan.u6.type_list import _fights
from titan.u6.weapons import U6_WEAPONS, EngineWeapons, Weapons, read_weapons

TABLES = ("damage", "reach", "protection", "warmth", "loaded_with")


def arms(game: EngineWeapons, **known: Mapping[int, int]) -> bytes:
    """A program's image with these values by table and object, and 0 for all others."""
    image = bytes(70)
    for name in TABLES:
        table = getattr(game, name)
        if table is None:
            continue
        values = known.get(name, {})
        objects = [*table.first, *(n for n in values if n not in table.first)]
        objects += range(0x300, 0x300 + table.count - len(objects))
        image += struct.pack(f"<{table.count}H", *objects) + b"\7" * table.skipped
        image += struct.pack(
            f"<{table.count}{table.code}", *(values.get(n, 0) for n in objects)
        )
    return image + bytes(5)


@pytest.mark.parametrize("game", [U6_WEAPONS, MD_WEAPONS, SE_WEAPONS])
def test_the_tables_of_a_program(game: EngineWeapons) -> None:
    known = {
        "damage": {0x29: 15, 0x1FF: 255},
        "reach": {0x29: 4},
        "protection": {n: n % 9 for n in game.protection.first[-2:]},
        "warmth": {1: 2},
        "loaded_with": {0x29: 0x39, 0x2A: -2},
    }
    found = read_weapons(arms(game, **known), game)
    for name in TABLES:
        table, values = getattr(game, name), getattr(found, name)
        assert len(values) == (table.count if table else 0)
        assert not table or known[name].items() <= values.items()
    assert found.damage[game.damage.first[1]] in (0, 15)


@pytest.mark.parametrize("game", [U6_WEAPONS, MD_WEAPONS, SE_WEAPONS])
def test_a_program_with_other_weapons(game: EngineWeapons) -> None:
    image = arms(game)
    with pytest.raises(InvalidDataError, match="another version"):
        read_weapons(image[72:], game)
    last = game.loaded_with or game.protection
    end = image.rindex(struct.pack("<3H", *last.first[:3])) + 2 * last.count
    with pytest.raises(InvalidDataError, match="ends within"):
        read_weapons(image[: end + last.skipped + 3], game)


NAMES = {
    0x2D: "bullet",
    0x37: "arrow",
    0x38: "bolt",
    0x39: "pistol round",
    0x3A: "shotgun shell",
}
SWORD, CLUB, GLASS, CANNON, OIL, POWDER = 0x2B, 0x22, 0x30, 0xDD, 0x53, 0x5B
PISTOL, SHOTGUN, COMBINE, HEAT_RAY, BELT = 0x29, 0x2B, 0x2D, 0xF0, 0x5A
RIFLE, GRENADE, SHIELD = 0x1F, 0x89, 0x0D


@pytest.mark.parametrize(
    ("game", "number", "tile", "note", "said"),
    [
        (U6_WEAPONS, SWORD, 0x22A, "weapon, 1 to 15 damage", {
            "damage": "1 to 15", "range": 1, "hits_by": "dexterity", "ammunition": [],
            "worn": "right hand", "warmth": None,
        }),
        (U6_WEAPONS, CLUB, 0x221, "weapon, 1 damage", {
            "damage": "1", "hits_by": "strength",
        }),
        (U6_WEAPONS, GLASS, 0x22F, "weapon, 255 damage", {
            "always_hits": True, "hits_by": None, "special": "breaks with the first hit",
        }),
        # A bow needs arrows, which are nothing by themselves.
        (U6_WEAPONS, 0x29, 0x228, "weapon, 1 to 10 damage", {
            "range": 5, "ammunition": ["arrow"], "worn": "two hands",
        }),
        (U6_WEAPONS, 0x37, 0x236, "ammunition", {"damage": None, "worn": ""}),
        # Another number than its table's counts, and nobody holds it.
        (U6_WEAPONS, CANNON, 0x340, "1 to 60 damage", {
            "range": 5, "worn": "", "special": "the game says 90 damage",
        }),
        (U6_WEAPONS, POWDER, 0x264, "weapon", {"damage": ""}),
        (U6_WEAPONS, 0x0D, 0x20C, "weapon, 1 to 4 damage, armour, 2 protection", {
            "damage": "1 to 4", "protection": 2, "worn": "left hand",
        }),
        (U6_WEAPONS, 0x99, 0x300, "", {"worn": "", "range": None}),
        (MD_WEAPONS, PISTOL, 0, "weapon, 1 to 15 damage", {
            "ammunition": ["pistol round"], "range": 4, "worn": "right hand",
        }),
        (MD_WEAPONS, 0x39, 0, "ammunition", {}),
        (MD_WEAPONS, 0x3A, 0, "ammunition", {}),
        (MD_WEAPONS, SHOTGUN, 0, "weapon, 1 to 20 damage", {
            "ammunition": ["shotgun shell"], "hits_by": None,
            "special": "hits all in front of it who don't dodge, up to 4 squares away",
        }),
        (MD_WEAPONS, COMBINE, 0, "weapon, 1 to 30 damage", {
            "ammunition": ["pistol round", "shotgun shell"], "worn": "two hands",
        }),
        (MD_WEAPONS, HEAT_RAY, 0, "weapon, 1 to 20 damage", {
            "ammunition": "its own charges",
        }),
        (MD_WEAPONS, 0x28, 0, "weapon, 1 damage", {"ammunition": []}),
        (MD_WEAPONS, BELT, 0, "", {"warmth": 12, "worn": "body"}),
        # Its blows never miss, whatever the program works out first.
        (SE_WEAPONS, RIFLE, 0, "weapon, 1 to 20 damage", {
            "ammunition": ["bullet"], "range": 6, "hits_by": None, "worn": "two hands",
        }),
        (SE_WEAPONS, 0x2D, 0, "ammunition", {}),
        (SE_WEAPONS, GRENADE, 0, "weapon", {
            "thrown": True, "special": "explodes: 1 to 20 damage to all around",
        }),
        (SE_WEAPONS, SHIELD, 0, "armour, 3 protection", {"worn": "left hand"}),
    ],
)  # fmt: skip
def test_what_is_said_of_them(
    game: EngineWeapons, number: int, tile: int, note: str, said: dict
) -> None:
    dreams = game is MD_WEAPONS
    savage = Weapons(
        damage={RIFLE: 20, GRENADE: 0},
        reach={RIFLE: 6},
        protection={SHIELD: 3},
        warmth={},
        loaded_with={},
    )
    weapons = (
        Weapons(
            damage={0x28: 1, PISTOL: 15, SHOTGUN: 20, COMBINE: 30, HEAT_RAY: 20},
            reach={PISTOL: 4},
            protection={},
            warmth={BELT: 12},
            loaded_with={0x28: -3, PISTOL: 0x39, COMBINE: 0x39, HEAT_RAY: -2},
        )
        if dreams
        else Weapons(
            damage={
                SWORD: 15, CLUB: 1, GLASS: 255, 0x29: 10, CANNON: 90, POWDER: 0, 0x0D: 4,
            },
            reach={0x29: 5},
            protection={0x0D: 2},
            warmth={},
            loaded_with={},
        )
    )  # fmt: skip
    if game is SE_WEAPONS:
        weapons = savage
    notes, facts = _fights(number, tile, weapons, game, NAMES.__getitem__)
    assert ", ".join(filter(None, notes)) == note
    assert {name: facts.get(name) for name in said} == said


def test_every_weapon_has_words_that_fit_its_game() -> None:
    """Where something special is said, it's of something in the tables."""
    assert {*U6_WEAPONS.ammunition} == {0x29, 0x2A, 0x32, 0x36}
    for game in (U6_WEAPONS, MD_WEAPONS, SE_WEAPONS):
        for facts in game.facts.values():
            assert facts.keys() <= {
                "always_hits", "hits_by", "special", "thrown", "comes_back", "range",
            }  # fmt: skip
