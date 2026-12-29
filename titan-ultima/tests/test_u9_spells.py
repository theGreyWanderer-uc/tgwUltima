"""The spells of Ultima IX in misctext.flx (titan.u9.spells). The lists themselves are in
test_types.py."""

from __future__ import annotations

from collections import Counter

import pytest

from titan.errors import InvalidDataError
from titan.u9.npc import SPELL_NAMES
from titan.u9.spells import PICTURES, RITUALS, Spell, effect, read_spells

SPELLS = range(1, 37)


def spell_texts() -> dict[int, str]:
    """A few of the entries of ``misctext.flx`` that the spellbook shows."""
    return {
        102: "E - Stone",
        109: "W - Light Heal",
        114: "E - Meteorite",
        154: "Spirit Speak",
        163: "To talk  with the dead. ",
        220: "Black Pearls",
        221: "Blood Moss",
        222: "Mandrake Root",
        224: "Garlic",
        227: "Spider's Silk",
        276: "Ylem Por",
        288: "Kal Jux Ylem",
        319: "Garlic, Gins, SS",
        324: "BM, MR, SA",
    }


def _read(texts: dict[int, str]) -> dict[int, Spell]:
    return {spell.number: spell for spell in read_spells(texts)}


def test_what_the_spellbook_says() -> None:
    found = _read(spell_texts())
    assert list(found) == [*SPELLS, *RITUALS, 47]
    stone, meteorite, talk = found[1], found[13], found[41]
    assert (stone.name, stone.incantation) == ("Stone", "Ylem Por")
    assert (stone.element, stone.circle, stone.mana) == ("earth", 0, 0)
    assert (meteorite.name, meteorite.incantation) == ("Meteorite", "Kal Jux Ylem")
    # A reagent without a name in the file keeps the short one.
    assert meteorite.reagents == ("Blood Moss", "Mandrake Root", "SA")
    assert found[8].reagents == ("Garlic", "Gins", "Spider's Silk")
    assert (talk.name, talk.is_ritual, talk.mana, talk.element) == (
        "Spirit Speak", True, 0, "",
    )  # fmt: skip
    assert effect(talk) == {"description": "To talk with the dead."}


def test_the_linear_spells_need_no_reagents() -> None:
    """The entries before the first list of reagents are other texts."""
    found = _read(spell_texts() | {312: "BP", 315: "Load game", 316: "BP, "})
    assert all(found[number].reagents == () for number in (1, 4, 37, 47))
    assert found[5].reagents == ("Black Pearls",)


def test_creatures_throw_a_stone_of_the_same_name() -> None:
    large = _read(spell_texts())[47]
    assert (large.name, large.mana, large.circle, large.element) == ("Stone", 10, 0, "")
    assert effect(large)["damage"] == "10 to 20"
    assert effect(large)["cast_by"] == "creatures only"


def test_a_name_may_have_a_dash_of_its_own() -> None:
    found = _read({102: "Stone", 103: "A - Gust - Wind", 104: "Set - Fire"})
    names = [found[number].name for number in (1, 2, 3)]
    assert names == ["Stone", "Gust - Wind", "Set - Fire"]


def test_a_file_without_spells() -> None:
    for texts in ({}, {2: "The gate is locked."}, {102: "  "}):
        with pytest.raises(InvalidDataError, match="no names of spells"):
            read_spells(texts)


def test_there_are_four_spells_in_a_circle() -> None:
    circles = Counter(Spell(number, "").circle for number in SPELLS)
    assert circles == dict.fromkeys(range(9), 4)
    # They aren't in the order of their numbers.
    by_circle = {n: Spell(n, "").circle for n in (5, 6, 13, 14, 25, 29, 36)}
    assert by_circle == {5: 1, 6: 3, 13: 6, 14: 4, 25: 7, 29: 4, 36: 8}
    assert Spell(29, "").mana == 20
    elements = Counter(Spell(number, "").element for number in SPELLS)
    assert elements == dict.fromkeys(("earth", "air", "fire", "water"), 9)


def test_something_is_known_of_every_spell() -> None:
    for number in (*SPELLS, 47):
        does = effect(Spell(number, ""))
        assert str(does["description"]).endswith("."), number
        assert does["cast_on"], number
        assert number in SPELL_NAMES
    assert set(PICTURES) == {*SPELLS, *RITUALS}


def test_what_lasts_costs_mana_or_time() -> None:
    lasts = {n: effect(Spell(n, "")).get("lasts") for n in SPELLS}
    assert lasts[7] == "as long as the mana does, 1 a minute; from a scroll 5 minutes"
    assert lasts[16] == "as long as the mana does, 1 every 4 seconds"
    assert lasts[33] == "20 seconds"
    assert lasts[1] is None


def test_what_is_said_can_be_changed_by_who_asks() -> None:
    effect(Spell(1, "")).clear()
    assert effect(Spell(1, ""))["damage"] == "1 to 3"
