"""The spells of Ultima VII in USECODE (titan.u7.spells). The lists themselves are in
test_types.py."""

from __future__ import annotations

import struct
from typing import Mapping, Sequence

import pytest

from titan.u7 import spells as known
from titan.u7.spells import (
    NAMES,
    REAGENTS,
    Spell,
    effect,
    page,
    read_spells,
    thrown,
)
from titan.u7.usecode import U7UsecodeFile
from titan.u7.usecode_analysis import U7UsecodeWorld

BOTH = ("bg", "si")


def script(
    function: int, *texts: str, calls: Sequence[int] = (), code: bytes = b"\x25"
) -> bytes:
    """A function with these texts, which only returns."""
    data = b"".join(text.encode("cp437") + b"\0" for text in texts)
    body = struct.pack("<H", len(data)) + data
    body += struct.pack(f"<{3 + len(calls)}H", 0, 0, len(calls), *calls) + code
    return struct.pack("<HH", function, len(body)) + body


def spell_scripts(said: Mapping[int, str]) -> bytes:
    """The scripts of these spells, and what each has the caster say."""
    return b"".join(script(0x640 + number, text) for number, text in said.items())


def _world(game: bytes, mod: bytes = b"") -> U7UsecodeWorld:
    world = U7UsecodeWorld()
    world.add_stream(U7UsecodeFile.from_bytes(game))
    if mod:
        world.add_stream(U7UsecodeFile.from_bytes(mod), patch=True)
    return world


def _spells(game: str, scripts: bytes, mod: bytes = b"") -> dict[int, Spell]:
    return {spell.number: spell for spell in read_spells(_world(scripts, mod), game)}


def test_the_spells_a_game_has_scripts_for() -> None:
    found = _spells("bg", spell_scripts({0: "@An Zu@", 9: "@An Nox@", 71: "An Tym@"}))
    assert list(found) == [0, 9, 71]
    awaken, cure, time_stop = found.values()
    assert (awaken.name, awaken.incantation) == ("Awaken", "An Zu")
    assert (awaken.circle, awaken.mana, awaken.level, awaken.reagents) == (0, 0, 0, ())
    assert (cure.name, cure.circle, cure.mana, cure.level) == ("Cure", 1, 1, 1)
    assert cure.reagent_names() == ("garlic", "ginseng")
    assert cure.reagent_names({4: "Knoblauch"}) == ("Knoblauch", "ginseng")
    assert (time_stop.incantation, time_stop.circle) == ("An Tym", 8)
    assert _spells("bg", script(0x400, "@An Zu@")) == {}


def test_serpent_isle_starts_with_the_first_circle() -> None:
    found = _spells("si", spell_scripts({0: "@In Mani Ylem@", 71: "@Ex Por@"}))
    food, imbalance = found.values()
    assert (food.name, food.circle, food.mana, food.level) == ("Create Food", 1, 1, 0)
    assert (imbalance.circle, imbalance.mana, imbalance.level) == (9, 9, 8)
    assert imbalance.reagent_names() == (
        "nightshade", "sulfurous ash", "bloodspawn", "serpent scale", "worm heart",
    )  # fmt: skip


@pytest.mark.parametrize(
    ("scripts", "said"),
    [
        (script(0x640, "Which one?", "@Do not touch!@", "@An Zu@", "@In Lor@"), "An Zu"),
        (script(0x640, "@An Zu, my friend@", "", "@@"), ""),
        (script(0x640), ""),
        # A mod's can be in a function that this one calls, if titan knows it.
        (script(0x640, "Zzz", calls=(0x900, 0xC45)) + script(0xC45, "@An Zu@"), "An Zu"),
    ],
)  # fmt: skip
def test_the_words_of_power_among_other_texts(scripts: bytes, said: str) -> None:
    assert _spells("bg", scripts)[0].incantation == said


def test_a_mods_own_spells() -> None:
    game = spell_scripts({1: "@Rel Hur@", 2: "@An Flam@", 3: "@Bet Ort@"})
    mod = spell_scripts({1: "@An Hur@", 2: "@An Flam@", 5: "@Kal Lor@"})
    mod += script(0x643, "@Bet Ort@", code=b"\x13\x25")
    found = _spells("bg", game, mod)
    assert found[1].incantation == "An Hur"
    # The second is the same again, and the fifth isn't there to be changed.
    assert {n: spell.changed for n, spell in found.items()} == {
        1: True, 2: False, 3: True, 5: False,
    }  # fmt: skip


@pytest.mark.parametrize("game", BOTH)
def test_everything_is_known_of_every_spell(game: str) -> None:
    assert len(NAMES[game]) == len(set(NAMES[game])) == len(REAGENTS[game]) == 72
    spells = read_spells(_world(spell_scripts(dict.fromkeys(range(72), "@In@"))), game)
    assert len(spells) == 72
    for spell in spells:
        does = effect(spell, game)
        assert str(does["description"]).endswith("."), spell.name
        assert len(spell.reagents) == len(spell.reagent_names())
        assert bool(spell.reagents) == bool(spell.circle)
    assert max(max(spell.reagents, default=0) for spell in spells) == (
        7 if game == "bg" else 10
    )
    # What comes back can be changed without changing the spell.
    does.clear()
    assert effect(spell, game)
    assert sum(thrown(spell, game) is not None for spell in spells) == 13
    # Nothing is said of a spell that isn't there.
    assert {*known._OWN[game], *known._THROWN[game]} <= set(NAMES[game])
    assert set(known._BOTH) <= set(NAMES["bg"]) & set(NAMES["si"])


def test_the_pages_of_the_spellbook() -> None:
    found = _spells("bg", spell_scripts({0: "", 71: ""})).values()
    assert [page(spell, "bg") for spell in found] == [(33, 0), (40, 8)]
    assert [page(spell, "si") for spell in found] == [(28, 0), (35, 8)]
