"""The creatures in the programs of Ultima VI, Martian Dreams and Savage Empire
(titan.u6.monsters), and what the lists say of them (titan.u6.monster_list). The lists themselves are in test_people.py."""

from __future__ import annotations

import struct
from pathlib import Path
from typing import Mapping

import pytest

from tests.test_dos_program import dos_program
from tests.test_pictures import _lzw, _tile_objects
from tests.test_u6_spells import spellbook
from titan.errors import InvalidDataError
from titan.md.monster_list import MD_MONSTERS, MD_TABLES
from titan.md.placed_list import hatches
from titan.placed import Thing
from titan.se.monster_list import SE_MONSTERS, SE_TABLES
from titan.u6.look import U6ObjectNames
from titan.u6.monster_list import U6_MONSTERS, EngineMonsters, monster_things
from titan.u6.monsters import (
    U6_TABLES,
    MonsterKind,
    MonsterTables,
    read_monsters,
)
from titan.u6.object import U6WorldObjects

STRENGTHS = ("strength", "dexterity", "intelligence", "armour", "damage", "health")
UNLISTED = {U6_TABLES: 0x19C, MD_TABLES: 0x1A8, SE_TABLES: 0x11A}
"""A ship, a walking tree and a vine: nobody's kind."""


def creatures(tables: MonsterTables, kinds: Mapping[int, dict]) -> bytes:
    """A program's image with these *kinds* by their numbers. The others are nothing but
    their objects, those behind the first ones what isn't listed."""
    other = UNLISTED[tables]
    count, first = tables.count, tables.first
    objects = [*first, *[other] * (count - len(first))]
    size = tables.belongings[1] if tables.belongings else tables.flags + 2 * count
    out, lists = bytearray(size), bytearray(4)
    for number, kind in kinds.items():
        objects[number] = kind.get("obj_n", objects[number])
        for name in STRENGTHS:
            out[getattr(tables, name) + number] = kind.get(name, 0)
        out[tables.alignment + number] = kind.get("side", 0) << 5
        struct.pack_into("<H", out, tables.flags + 2 * number, kind.get("flags", 0))
        if tables.belongings:
            struct.pack_into("<H", out, tables.belongings[0] + 2 * number, len(lists))
            for has in kind.get("has", ((), (), (), ())):
                lists += bytes([*has, 0])
    struct.pack_into(f"<{count}H", out, 0, *objects)
    if tables.belongings:
        out += lists
    return b"\x90" * 33 + spellbook() + bytes(out) + bytes(200)


# -- the tables ------------------------------------------------------------------------------


@pytest.mark.parametrize("tables", [*UNLISTED])
def test_the_tables_of_a_program(tables: MonsterTables) -> None:
    strengths = dict(zip(STRENGTHS, (11, 22, 33, 44, 55, 66)))
    has = ((0x15, 0x80), (0x29,), (), (0x58, 0x62))
    last = tables.count - 1
    image = creatures(
        tables,
        {
            2: {**strengths, "side": 1, "flags": 0x4021},
            last: {"obj_n": 77, "side": 3, "health": 255, "has": has},
        },
    )
    found = read_monsters(image, tables)
    assert [(m.number, m.obj_n) for m in found[:8]] == list(enumerate(tables.first))
    assert len(found) == tables.count
    third = MonsterKind(2, tables.first[2], **strengths, alignment="evil", flags=0x4021)
    assert found[2] == third
    assert (found[last].obj_n, found[last].health) == (77, 255)
    assert [found[n].alignment for n in (0, last)] == ["neutral", "chaotic"]
    held = (m := found[last]).spells, m.weapons, m.armours, m.treasures
    assert held == (has if tables is U6_TABLES else ((), (), (), ()))


def test_a_program_with_other_creatures() -> None:
    image = creatures(U6_TABLES, {})
    with pytest.raises(InvalidDataError, match="another version"):
        read_monsters(image, MD_TABLES)
    start = image.index(struct.pack("<2H", *U6_TABLES.first[:2]))
    with pytest.raises(InvalidDataError, match="table of creatures"):
        read_monsters(image[: start + U6_TABLES.flags], U6_TABLES)
    with pytest.raises(InvalidDataError, match="what its creatures have"):
        read_monsters(image[: start + 0x344], U6_TABLES)


# -- what is said of them --------------------------------------------------------------------


def _kind(number: int = 40, obj_n: int = 1, **more: object) -> MonsterKind:
    known = {name: 0 for name in STRENGTHS} | {"alignment": "evil", "flags": 0}
    return MonsterKind(number, obj_n, **known | more)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("game", "kind", "said"),
    [
        (U6_MONSTERS, _kind(), {"hits_by": "dexterity"}),
        (U6_MONSTERS, _kind(flags=0x4060),
         {"human": True, "hits_by": "strength", "poisons": "one blow in four"}),
        (U6_MONSTERS, _kind(flags=0x0700), {
            "flies": True, "swims": True, "walks_through_walls": True,
            "hits_by": "dexterity",
        }),
        (U6_MONSTERS, _kind(flags=0x009F), {
            "undead": True, "hits_by": "dexterity", "vulnerable_to": "fire",
            "immune_to": ["sleep", "death and fear", "poison", "fire"],
            "takes_half_damage":
                "but from glass swords, triple crossbows and magic bows",
        }),
        (U6_MONSTERS, _kind(0x30, spells=(0x01, 0x80, 0x81, 0x12)), {
            "hits_by": "dexterity", "special": "divides when wounded",
            "casts": ["Detect Magic", "12"], "turns_invisible": True,
            "teleports": True,
        }),
        (MD_MONSTERS, _kind(), {"hits_by": "dexterity"}),
        (MD_MONSTERS, _kind(flags=0x0880), {
            "hits_by": "dexterity", "special": "explodes when killed",
            "vulnerable_to": ["weed sprayer", "freeze ray gun"],
        }),
        # Too much of an animal for the sprayer.
        (MD_MONSTERS, _kind(obj_n=0x182, flags=0xC0A4), {
            "stays_on": "ground one can dig in", "hits_by": "strength", "reach": 4,
            "paralyses": "one blow in four", "vulnerable_to": ["freeze ray gun"],
        }),
        (MD_MONSTERS, _kind(flags=0x0300),
         {"flies": True, "swims": True, "hits_by": "dexterity"}),
        (MD_MONSTERS, _kind(flags=0x0400), {"flies": True, "hits_by": "dexterity"}),
        (SE_MONSTERS, _kind(), {}),  # blows don't miss
        (SE_MONSTERS, _kind(flags=0x0748), {
            "flies": True, "swims": True, "walks_through_walls": True,
            "poisons": "one blow in four", "immune_to": "fire",
        }),
        (SE_MONSTERS, _kind(obj_n=0x143, flags=0x10),
         {"vulnerable_to": ["fire", "black staff"]}),
        (SE_MONSTERS, _kind(obj_n=0x126), {
            "special": "only a falling boulder kills it; the spear of Shamap puts it to sleep",
        }),
    ],
)  # fmt: skip
def test_what_is_special_about_a_kind(
    game: EngineMonsters, kind: MonsterKind, said: dict
) -> None:
    traits = game.traits(kind, {0x01: "Detect Magic"})
    assert {name: value for name, value in traits.items() if value} == said


def test_what_killing_one_is_worth() -> None:
    strengths = dict(zip(STRENGTHS, (10, 20, 30, 4, 12, 41)))
    assert U6_MONSTERS.experience(_kind(**strengths)) == 117 // 4
    # Martian Dreams counts how well it hits and how long it lasts.
    lasts = (41 + 4) * 20
    assert MD_MONSTERS.experience(_kind(**strengths)) == (20 * 12 + lasts) // 16
    strong = _kind(**strengths, flags=0x20)
    assert MD_MONSTERS.experience(strong) == (10 * 12 + lasts) // 16
    # So does Savage Empire, where nobody gets anything for a tyrannosaurus.
    assert SE_MONSTERS.experience(_kind(**strengths)) == (20 * 12 + lasts) // 16
    assert SE_MONSTERS.experience(strong) == (10 * 12 + lasts) // 16
    assert SE_MONSTERS.experience(_kind(obj_n=0x126, **strengths)) is None


def test_which_eggs_of_martian_dreams_hatch() -> None:
    assert [hatches(quality) for quality in (0, 12, 29, 30, 100, 104)] == [
        True, True, True, False, False, False,
    ]  # fmt: skip


# -- what they have with them ----------------------------------------------------------------

BOW, CROSSBOW, TORCH, SPEAR, LUTE = 0x29, 0x2A, 0x5A, 0x24, 0x99
GOLD, CHEST, POUCH, POTION = 0x58, 0x62, 0x3A, 0x113


def _listed(
    folder: Path, kinds: Mapping[int, dict], game: EngineMonsters = U6_MONSTERS
) -> dict[int, Thing]:
    _tile_objects(folder, "u6")
    # What the pockets may hold has names of its own; the rest is "#" and its number.
    starts = [0, *range(1, 1024)]
    (folder / "BASETILE").write_bytes(struct.pack("<1024H", *starts))
    look = {n: f"#{n}" for n in starts[1:]} | {POTION: "blue potion", 1023: "yourself"}
    names = b"".join(
        struct.pack("<H", n) + name.encode() + b"\0" for n, name in look.items()
    )
    (folder / "LOOK.LZD").write_bytes(_lzw(names))
    program = folder / "GAME.EXE"
    program.write_bytes(dos_program(creatures(game.tables, kinds)))
    names_of = U6ObjectNames.from_file(folder / "LOOK.LZD")
    nothing = U6WorldObjects([[]] * 64, [[]] * 5, {})
    return dict(monster_things(program, game, names_of, (), nothing, ()))


def _said(things: tuple[Thing, ...]) -> list[tuple[int, str]]:
    return [(thing.kind, thing.note) for thing in things]


def test_what_somebody_may_have_in_their_hands_and_pockets(tmp_path: Path) -> None:
    """Each list's first comes half of the time, the next one half as often."""
    winged, trapless, chested = 0x13, 0x00, 0x21
    has = ((), (CROSSBOW, SPEAR), (LUTE, TORCH), (GOLD,))
    found = _listed(
        tmp_path,
        {
            chested: {"obj_n": 20, "has": has},
            0x22: {"obj_n": 21, "has": ((), (), (), (LUTE, POUCH))},
            winged: {"obj_n": 22, "has": ((), (), (), (POUCH,))},
            0x23: {"obj_n": 23, "has": ((), (), (), (CHEST,))},
            trapless: {"has": ((), (), (), (CHEST,))},
        },
    )
    hands = found[chested].contents
    assert _said(hands) == [
        (CROSSBOW, "50% of the time"), (0x38, "12 to 24, 50% of the time"),
        (SPEAR, "6 to 12, 25% of the time"),
        (LUTE, "50% of the time"), (TORCH, "25% of the time"),
        (GOLD, "2 to 60, 50% of the time"),
    ]  # fmt: skip
    assert hands[1].details == {
        "chance_percent": 50.0, "amount": "12 to 24", "comes_with": f"#{CROSSBOW}",
    }  # fmt: skip
    food = [(n, "1 to 10, one of 3, 2.1% of the time") for n in (0x81, 0x85, 0x80)]
    assert _said(found[0x22].contents) == [
        (LUTE, "50% of the time"), (GOLD, "1 to 100, 18.8% of the time"), *food,
        (POTION, "6.2% of the time"),
    ]  # fmt: skip
    assert found[0x22].contents[-1].name == "potion"  # any colour
    assert GOLD not in [thing.kind for thing in found[winged].contents]
    [chest], [other] = found[0x23].contents, found[trapless].contents
    assert (chest.frame, chest.details.get("trapped_percent")) == (1, 50)
    assert "trapped_percent" not in other.details
    food = [(n, "1 to 10, one of 3, 25% of the time") for n in (0x81, 0x85, 0x80)]
    assert _said(chest.contents) == [
        (GOLD, "1 to 100, 75% of the time"), *food,
        (TORCH, "1 to 6, 25% of the time"), (0x4D, "1 to 4, 9.1% of the time"),
    ]  # fmt: skip


def test_whom_no_blow_kills_and_who_is_not_listed(tmp_path: Path) -> None:
    lord_british, stocks = 0x199, 0x107
    kinds = {
        9: {"obj_n": lord_british, "damage": 255, "health": 255, "side": 2},
        10: {"obj_n": stocks},
        11: {"obj_n": 30, "damage": 1},
    }
    found = _listed(tmp_path, kinds)
    assert sorted(found) == [*range(8), 9, 11]
    assert (found[9].name, found[9].note) == ("#409", "good, health 255, damage 255")
    assert found[9].details["cannot_die"] and "experience" not in found[9].details
    assert found[11].note == "neutral, health 0, damage 1"


def test_what_a_creature_always_has(tmp_path: Path) -> None:
    uraguard, tyrannosaurus = 0x13C, 0x126
    found = _listed(tmp_path, {20: {"obj_n": tyrannosaurus}}, SE_MONSTERS)
    [number] = [n for n, thing in found.items() if thing.kind == uraguard]
    blowgun, darts = found[number].contents
    assert (blowgun.name, blowgun.note, dict(blowgun.details)) == ("#32", "always", {})
    assert (darts.name, darts.note, darts.details) == (
        "#36",
        "always 30",
        {"amount": 30},
    )
    assert found[0].contents == () and "experience" in found[0].details
    assert "experience" not in found[20].details


def test_a_name_that_says_nothing_in_a_list(tmp_path: Path) -> None:
    found = _listed(tmp_path, {9: {"obj_n": 1023}}, MD_MONSTERS)
    assert found[9].name == "Avatar"
