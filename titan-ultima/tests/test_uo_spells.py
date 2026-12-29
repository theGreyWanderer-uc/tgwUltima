"""The spells of Magery in Ultima Online (titan.uo.spells). The list itself is in test_types.py."""

from __future__ import annotations

import struct
from collections import Counter
from pathlib import Path
from typing import Mapping

import pytest

from titan.errors import InvalidDataError
from titan.uo.localization import UOCliloc
from titan.uo.spells import NAMES, Spell, effect, read_spells

REACTIVE_ARMOR, CLUMSY, WEAKEN, WATER_ELEMENTAL = 1044381, 1044382, 1044388, 1044444
BLACK_PEARL, SILK = 1044353, 1044360
TEXTS = {
    500000: "Hail",
    BLACK_PEARL: "Black Pearl",
    SILK: "Spider's Silk",
    REACTIVE_ARMOR: "Reactive Armour",
    CLUMSY: "Clumsiness",
    WEAKEN: "Weakness",
    WATER_ELEMENTAL: "Water",
}


def cliloc(texts: Mapping[int, str]) -> bytes:
    """A ``Cliloc.enu`` with these texts."""
    return bytes(6) + b"".join(
        struct.pack("<iBh", number, 0, len(text.encode())) + text.encode()
        for number, text in texts.items()
    )


@pytest.fixture
def spells() -> dict[int, Spell]:
    return {spell.number: spell for spell in read_spells({CLUMSY: "Clumsy"})}


def test_names_are_the_clients(tmp_path: Path) -> None:
    path = tmp_path / "Cliloc.enu"
    path.write_bytes(cliloc(TEXTS))
    entries = UOCliloc.from_file(path).entries
    found = read_spells({number: entry.text for number, entry in entries.items()})
    names = {spell.number: spell.name for spell in found}
    # Reactive Armor is the first of the texts, but the seventh of the spells.
    assert (names[1], names[7], names[8], names[64]) == (
        "Clumsiness", "Reactive Armour", "Weakness", "Water",
    )  # fmt: skip
    # What the file doesn't say is called as usual.
    assert (names[2], names[6], names[9]) == ("Create Food", "Night Sight", "Agility")
    assert found[6].reagents == ("Garlic", "Sulfurous Ash", "Spider's Silk")


@pytest.mark.parametrize("texts", [{}, {500000: "Hail"}, {CLUMSY: " "}])
def test_texts_without_spells(texts: dict[int, str]) -> None:
    with pytest.raises(InvalidDataError, match="no names of spells"):
        read_spells(texts)


def test_all_there_are(spells: dict[int, Spell]) -> None:
    assert [spell.name for spell in spells.values()] == list(NAMES)
    assert list(spells) == list(range(1, 65))
    assert set(Counter(spell.circle for spell in spells.values()).values()) == {8}
    assert len({spell.incantation for spell in spells.values()}) == 64
    pictures = [spell.picture for spell in spells.values()]
    assert pictures == list(range(0x8C0, 0x900))
    for spell in spells.values():
        does = effect(spell)
        assert str(does["description"]).endswith("."), spell.name
        assert 1 <= len(set(spell.reagents)) == len(spell.reagents) <= 4
        assert ("damage" in does) == ("damage_type" in does) or spell.control_slots
        # What is called stays for a while.
        assert "lasts" in does or not spell.control_slots


@pytest.mark.parametrize(
    ("number", "words", "reagents", "circle", "mana", "magery", "seconds", "slots"),
    [
        (1, "Uus Jux", "Blood Moss, Nightshade", 1, 4, 0.1, 0.5, 0),
        (18, "Vas Flam", "Black Pearl", 3, 9, 10.1, 1, 0),
        # Cast as fast as a spell of the third circle.
        (25, "Vas An Nox", "Garlic, Ginseng, Mandrake Root", 4, 11, 24.1, 1, 0),
        (32, "Kal Ort Por", "Black Pearl, Blood Moss, Mandrake Root", 4, 11, 24.1, 1.25, 0),
        # These two take longer, and more mana, than the others of the fifth.
        (33, "In Jux Hur Ylem", "Black Pearl, Mandrake Root, Nightshade", 5, 18, 38.1, 7.5, 2),
        (40, "Kal Xen", "Blood Moss, Mandrake Root, Spiders' Silk", 5, 18, 38.1, 7.5, 0),
        # uo.com's list has other reagents for these; the client asks for these.
        (35, "Kal In Ex", "Blood Moss, Garlic, Nightshade", 5, 14, 38.1, 1.5, 0),
        (38, "An Ex Por", "Garlic, Mandrake Root, Spiders' Silk", 5, 14, 38.1, 1.5, 0),
        (59, "An Corp", "Blood Moss, Garlic, Ginseng", 8, 50, 80.1, 2.25, 0),
        (64, "Kal Vas Xen An Flam", "Blood Moss, Mandrake Root, Spiders' Silk", 8, 50, 80.1, 2.25, 3),
    ],
)  # fmt: skip
def test_what_a_spell_takes(
    number: int, words: str, reagents: str, circle: int, mana: int, magery: float,
    seconds: float, slots: int, spells: dict[int, Spell],
) -> None:  # fmt: skip
    spell = spells[number]
    assert (spell.incantation, ", ".join(spell.reagents)) == (words, reagents)
    assert (spell.circle, spell.mana, spell.magery) == (circle, mana, magery)
    assert (spell.casting_time, spell.control_slots) == (seconds, slots)


def test_what_a_spell_does(spells: dict[int, Spell]) -> None:
    fireball = effect(spells[18])
    assert (fireball["damage"], fireball["damage_type"]) == ("26 to 31", "fire")
    assert (fireball["cast_on"], fireball["range"]) == ("someone", 10)
    assert effect(spells[22])["range"] == 11
    assert effect(spells[58])["lasts"] == "1 minute 30 seconds"
    # One can change what it answers without changing the spell.
    fireball.clear()
    assert effect(spells[18])["damage"] == "26 to 31"
