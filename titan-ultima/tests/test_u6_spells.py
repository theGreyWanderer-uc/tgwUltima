"""The spells in Ultima VI's program (titan.u6.spells), and what the list says of them
(titan.u6.type_list). The list itself is in test_types.py."""

from __future__ import annotations

import struct
from typing import Mapping

import pytest

from titan.errors import InvalidDataError
from titan.md.weapons import MD_WEAPONS
from titan.u6.spells import EFFECTS, Spell, read_spells, spell_names
from titan.u6.weapons import U6_WEAPONS

FIRST_NAME, SIZE = 0x1071, 0x3000
NUMBERS = [circle << 4 | spell for circle in range(8) for spell in range(10)]
WORDS = [f"{chr(letter)}w" for letter in range(ord("A"), ord("Z") + 1)]
REAGENTS = [f"herb {number}" for number in range(8)]


def spellbook(known: Mapping[int, tuple[str, str, int]] = {}) -> bytes:
    """A program's data with a name, letters for the words of power and the reagents (a bit for
    each) of these spells. The others are ``Spell 02`` and so on, ``A``, without reagents."""
    data = bytearray(SIZE)
    names = {0: "Create Food", 1: "Detect Magic"}
    names |= {number: f"Spell {number:02X}" for number in NUMBERS[2:]}
    names |= {number: name for number, (name, _, _) in known.items()}
    end = FIRST_NAME

    def put(table: int, texts: list[str]) -> None:
        nonlocal end
        for index, text in enumerate(texts):
            struct.pack_into("<H", data, table + 2 * index, end)
            data[end : end + len(text)] = text.encode("cp437")
            end += len(text) + 1

    put(0x0C24, [names.get(number, "") for number in range(128)])
    letters = {n: known[n][1] if n in known else "A" for n in NUMBERS}
    put(0x0AF0, [letters.get(number, "") for number in range(128)])
    put(0x0BF0, WORDS)
    put(0x0D24, REAGENTS)
    for number, (_, _, reagents) in known.items():
        data[0x0D44 + number] = reagents
    return bytes(data)


def test_the_spells_of_a_program() -> None:
    image = spellbook({0x16: ("Trap", "IJ", 0x12), 0x79: ("Tremor", "VPY", 0x89)})
    found = read_spells(b"\x90" * 48 + image)
    assert [spell.number for spell in found] == NUMBERS
    assert found[0] == Spell(0, "Create Food", "Aw", ())
    assert found[NUMBERS.index(0x16)] == Spell(
        0x16, "Trap", "Iw Jw", ("herb 1", "herb 4")
    )
    last = found[-1]
    assert (last.name, last.incantation, last.circle) == ("Tremor", "Vw Pw Yw", 8)
    assert last.reagents == ("herb 0", "herb 3", "herb 7")
    names = spell_names(image)
    assert len(names) == 80 and names[0x16] == "Trap" and names[0x15] == "Spell 15"


def test_a_text_can_be_the_end_of_another_one() -> None:
    """That is how the game has ``Trap``: it's the end of ``Detect Trap``."""
    image = bytearray(spellbook({0x02: ("Detect Trap", "WJ", 0)}))
    end = image.index(b"Trap\0")
    struct.pack_into("<H", image, 0x0C24 + 2 * 0x16, end)
    assert spell_names(bytes(image))[0x16] == "Trap"


def test_a_program_with_other_spells() -> None:
    image = spellbook()
    for other in (b"", b"no spells", image[2:], image[:0x1000] + bytes(200)):
        with pytest.raises(InvalidDataError, match="another version"):
            read_spells(other)
        assert spell_names(other) == {}
    with pytest.raises(InvalidDataError, match="ends within"):
        read_spells(image[: FIRST_NAME + 60])
    with pytest.raises(InvalidDataError, match="words of power"):
        read_spells(spellbook({5: ("Harm", "A?", 0)}))


def test_every_spell_says_what_it_does() -> None:
    assert list(EFFECTS) == NUMBERS
    for number, does in EFFECTS.items():
        said = str(does["description"])
        assert said[0].isupper() or said[0].isdigit(), number
        assert said.endswith(".") and ".." not in said and "  " not in said, number
        known = {"description", "cast_on", "range", "damage", "heals", "lasts"}
        assert does.keys() <= known | {"resisted_by"}, number
        assert "range" not in does or "cast_on" in does, number
        by = does.get("resisted_by", "intelligence")
        assert by in ("strength", "dexterity", "intelligence"), number


def test_the_other_tables_are_not_in_a_spellbook() -> None:
    """So that a made-up program can have both, one after the other."""
    for game in (U6_WEAPONS, MD_WEAPONS):
        first = game.damage.first
        assert struct.pack(f"<{len(first)}H", *first) not in spellbook()
