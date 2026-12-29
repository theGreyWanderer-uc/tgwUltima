"""The spells of Ultima VIII in EUSECODE.FLX (titan.u8.spells). The list itself is in
test_types.py."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Mapping, Optional

import pytest

from tests.script_fixtures import u8_class, u8_says
from tests.test_u8_cached_state import state_flex
from titan.errors import InvalidDataError
from titan.u8.spells import SCHOOLS, Spell, effect, read_spells
from titan.u8.usecode_run import BARK, LOOK, USE, UsecodeClasses, UsecodeRunner

_BOOK_SHOWN = 0x6E
_SHAPE, _FRAME, _QUALITY, _QUANTITY = 0x0D, 0x0F, 0x11, 0x13
TOKENS, BOOKS, AIR_FOCI, FOCI = 746, 288, 396, 397
EARTHLY, FIERY = 395, 398

LOOKS: Mapping[int, tuple[int, Mapping[int, str]]] = {
    # shape: what its name goes by, and the names
    TOKENS: (_FRAME, {0: "Death Speak ", 8: "Call Quake ", 9: "Meteor Shower "}),
    BOOKS: (
        _QUALITY,
        {13: "Flame Bolt spellbook ", 81: "Confusion Blast ", 86: "Ethereal Travel ",
         93: "Divination ", 102: "Resurrection "},
    ),
    AIR_FOCI: (_FRAME, {0: "sextant focus ", 8: "Divination focus "}),
    FOCI: (_FRAME, {0: "wand ", 3: "rod ", 6: "staff ", 9: "talisman ", 12: "symbol "}),
    EARTHLY: (_FRAME, {0: " vial of blood", 6: " pile of bone shards"}),
    FIERY: (_FRAME, {0: "volcanic ash ", 2: "pumice "}),
}  # fmt: skip
READ = {
    13: " %%Flame Bolt~~ %A bolt of flame.* Runes:~ - In Ort Flam",
    16: " %Armor of Flames~~ %The Sorcerer",
}


def spell_usecode(
    looks: Mapping[int, tuple[int, Mapping[int, str]]] = LOOKS,
    read: Mapping[int, str] = READ,
) -> bytes:
    """An ``EUSECODE.FLX`` that names these things, and shows these texts of books."""
    classes = [b""] * (max(looks, default=0) + 1)
    for shape, (by, names) in looks.items():
        events = {LOOK: u8_says(names, by)}
        if shape == BOOKS:
            events[USE] = u8_says(read, _QUALITY, _BOOK_SHOWN)
        classes[shape] = u8_class(events)
    return state_flex([b"", bytes(4 + 13 * len(classes)), *classes])


def _classes(folder: Path, data: Optional[bytes] = None) -> UsecodeClasses:
    path = folder / "EUSECODE.FLX"
    path.write_bytes(spell_usecode() if data is None else data)
    return UsecodeClasses.from_file(path)


def _all(folder: Path) -> dict[int, Spell]:
    """Every spell there is, from a file that calls each by its number."""
    named = {n: f"No. {n}" for n in range(103)}
    looks = {TOKENS: (_FRAME, named), BOOKS: (_QUALITY, named)}
    texts = {n: f"%{name}~~" for n, name in named.items()}
    spells = read_spells(_classes(folder, spell_usecode(looks, texts)))
    assert all(spell.name == f"No. {spell.number}" for spell in spells)
    return {spell.number: spell for spell in spells}


def test_what_the_game_calls_them(tmp_path: Path) -> None:
    found = {spell.number: spell for spell in read_spells(_classes(tmp_path))}
    # Nothing makes the token of Meteor Shower, and nobody can cast Resurrection.
    assert list(found) == [0, 8, 13, 16, 81, 86, 93]
    talk, bolt, armour = found[0], found[13], found[16]
    confusion, travel, divination = found[81], found[86], found[93]
    assert (talk.name, talk.school, talk.incantation, talk.mana) == (
        "Death Speak", "necromancy", "Kal Wis Corp", (1, 1),
    )  # fmt: skip
    assert talk.reagents == ("vial of blood", "pile of bone shards")
    # The file says nothing of the bag and the key.
    assert talk.needs == "bag and Key of the Caretaker for the ritual"
    assert (bolt.name, bolt.school, bolt.incantation) == (
        "Flame Bolt", "sorcery", "In Ort Flam",
    )  # fmt: skip
    assert bolt.reagents == (
        "volcanic ash (Mesostel Pa)",
        "pumice (Perivolcan Ze)",
        "iron (Mesostel Ze)",
    )
    assert armour.name == "Armor of Flames"
    assert (confusion.name, confusion.needs) == ("Confusion Blast", "its spellbook")
    assert (travel.name, travel.reagents) == ("Ethereal Travel", ("5 x obelisk tip",))
    assert (divination.needs, divination.reagents) == ("sextant focus", ())


def test_what_a_focus_takes_and_holds(tmp_path: Path) -> None:
    spells = _all(tmp_path)
    ignite, douse, banish, blasts = (spells[n] for n in (10, 11, 20, 21))
    assert (ignite.mana, ignite.candles) == (
        (2, 3),
        "red at Aphelion, the others black",
    )
    assert (douse.candles, blasts.candles) == ("all black", "all red")
    assert douse.reagents == ("3 x pumice (Aphelion, Perivolcan Pa and Perivolcan Ze)",)
    assert ignite.needs == "wand, rod, staff or symbol"
    assert ignite.uses[-1] == "symbol 5 to 10 and one more for every 5 mana"
    assert banish.needs == "talisman or symbol"
    assert banish.uses == (
        "talisman 3 to 6 and one more for every 10 mana",
        "symbol 1",
    )
    assert blasts.uses == ("talisman 1, or 2 with at least 25 mana", "symbol 1")
    # The picture is the staff, or the talisman where a staff won't do.
    assert (ignite.picture, banish.picture) == ((FOCI, 6), (FOCI, 9))


def test_all_there_are(tmp_path: Path) -> None:
    spells = _all(tmp_path)
    schools = Counter(spell.school for spell in spells.values())
    assert [schools[school] for school in SCHOOLS] == [9, 12, 6, 9]
    assert len({spell.incantation for spell in spells.values()}) == len(spells)
    for spell in spells.values():
        assert 0 < spell.mana[0] <= spell.mana[1]
        assert str(effect(spell)["description"]).endswith(".")
        assert bool(spell.reagents) == (spell.school != "theurgy")
        assert bool(spell.candles) == bool(spell.uses) == (spell.school == "sorcery")
    # The pentagram knows a spell by what stands and lies on it.
    laid = [(s.candles, s.reagents) for s in spells.values() if s.candles]
    assert len(set(laid)) == len(laid)
    # Each token and each focus of theurgy looks different.
    for school in ("necromancy", "theurgy"):
        pictures = [s.picture for s in spells.values() if s.school == school]
        assert len(set(pictures)) == len(pictures)


def test_a_file_without_spells(tmp_path: Path) -> None:
    for looks in ({}, {10: (_FRAME, {0: "sack"})}):
        with pytest.raises(InvalidDataError, match="no names of spells"):
            read_spells(_classes(tmp_path, spell_usecode(looks)))


def test_what_a_thing_is_called_goes_by_what_it_is(tmp_path: Path) -> None:
    looks = {
        5: (_FRAME, {0: "candle", 3: "lit candle"}),
        6: (_QUALITY, {7: "letter"}),
        7: (_QUANTITY, {0: "coins", 1: "coin"}),
        8: (_SHAPE, {8: "door", 9: "tower door"}),
    }
    runner = UsecodeRunner(_classes(tmp_path, spell_usecode(looks)))
    assert runner.run(5, LOOK, 3) == [(BARK, "candle")]
    assert runner.run(5, LOOK, 0, frame=3) == [(BARK, "lit candle")]
    assert runner.run(5, LOOK, 0, frame=4) == []
    assert runner.run(6, LOOK, 7, quantity=1) == [(BARK, "letter")]
    assert runner.run(7, LOOK, 0) == [(BARK, "coins")]
    assert runner.run(7, LOOK, 0, quantity=1) == [(BARK, "coin")]
    assert runner.run(8, LOOK, 0) == [(BARK, "door")]
