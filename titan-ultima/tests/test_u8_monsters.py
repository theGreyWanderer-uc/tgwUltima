"""The creatures in Ultima VIII's program (titan.u8.monsters), and what the list says of them
(titan.u8.monster_list). The list itself is in test_people.py."""

from __future__ import annotations

import struct
from pathlib import Path
from typing import Mapping

import pytest

from tests.moving_fixtures import u8_moves
from titan._meta import MapInfo
from titan.errors import InvalidDataError
from titan.placed import Thing
from titan.u8.monster_list import monster_things
from titan.u8.monsters import U8MonsterKind, read_monsters

FIRST = (142, 411, 119, 120, 83, 96, 214, 509, 413, 357, 574, 807, 806, 707, 76, 861)
"""The first shapes of the list in every version's program."""
TROLL = (150, 225, 12, 18, 10, 28, 24, 0x24, 1, 4, 0x80)
"""Health, dexterity and damage from and to, armour, side, flags, blows, what stops them."""


def program(
    kinds: Mapping[int, tuple[int, ...]], first: tuple[int, ...] = FIRST
) -> bytes:
    """A program with these *kinds* by their shapes, those that aren't among the *first*
    behind them. Before it is a list that only begins like it."""
    more = [shape for shape in kinds if shape not in first]
    shapes = [*first, *more, *[0] * (31 - len(first) - len(more))]
    records = bytes(13)
    for shape in shapes:
        records += struct.pack("<9B2H", *(*kinds.get(shape, ()), *[0] * 11)[:11])
    decoy = struct.pack("<16H", *FIRST[:15], 808)
    table = struct.pack("<31H", *shapes) + records
    return b"MZ" + bytes(99) + decoy + bytes(700) + table + bytes(9)


# -- the table -------------------------------------------------------------------------------


def test_the_table_of_a_program() -> None:
    found = read_monsters(
        program({142: (1, 2, 3, 4, 5, 6, 7, 0x24, 0, 0x201, 0x1FF), 20: TROLL})
    )
    assert [kind.shape for kind in found] == [*FIRST, 20]
    assert found[0] == U8MonsterKind(
        142, (1, 2), (3, 4), (5, 6), 7, 0x24, False, 0x201, 0x1FF
    )
    assert found[-1] == U8MonsterKind(
        20, (150, 225), (12, 18), (10, 28), 24, 0x24, True, 4, 0x80
    )  # fmt: skip


def test_a_program_with_other_creatures() -> None:
    image = program({20: TROLL})
    with pytest.raises(InvalidDataError, match="another version"):
        read_monsters(program({}, FIRST[1:]))
    with pytest.raises(InvalidDataError, match="ends within"):
        read_monsters(image[:-10])
    start = image.index(struct.pack("<16H", *FIRST))
    moved = image[: start + 62] + b"\1" + image[start + 63 :]
    with pytest.raises(InvalidDataError, match="isn't where"):
        read_monsters(moved)


# -- what is said of them --------------------------------------------------------------------


def listed(
    tmp_path: Path, kinds: Mapping[int, tuple[int, ...]], **known: object
) -> dict[int, Thing]:
    """What the list says of these *kinds*, and of no others unless they are *drawn*."""
    path = tmp_path / "U8.EXE"
    path.write_bytes(program(kinds))
    given = {"names": {}, "classes": {}, "drawn": kinds, "moves": None}
    given |= {"people": (), "eggs": (), **known}
    maps = {n: MapInfo(str(n), f"Map {n}", {"map_num": n}) for n in (3, 5)}
    return dict(monster_things(path, maps=maps, **given))  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("shape", "kind", "said"),
    [
        (20, (5,) * 11, {
            "health": "5", "damage": "5", "armour": 5, "dexterity": "5", "side": None,
        }),
        (20, (0, 0, 0, 0, 0, 9, 0, 0x21, 0, 0, 0), {
            "damage": "0 to 9", "side": "townspeople", "in_a_fight_against": "the Avatar",
        }),
        (20, (0, 0, 0, 0, 0, 9, 0, 0xC2, 1, 0x86, 0x0A), {
            "side": "the Avatar", "wanders_in_a_fight": True,
            "in_a_fight_against": "monsters (side 4), monsters (side 8)",
            "hits_with": "cuts, blunt blows, piercing blows", "immune_to": "blades, fire",
        }),
        # One that doesn't hit hits with nothing.
        (20, (0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0x30), {
            "undead": True, "hits_with": None, "immune_to": "everything but magic",
            "not_fooled_by": "feigned death",
        }),
        (20, (0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0xC2), {
            "immune_to": "blades, the Slayer's killing blow",
            "takes_half_damage": "but from fire, falls and lava",
            "hard_to_interrupt": True,
        }),
        (96, (), {"not_fooled_by": "feigned death"}),
        (413, (), {"special": "explodes next to the Avatar", "undead": None}),
    ],
)  # fmt: skip
def test_what_a_kind_is_like(
    shape: int, kind: tuple, said: dict, tmp_path: Path
) -> None:
    thing = listed(tmp_path, {shape: kind})[shape]
    details = dict(thing.details)
    assert {name: details.get(name) for name in said} == said


def test_what_they_are_called_and_where_they_are(tmp_path: Path) -> None:
    """By the game, by titan, or by the one there is of a kind with no health of its own."""
    one = (1, 1, 1, 1, 3, 8)
    kinds = {1: TROLL, 20: TROLL, 21: one, 22: one, 200: TROLL, 83: TROLL, 377: TROLL}
    person = lambda shape, name, place="3": Thing(  # noqa: E731
        shape, name, role="person", map=place
    )
    egg = Thing(14, "monster egg", role="egg", details={"monster": 20})
    found = listed(
        tmp_path, kinds, drawn=set(kinds) - {377},
        names={83: "troll"}, classes={20: "OGRE", 22: "KITH", 83: "TROLL"},
        moves=_moves(tmp_path),
        people=[
            person(20, "Bo"), person(21, "Ann", "5"), person(22, "Cy"), person(22, "Di"),
            person(83, "Ed", ""),
        ],
        eggs=[(5, egg), (3, egg), (5, Thing(13, "egg", role="egg"))],
    )  # fmt: skip
    assert [(n, thing.name, thing.note) for n, thing in found.items()] == [
        (20, "OGRE", "health 150 to 225, damage 10 to 28"),
        (21, "Ann", "damage 3 to 8"),
        (22, "KITH", "damage 3 to 8"),
        (83, "troll", "health 150 to 225, damage 10 to 28"),
        (200, "sorcerer", "health 150 to 225, damage 10 to 28"),
    ]
    where = {
        n: [thing.details.get(w) for w in ("standing_there", "brought_by", "maps")]
        for n, thing in found.items()
    }
    assert where == {
        20: [1, 2, "Map 3, Map 5"], 21: [1, None, "Map 5"], 22: [2, None, "Map 3"],
        83: [None] * 3, 200: [None] * 3,
    }  # fmt: skip
    assert "health" not in found[21].details and "dexterity" not in found[21].details
    # Standing, seen from the front; the others' moves aren't known.
    assert [thing.picture for thing in found.values()] == [
        (20, 43), (21, 0), (22, 0), (83, 0), (200, 0),
    ]  # fmt: skip


def _moves(folder: Path) -> Path:
    path = folder / "ANIM.DAT"
    path.write_bytes(u8_moves({20: {0: (10,), 2: (40, 41)}}, 1))
    return path


NAMES = {
    143: "obsidian coins", 592: "fire gem", 579: "oil flask", 766: "potion",
    **{shape: f"weapon {shape}" for shape in (540, 541, 542, 420, 419, 418, 417)},
}  # fmt: skip


@pytest.mark.parametrize(
    ("shape", "health", "leaves"),
    [
        (20, 150, []),
        (214, 100, [
            ("obsidian coins", "20 to 45, 50% of the time"),
            ("fire gem", "1 to 3, 33.3% of the time"),
        ]),
        # The poorest have one gem or two, and one flask if any.
        (357, 8, [
            ("obsidian coins", "1 to 3, 50% of the time"),
            ("fire gem", "1 to 2, 33.3% of the time"),
            ("oil flask", "1, 16.7% of the time"),
        ]),
        (120, 40, [("Torax ribs", "always")]),
        (96, 200, [
            ("fire gem", "1 to 3, 33.3% of the time"),
            ("daemon bone", "80% of the time"), ("daemon bone", "70% of the time"),
            ("daemon bone", "1 to 2, 75% of the time"),
        ]),
    ],
)  # fmt: skip
def test_what_they_leave(shape: int, health: int, leaves: list, tmp_path: Path) -> None:
    kind = (health, health, 0, 0, 0, 0, 0, 0, 0, 0, 0)
    thing = listed(tmp_path, {shape: kind}, names=NAMES)[shape]
    assert [(left.name, left.note) for left in thing.contents] == leaves


def test_the_weapons_they_leave(tmp_path: Path) -> None:
    """Each time there is one, none of the rest are tried half of the time."""
    found = listed(tmp_path, {574: (20, 40), 119: (20, 40)}, names=NAMES)
    guard, skeleton = (
        {left.name: left.details["chance_percent"] for left in found[n].contents}
        for n in (574, 119)
    )
    first = {"weapon 540": 7, "weapon 541": 4.8, "weapon 542": 2.8}
    assert first.items() <= guard.items()
    assert len([name for name in guard if name.startswith("weapon")]) == 7
    assert {**guard, "potion": 50} == skeleton


def test_what_a_sorcerer_casts_with(tmp_path: Path) -> None:
    things = listed(tmp_path, {200: (20, 40)}, names=NAMES)[200].contents
    [wand, empty] = [thing for thing in things if thing.name == "wand"]
    assert wand.note == "casts 3 to 6 times, 32% of the time"
    assert str(wand.details["one_of"]).startswith("ignite, extinguish")
    assert empty.note == "used up, 48% of the time" and "one_of" not in empty.details
