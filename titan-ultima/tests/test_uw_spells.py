"""The spells in the programs of the two Ultima Underworld games (titan._uw_spells). The lists
themselves are in test_types.py."""

from __future__ import annotations

import struct
from pathlib import Path
from typing import Mapping

import pytest

from tests.test_pictures import _gr
from titan._uw_pictures import icon_numbers
from titan._uw_spells import RUNES, Spell, effect, icon, missile, read_spells, rolled
from titan.errors import InvalidDataError

FIRST = {"uw1": "0078218310120502", "uw2": "4097210118c80501"}
COUNT = {"uw1": (53, 48), "uw2": (69, 64)}
"""How many spells there are, and how many of them have runes."""
_NONE = 0x18

Line = tuple[int, str, int]
"""The kind of a spell, its runes, and which of its kind it is with how long it lasts."""


def spell_table(game: str, known: Mapping[int, Line] = {}) -> bytes:
    """A program with these spells. The first two are the game's own, and the others make light
    with ``An``, or without runes if they come last."""
    count, spoken = COUNT[game]
    table = b"".join(
        _line(*known.get(number, (0, "An" if number < spoken else "", 1)))
        for number in range(2, count)
    )
    return b"MZ" + bytes(500) + bytes.fromhex(FIRST[game]) + table + b"the end"


def _line(kind: int, runes: str, minor: int) -> bytes:
    numbers = [RUNES.index(rune) for rune in runes.split()]
    first, second, third = [*numbers, _NONE, _NONE, _NONE][:3]
    return struct.pack("<BHB", kind << 3 | 1, first << 10 | second << 5 | third, minor)


def _spell(kind: int, minor: int, *, flags: int = 0, circle: int = 1) -> Spell:
    runes = ("An",) if circle else ()
    return Spell(7, circle, runes, kind, minor, flags)


def test_the_spells_of_a_program() -> None:
    known = {24: (5, "Por Flam", 3), 34: (0, "Vas In Lor", 0x86), 49: (5, "", 4)}
    found = read_spells(spell_table("uw1", known), "uw1")
    assert [spell.number for spell in found] == list(range(53))
    assert found[0] == Spell(0, 1, ("In", "Lor"), 0, 3, 2)
    fireball, daylight, acid = found[24], found[34], found[49]
    assert (fireball.incantation, fireball.circle, fireball.kind) == ("Por Flam", 5, 5)
    assert (fireball.mana, fireball.level) == (15, 9)
    assert (daylight.incantation, daylight.minor, daylight.flags) == (
        "Vas In Lor",
        6,
        2,
    )
    assert (acid.incantation, acid.circle, acid.mana, acid.level) == ("", 0, 0, 0)
    assert [found[n].circle for n in (5, 6, 47, 48)] == [1, 2, 8, 0]


def test_the_second_game_has_more_to_a_circle() -> None:
    found = read_spells(spell_table("uw2"), "uw2")
    assert len(found) == 69 and found[0].incantation == "In Mani Ylem"
    assert [found[n].circle for n in (7, 8, 63, 64)] == [1, 2, 8, 0]


def test_a_program_with_other_spells() -> None:
    program = spell_table("uw1")
    for other in (b"", b"MZ no spells", spell_table("uw2")):
        with pytest.raises(InvalidDataError, match="another version"):
            read_spells(other, "uw1")
    with pytest.raises(InvalidDataError, match="ends within"):
        read_spells(program[:-20], "uw1")
    at = program.index(bytes.fromhex(FIRST["uw1"])) + 4 * 9
    odd = program[:at] + struct.pack("<BHB", 0, 25 << 10, 0) + program[at + 4 :]
    with pytest.raises(InvalidDataError, match="spell 9 has a rune"):
        read_spells(odd, "uw1")


KINDS: dict[str, dict[int, tuple[int, ...]]] = {
    # game: what kinds of spells there are, and which of each
    "uw1": {
        0: (3, 5, 6), 1: (1, 2, 3, 4, 5), 2: (2, 3, 5), 3: (1, 2, 3, 4, 5, 6), 4: (2, 4, 15),
        5: (1, 2, 3, 4), 6: (1, 2, 3, 4, 5), 7: (1, 2, 3, 4, 5), 8: (1, 3, 4), 10: (3, 9),
        11: tuple(range(14)),
    },
    "uw2": {
        0: (3, 5, 6), 1: (1, 2, 3, 4, 5, 6), 2: (2, 3, 5), 3: (1, 4, 5, 6, 10, 11),
        4: (2, 4, 15), 5: (1, 2, 3, 5), 6: (1, 2, 3, 4, 5, 6, 7),
        7: (0, 1, 2, 3, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15), 8: (1, 2, 3, 5, 6),
        11: (0, 1, 2, 3, 6, 7, 8, 9, 11, 12), 13: (7,),
    },
}  # fmt: skip
_WORDS = {"description", "cast_on", "damage", "heals", "lasts", "resisted_by"}
_WORDS |= {"brightness", "protection"}


@pytest.mark.parametrize("game", KINDS)
def test_every_spell_says_what_it_does(game: str) -> None:
    for kind, minors in KINDS[game].items():
        for minor in minors:
            does = effect(_spell(kind, minor), game)
            said = str(does["description"])
            assert said[0].isupper() or said[0].isdigit(), (kind, minor)
            assert said.endswith(".") and ".." not in said and "  " not in said, said
            assert does.keys() <= _WORDS, (kind, minor)
            assert ("lasts" in does) == (icon(_spell(kind, minor), game) is not None)
            assert (missile(_spell(kind, minor), game) is not None) == (
                kind == 5 or (kind, minor) == (8, 6)
            )


def test_what_a_spell_does() -> None:
    light = effect(_spell(0, 5, flags=2), "uw1")
    assert (light["brightness"], light["lasts"]) == (5, "9 to 28 minutes")
    skin = effect(_spell(2, 3, flags=1), "uw2")
    assert (skin["protection"], skin["lasts"]) == (3, "3 to 7 minutes")
    assert effect(_spell(1, 1), "uw1")["lasts"] == "40 seconds to 2 minutes"
    assert effect(_spell(4, 2), "uw1")["heals"] == "2 to 16"
    assert effect(_spell(4, 15), "uw1")["heals"] == "all"
    # The same number is another spell in the other game.
    own = [effect(_spell(11, 1), game)["description"] for game in KINDS]
    assert "creatures" in str(own[0]) and "2 squares ahead" in str(own[1])
    assert "In spite of its name" in str(effect(_spell(3, 1), "uw1")["description"])
    assert "In spite of its name" not in str(effect(_spell(3, 1), "uw2")["description"])


def test_where_a_spell_cannot_be_cast() -> None:
    """In the second game's Britannia only the first three circles work."""
    fails = [effect(_spell(4, 2, circle=n), "uw2").get("fails_in") for n in (3, 4)]
    assert fails == [None, "Britannia"]
    assert "fails_in" not in effect(_spell(4, 2, circle=8), "uw1")


def test_spells_without_runes() -> None:
    mana = effect(_spell(10, 3, circle=0), "uw1")
    assert "3 to 6 sixteenths" in str(mana["description"])
    assert mana["cast_by"] == "creatures and things only"
    # The second game has them in its table, but doesn't look there for such high numbers.
    acid = _spell(5, 4, circle=0)
    assert list(effect(acid, "uw2")) == ["cast_by"] and missile(acid, "uw2") is None
    assert missile(acid, "uw1") == 22


def test_what_a_missiles_damage_comes_to() -> None:
    assert [rolled(damage) for damage in (0, 2, 6, 7, 8, 28)] == [
        "1 to 2", "1 to 2", "1 to 6", "2 to 7", "2 to 8", "5 to 28",
    ]  # fmt: skip


def test_the_icons_of_spells_that_last(tmp_path: Path) -> None:
    lasting = [
        (1, 1),
        (3, 1),
        (11, 11),
        (11, 7),
        (11, 0),
        (11, 8),
        (2, 2),
        (0, 3),
        (0, 6),
    ]
    shown = {game: [icon(_spell(*one), game) for one in lasting] for game in KINDS}
    assert shown["uw1"] == [0, 5, 11, 12, 13, 14, 15, 17, 20]
    assert shown["uw2"] == [0, 6, 17, 18, 19, 20, 21, 23, 26]
    assert icon(_spell(5, 3), "uw1") is None and icon(_spell(11, 9), "uw1") is None
    # The set of icons has no numbers for the empty ones.
    assert icon_numbers(tmp_path) == {} == icon_numbers(None)
    (tmp_path / "SPELLS.GR").write_bytes(_gr(1, None, 2, 3))
    assert icon_numbers(tmp_path) == {0: 0, 2: 1, 3: 2}
