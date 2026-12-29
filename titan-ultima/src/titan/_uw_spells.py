"""The spells of the two Ultima Underworld games: their runes and circles, and what each one does.

``UW.EXE`` and ``UW2.EXE`` have a table of the spells, which titan finds by its first two lines.
Each line has the spell's runes, a number for its kind and one for which of that kind it is. What
those do only the program's code says, so that is written down here (:func:`effect`). The names are
in ``STRINGS.PAK``, and how much harm a missile does is in ``OBJECTS.DAT``. The layout of the table
is in ``reference/uw2/uw_spells.md``. What the code does is from the public project
``underworld-exhumed``; no code or text is from there.

Example::

    from titan._uw_spells import effect, read_spells

    for spell in read_spells(Path("C:/UW1/UW.EXE").read_bytes(), "uw1"):
        print(spell.circle, spell.incantation, effect(spell, "uw1").get("description"))
"""

from __future__ import annotations

__all__ = [
    "FIRST_NAME",
    "NAMES",
    "RUNES",
    "Spell",
    "effect",
    "icon",
    "missile",
    "read_spells",
    "rolled",
]

import struct
from dataclasses import dataclass
from typing import Mapping, NamedTuple, Optional

from titan.errors import InvalidDataError

RUNES = (
    "An Bet Corp Des Ex Flam Grav Hur In Jux Kal Lor "
    "Mani Nox Ort Por Quas Rel Sanct Tym Uus Vas Wis Ylem"
).split()
"""By their numbers, which are also the order of the rune stones among the objects."""
NAMES, FIRST_NAME = 6, 256
"""The block of the texts with the spells' names, and the place of the first one."""
_NO_RUNE = 0x18


class _Book(NamedTuple):
    first: bytes
    """The first two lines of the table."""
    spells: int
    in_circle: int


_BOOKS = {
    "uw1": _Book(bytes.fromhex("0078218310120502"), 53, 6),
    "uw2": _Book(bytes.fromhex("4097210118c80501"), 69, 8),
}

LIGHT, MOTION, ARMOUR, PROTECTION, HEALING, MISSILE, AREA, TARGET, MAKING = range(9)
MANA, OTHER, SPECIAL = 10, 11, 13
"""The kinds of spells."""


@dataclass(frozen=True)
class Spell:
    number: int
    circle: int
    """0 for the few without runes, which nobody can cast from the rune bag."""
    runes: tuple[str, ...]
    kind: int
    minor: int
    """Which of its kind, or how strong."""
    flags: int
    """How long it lasts, or what a spell on an area works on."""

    @property
    def incantation(self) -> str:
        return " ".join(self.runes)

    @property
    def mana(self) -> int:
        return 3 * self.circle

    @property
    def level(self) -> int:
        """The least level of experience that casting it takes."""
        return max(2 * self.circle - 1, 0)


def read_spells(program: bytes, game: str) -> list[Spell]:
    """The spells in *program*, the bytes of ``UW.EXE`` (*game* ``"uw1"``) or ``UW2.EXE``
    (``"uw2"``)."""
    book = _BOOKS[game]
    start = program.find(book.first)
    if start < 0:
        raise InvalidDataError(
            "titan doesn't find the spells in this program: it may be another version"
        )
    if len(program) < start + 4 * book.spells:
        raise InvalidDataError("the program ends within its spells")
    found = []
    for number in range(book.spells):
        kind, packed, minor = struct.unpack_from("<BHB", program, start + 4 * number)
        spoken = [packed >> shift & 31 for shift in (10, 5, 0)]
        runes = tuple(RUNES[rune] for rune in spoken if rune < len(RUNES))
        if len(runes) + spoken.count(_NO_RUNE) != len(spoken):
            raise InvalidDataError(f"spell {number} has a rune that isn't one")
        circle = number // book.in_circle + 1 if runes else 0
        found.append(Spell(number, circle, runes, kind >> 3, minor & 0x3F, minor >> 6))
    return found


# -- what they do ----------------------------------------------------------------------------

_LASTS = ("40 seconds to 2 minutes", "3 to 7 minutes", "9 to 28 minutes")
_LASTING_OTHERS = {0: 2, 7: 1, 8: 3, 11: 0}
"""The spells of the kind ``OTHER`` that last, and their numbers while they do."""
_ICONS = {
    "uw1": {LIGHT: 14, MOTION: -1, ARMOUR: 13, PROTECTION: 4, OTHER: 11},
    "uw2": {LIGHT: 20, MOTION: -1, ARMOUR: 19, PROTECTION: 5, OTHER: 17},
}
"""The image in ``SPELLS.GR`` that the first of each kind would have."""


def _lasts(spell: Spell) -> bool:
    if spell.kind == OTHER:
        return spell.minor in _LASTING_OTHERS
    return spell.kind in (LIGHT, MOTION, ARMOUR, PROTECTION)


def icon(spell: Spell, game: str) -> Optional[int]:
    """The image in ``SPELLS.GR`` that the game shows while *spell* lasts. The others have none."""
    if not _lasts(spell):
        return None
    minor = _LASTING_OTHERS[spell.minor] if spell.kind == OTHER else spell.minor
    return _ICONS[game][spell.kind] + minor


_Does = Mapping[str, object]
_Effects = Mapping[tuple[int, int], _Does]

_BY_MAGIC: _Does = {"resisted_by": "resistance to magic"}
_BY_FIRE: _Does = {"resisted_by": "resistance to magic or fire"}
_BY_POISON: _Does = {"resisted_by": "resistance to magic or poison"}
_BY_MISSILES: _Does = {"resisted_by": "resistance to magic or missiles"}
_AIMED: _Does = {"cast_on": "where the caster aims"}
_AHEAD: _Does = {"cast_on": "a creature ahead"}
_ON_A_CREATURE: _Does = {"cast_on": "a creature"}
_ON_A_THING: _Does = {"cast_on": "a thing"}
_ON_A_LOCK: _Does = {"cast_on": "a door or chest"}
_THERE = "within 2 squares of the spot 4 squares ahead"
_SKILLED = "as somebody with a skill of 45 would"
_ARMOUR_HELPS = "Armour takes away some of the damage."
_ENDS_SOFTLY = "When it ends, the caster falls slowly for a while."
_CONFUSED = "forget what they were doing and wander about."
_BLOWS = "Takes 3 off the score of whoever strikes at the caster, so fewer blows hit."
_BOULDERS = "8 to 24 boulders fall within 3 squares of the spot 5 squares ahead."
_ALL_CARRIED = "and all that the caster carries, runes too."

_BOTH: _Effects = {
    (MOTION, 1): {"description": "The caster jumps higher and further."},
    (MOTION, 2): {"description": "The caster falls slowly, and falling does no harm."},
    (MOTION, 3): {
        "description": "The caster floats and can rise and sink, but moves very slowly in the "
        f"air. {_ENDS_SOFTLY}"
    },
    (MOTION, 4): {"description": "The caster can walk on water."},
    (MOTION, 5): {
        "description": "The caster can fly, a little slower than on foot. "
        f"{_ENDS_SOFTLY}"
    },
    (PROTECTION, 1): {"description": _BLOWS},
    (PROTECTION, 2): {"description": "Creatures have to be closer to hear the caster."},
    (PROTECTION, 3): {"description": "Creatures have to be closer to see the caster."},
    (PROTECTION, 4): {
        "description": "Creatures have to be much closer to see the caster."
    },
    (PROTECTION, 5): {
        "description": "Arrows, bolts, stones and magic arrows do the caster no harm."
    },
    (PROTECTION, 6): {"description": "Fire does the caster no harm."},
    (MISSILE, 1): {
        "description": f"Shoots a magic arrow. {_ARMOUR_HELPS}",
        **_AIMED,
        **_BY_MISSILES,
    },
    (MISSILE, 2): {
        "description": f"Shoots lightning. {_ARMOUR_HELPS}",
        **_AIMED,
        **_BY_MAGIC,
    },
    (MISSILE, 3): {
        "description": f"Shoots a fireball. {_ARMOUR_HELPS}",
        **_AIMED,
        **_BY_FIRE,
    },
    (MISSILE, 4): {
        "description": f"Shoots acid. {_ARMOUR_HELPS}",
        **_AIMED,
        "resisted_by": "resistance to poison",
    },
    (MAKING, 1): {"description": "Makes food: one of seven kinds."},
    (MAKING, 4): {
        "description": "Calls a creature that fights for the caster. Which ones it can be "
        "depends on the caster's Casting skill."
    },
    (OTHER, 0): {
        "description": "All but the caster go half as fast, which makes the caster fast."
    },
    (OTHER, 6): {"description": "Ends poison."},
    (OTHER, 7): {
        "description": "The caster's eyes leave the body and can look around elsewhere."
    },
    (OTHER, 8): {"description": "The caster can reach things that are far away."},
    (OTHER, 9): {"description": _BOULDERS},
    (OTHER, 11): {"description": "Time stands still for all but the caster."},
}

_OWN: Mapping[str, _Effects] = {
    "uw1": {
        (PROTECTION, 1): {"description": f"In spite of its name it helps. {_BLOWS}"},
        (AREA, 1): {
            "description": f"Finds up to 12 hidden things {_THERE}, {_SKILLED}."
        },
        (AREA, 2): {
            "description": f"Lightning strikes up to 12 times {_THERE}.",
            "damage": "6 to 30",
            **_BY_MAGIC,
        },
        (AREA, 3): {
            "description": f"Up to 12 creatures {_THERE} {_CONFUSED}",
            **_BY_MAGIC,
        },
        (AREA, 4): {
            "description": f"Fire bursts up to 12 times {_THERE}, each time on a square and "
            "the four beside it.",
            "damage": "10 to 60",
            **_BY_FIRE,
        },
        (AREA, 5): {
            "description": "What it does isn't known: the program has only four spells of "
            "its kind, and this is the fifth."
        },
        (TARGET, 1): {
            "description": f"Makes a creature {_THERE} flee.",
            **_AHEAD,
            **_BY_MAGIC,
        },
        (TARGET, 2): {
            "description": f"Does 255 damage to an undead creature {_THERE}.",
            **_AHEAD,
            **_BY_MAGIC,
        },
        (TARGET, 3): {
            "description": f"Makes a creature {_THERE} the caster's friend, who fights on "
            "their side.",
            **_AHEAD,
            **_BY_MAGIC,
        },
        (TARGET, 4): {
            "description": f"Harms a creature {_THERE}.",
            "damage": "5 to 20",
            **_AHEAD,
            **_BY_POISON,
        },
        (TARGET, 5): {
            "description": f"Makes a creature {_THERE} stand still.",
            **_AHEAD,
            **_BY_MAGIC,
        },
        (MAKING, 3): {
            "description": "Lays a rune in front of the caster that nobody sees. The first "
            "creature that steps on it takes at least 3 damage, and at most 2 more than the "
            "caster's Casting skill. The caster is told where that was."
        },
        (OTHER, 1): {
            "description": "Tells in which direction the most creatures within 9 squares are."
        },
        (OTHER, 2): {
            "description": "The caster chooses a thing, and nothing happens to it: the "
            "program has nothing for this spell to do.",
            **_ON_A_THING,
        },
        (OTHER, 3): {
            "description": f"Finds and removes a trap, {_SKILLED}.",
            **_ON_A_THING,
        },
        (OTHER, 4): {
            "description": "Tells what a thing is and which magic is in it.",
            **_ON_A_THING,
        },
        (OTHER, 5): {
            "description": f"Picks a lock, {_SKILLED}.",
            **_ON_A_LOCK,
        },
        (OTHER, 10): {
            "description": "Takes the caster to where the moonstone lies, on any level."
        },
        (OTHER, 12): {
            "description": f"Destroys all things and creatures on the level {_ALL_CARRIED} "
            "Every level the caster goes to later is empty as well."
        },
        (OTHER, 13): {
            "description": "Does nothing: the program has nothing for this spell to do."
        },
    },
    "uw2": {
        (MOTION, 6): {
            "description": "The caster bounces off everything with full force."
        },
        (PROTECTION, 10): {
            "description": "Adds 10 to the caster's score when striking, and 1 more for every "
            "5 points of the Casting skill, so more blows hit."
        },
        (PROTECTION, 11): {
            "description": "Sharp weapons do more damage to creatures that bleed: three "
            "quarters more, and the more the higher the caster's Casting skill."
        },
        (MISSILE, 5): {
            "description": "Shoots a dart that finds its own way to a creature. "
            f"{_ARMOUR_HELPS}",
            **_AIMED,
            **_BY_MISSILES,
        },
        (AREA, 1): {
            "description": "Finds hidden things within 2 squares of the square ahead, "
            f"{_SKILLED}."
        },
        (AREA, 2): {
            "description": f"Lightning strikes up to 6 times {_THERE}.",
            "damage": "6 to 30",
            **_BY_MAGIC,
        },
        (AREA, 3): {
            "description": f"Up to 12 creatures {_THERE} {_CONFUSED}",
            **_BY_MAGIC,
        },
        (AREA, 4): {
            "description": f"Fire bursts up to 10 times {_THERE}, on 5 creatures at most.",
            "damage": "10 to 60",
            **_BY_FIRE,
        },
        (AREA, 5): {
            "description": f"Undead creatures {_THERE} flee. Those that flee already lose as "
            "much health as the caster's Casting skill, and a floating skull is destroyed. "
            "It has power over creatures who together have 10 times that skill in health."
        },
        (AREA, 6): {
            "description": "Harms every creature next to the caster: 15 damage, and 1 more "
            "for every 2 points of the Casting skill.",
            "cast_on": "all around",
            **_BY_MAGIC,
        },
        (AREA, 7): {
            "description": "Frost strikes up to 5 times next to the spot 3 squares ahead. It "
            "does twice the damage to what resists fire.",
            "damage": "10",
            "resisted_by": "resistance to magic or cold",
        },
        (TARGET, 0): {
            "description": "Harms a creature that can bleed: 10 damage, and 1 more for every "
            "2 points of the Casting skill.",
            **_ON_A_CREATURE,
        },
        (TARGET, 1): {
            "description": "Makes a creature flee.",
            **_ON_A_CREATURE,
            **_BY_MAGIC,
        },
        (TARGET, 2): {
            "description": "Does 255 damage to an undead creature. A liche loses half its "
            "health, and a floating skull is destroyed.",
            **_ON_A_CREATURE,
            **_BY_MAGIC,
        },
        (TARGET, 3): {
            "description": "Makes a creature friendly. Not everybody can be charmed.",
            **_ON_A_CREATURE,
            **_BY_MAGIC,
        },
        (TARGET, 4): {
            "description": "Harms a creature.",
            "damage": "5 to 20",
            **_ON_A_CREATURE,
            **_BY_POISON,
        },
        (TARGET, 5): {
            "description": "A creature can't move for a while, for longer the higher the "
            "caster's Casting skill. It does nothing to the undead.",
            **_ON_A_CREATURE,
            **_BY_MAGIC,
        },
        (TARGET, 6): {
            "description": "Harms a creature that can bleed: 110 damage, and 3 more for every "
            "point of the Casting skill.",
            **_ON_A_CREATURE,
        },
        (TARGET, 7): {
            "description": "Tells a creature's health, attacks and spells, and what it "
            "resists.",
            **_ON_A_CREATURE,
        },
        (TARGET, 8): {
            "description": "Removes a rune of flame or of stasis.",
            "cast_on": "a rune on the ground",
        },
        (TARGET, 9): {
            "description": "Makes a thing as good as new.",
            **_ON_A_THING,
        },
        (TARGET, 10): {
            "description": f"Finds and removes a trap, {_SKILLED}.",
            **_ON_A_THING,
        },
        (TARGET, 11): {
            "description": "Tells what a thing is and which magic is in it.",
            **_ON_A_THING,
        },
        (TARGET, 12): {
            "description": f"Picks a lock, {_SKILLED}.",
            **_ON_A_LOCK,
        },
        (TARGET, 13): {
            "description": f"Finds a trap, {_SKILLED}.",
            **_ON_A_THING,
        },
        (TARGET, 14): {
            "description": "Gives a magic thing more charges, or a weapon or a piece of "
            "armour an enchantment or a better one. What takes no more is destroyed: the "
            "higher the caster's level and Casting skill, the more it takes.",
            **_ON_A_THING,
        },
        (TARGET, 15): {
            "description": "Takes the caster to the other moonstone.",
            "cast_on": "a moonstone",
        },
        (MAKING, 2): {
            "description": "Lays a rune in front of the caster. It explodes when somebody "
            "touches it, the caster included.",
            "damage": "7 to 16",
            "resisted_by": "resistance to fire",
        },
        (MAKING, 3): {
            "description": "Lays a rune in front of the caster. Whoever touches it can't move "
            "for a while, the caster included.",
            **_BY_MAGIC,
        },
        (MAKING, 5): {
            "description": "Calls a demon, from an imp to a destroyer: the higher the "
            "caster's Casting skill, the stronger. It attacks the caster too."
        },
        (MAKING, 6): {
            "description": "Makes a satellite that circles around the caster and hits what is "
            "in its way."
        },
        (OTHER, 1): {
            "description": "Takes the caster 2 squares ahead, if there is room."
        },
        (OTHER, 2): {
            "description": "Gives back all health, and ends poison, visions, paralysis, "
            "drunkenness, hunger and tiredness."
        },
        (OTHER, 3): {
            "description": "A caster who was lost can see on the map again where they are."
        },
        (OTHER, 12): {
            "description": f"Destroys all things and creatures on the level {_ALL_CARRIED}"
        },
        (OTHER, 13): {"description": "Ends hunger."},
        (SPECIAL, 7): {
            "description": "Draws what is around the caster on the map, the further the "
            "higher their Casting skill."
        },
    },
}

_THINGS_ONLY: _Does = {"cast_by": "creatures and things only"}
_NOBODY: _Does = {"cast_by": "nobody: the program has it, but never uses it"}


def _unused(spell: Spell, game: str) -> bool:
    """The second game takes such high numbers for something else than a line of the table."""
    return game == "uw2" and not spell.runes


def effect(spell: Spell, game: str) -> dict[str, object]:
    """What *spell* does, in the words of the list of spells: ``description``, ``damage``,
    ``heals``, ``lasts`` and so on. How much harm its missile does isn't among them
    (:func:`missile`)."""
    if _unused(spell, game):
        return {**_NOBODY}
    kind, strength = spell.kind, spell.minor
    does: dict[str, object] = {}
    if kind == LIGHT:
        does["description"] = "Gives light, unless the caster carries a brighter one."
        does["brightness"] = strength
    elif kind == ARMOUR:
        does["description"] = (
            "Protects the caster's whole body. Of several such spells the best one counts."
        )
        does["protection"] = strength
    elif kind == HEALING:
        full = strength == 15
        does["description"] = f"Gives back {'all' if full else 'some'} health."
        does["heals"] = "all" if full else f"{strength} to {8 * strength}"
    elif kind == MANA:
        does["description"] = (
            f"Gives back some mana: {strength} to {strength + 3} sixteenths of the most the "
            "caster can have, and 1 more."
        )
    else:
        which = kind, strength
        does |= _OWN[game].get(which) or _BOTH.get(which, {})
    if _lasts(spell) and spell.flags < len(_LASTS):
        does["lasts"] = _LASTS[spell.flags]
    if not spell.runes:
        does |= _THINGS_ONLY
    if game == "uw2" and spell.circle > 3:
        does["fails_in"] = "Britannia"
    return does


_MISSILES = {1: 23, 2: 21, 3: 20, 4: 22, 5: 27}


def missile(spell: Spell, game: str) -> Optional[int]:
    """The object that *spell* sends off, whose damage is in ``OBJECTS.DAT``."""
    if _unused(spell, game):
        return None
    if spell.kind == MAKING and spell.minor == 6:
        return 30
    return _MISSILES.get(spell.minor) if spell.kind == MISSILE else None


def rolled(damage: int) -> str:
    """What becomes of a missile's *damage*: a six-sided die for every 6 of it, and one with as
    many sides as are left."""
    most = max(damage, 2)
    least = -(-most // 6)
    return f"{least} to {most}"
