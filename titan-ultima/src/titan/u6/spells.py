"""The spells of Ultima VI: their names, words of power and reagents, and what each one does.

No file but ``GAME.EXE`` has them. The names, words and reagents are in tables there, which titan
finds by the first names. What a spell does only the program's code says, so that is written down
here (:data:`EFFECTS`). Where the tables are and what the code does is from the public project
``u6-decompiled``; no code or text is from there, and the names, words and reagents are read from
the player's own file.

Example::

    from titan._dos_program import program_image
    from titan.u6.spells import read_spells

    image = program_image(Path("C:/Ultima/Ultima6/GAME.EXE").read_bytes())
    for spell in read_spells(image):
        print(spell.circle, spell.name, spell.incantation, spell.reagents)
"""

from __future__ import annotations

__all__ = ["EFFECTS", "Spell", "read_spells", "spell_names"]

import struct
from dataclasses import dataclass
from typing import Mapping

from titan.errors import InvalidDataError

_FIRST_NAMES = b"Create Food\0Detect Magic\0"
_FIRST_NAME = 0x1071
"""Where they are in the program's data. All else is counted from the start of that."""
_LETTERS, _WORDS, _NAMES, _REAGENTS, _NEEDED = 0x0AF0, 0x0BF0, 0x0C24, 0x0D24, 0x0D44
"""Where each table is: the letters that stand for a spell's words of power, the words from A to
Z, the names of the spells and of the reagents (all of these are the places of texts), and a byte
for each spell with a bit for each reagent."""
_CIRCLES, _IN_CIRCLE, _ROOM = 8, 10, 16
"""A circle has room for more spells than there are."""


@dataclass(frozen=True)
class Spell:
    number: int
    """The circle, less one, in the upper four bits; which of its spells in the lower. A spell
    object or a charge has it as its quality."""
    name: str
    incantation: str
    reagents: tuple[str, ...]

    @property
    def circle(self) -> int:
        """Casting it takes as much magic, and at least that level."""
        return (self.number >> 4) + 1


def read_spells(image: bytes) -> list[Spell]:
    """The spells in the program *image* (:func:`titan._dos_program.program_image`)."""
    start = image.find(_FIRST_NAMES) - _FIRST_NAME

    def text(at: int) -> str:
        end = image.find(b"\0", start + at)
        if end < 0:
            raise InvalidDataError("the program ends within its spells")
        return image[start + at : end].decode("cp437")

    def texts(at: int, count: int) -> list[str]:
        places = struct.unpack_from(f"<{count}H", image, start + at)
        return [text(place) for place in places]

    first = struct.pack("<H", _FIRST_NAME)
    if start < 0 or image[start + _NAMES : start + _NAMES + 2] != first:
        raise InvalidDataError(
            "titan doesn't find the spells in this program: it may be another version"
        )
    room = _CIRCLES * _ROOM
    letters, names = texts(_LETTERS, room), texts(_NAMES, room)
    words, reagents = texts(_WORDS, 26), texts(_REAGENTS, 8)
    needed = image[start + _NEEDED :][:room]
    try:
        return [
            Spell(
                number,
                names[number],
                " ".join(words["ABCDEFGHIJKLMNOPQRSTUVWXYZ".index(c)] for c in spoken),
                tuple(n for bit, n in enumerate(reagents) if needed[number] >> bit & 1),
            )
            for number, spoken in enumerate(letters)
            if number % _ROOM < _IN_CIRCLE
        ]
    except ValueError:
        raise InvalidDataError("a spell has words of power that aren't any") from None


def spell_names(image: bytes) -> dict[int, str]:
    """What the program calls its spells, by their numbers; nothing if it has none."""
    try:
        return {spell.number: spell.name for spell in read_spells(image)}
    except InvalidDataError:
        return {}


# -- what they do ----------------------------------------------------------------------------

_ON_SOMEONE: dict[str, object] = {"cast_on": "someone", "range": 8}
_ON_A_THING: dict[str, object] = {"cast_on": "a thing", "range": 8}
_ON_A_LOCK: dict[str, object] = {"cast_on": "a door or chest"}
_ON_A_PLACE: dict[str, object] = {"cast_on": "a place", "range": 8}
_WIND: dict[str, object] = {"cast_on": "a place", "range": 7}
_AROUND: dict[str, object] = {"cast_on": "all around", "range": 7}
_IN_VIEW: dict[str, object] = {"cast_on": "all in view"}
_BY_INTELLIGENCE = {"resisted_by": "intelligence"}
_BY_STRENGTH = {"resisted_by": "strength"}
_NEAR_IT = "within 2 squares of a place"
_ON_ITS_WAY = "on the way to a place and beside it, 5 squares wide"
_FIRE = "twice as much if fire harms them most, nothing if it doesn't harm them"
_CURSED = "3 less strength, dexterity, intelligence and protection until it wears off"
_PROTECTED = "3 more protection until it wears off; webs, swamps and fields do nothing"

EFFECTS: Mapping[int, Mapping[str, object]] = {
    # -- the first circle
    0x00: {"description": "Makes 1 to 10 portions of meat for the caster."},
    0x01: {
        "description": "Tells whether a thing is magical, which potion it is, or which "
        "spell is in it.",
        "cast_on": "a thing",
    },
    0x02: {
        "description": "Tells whether a thing has a trap. The less intelligent the caster, "
        "the more often it says there is none.",
        "cast_on": "a thing",
    },
    0x03: {
        "description": "Ends sleep, poison, paralysis and charm.",
        **_ON_SOMEONE,
    },
    0x04: {
        "description": "Puts out a fire, candle or torch. The torch is gone then.",
        **_ON_A_THING,
    },
    0x05: {
        "description": "Harms someone.",
        "damage": "1 to 10",
        **_ON_SOMEONE,
        **_BY_INTELLIGENCE,
    },
    0x06: {
        "description": "Gives back some health.",
        "heals": "1 to 30",
        **_ON_SOMEONE,
    },
    0x07: {
        "description": "Brings the party to Lord British's castle, and its dead back to "
        "life, with all their health.",
    },
    0x08: {
        "description": "Lights a fire, candle or torch. A powder keg blows up soon after.",
        **_ON_A_THING,
    },
    0x09: {"description": "Gives light.", "lasts": "100 minutes"},
    # -- the second circle
    0x10: {
        "description": "Shows in the dark what is warm.",
        "lasts": "20 minutes",
    },
    0x11: {
        "description": "Shoots an arrow.",
        "damage": "1 to 10",
        **_ON_SOMEONE,
        "resisted_by": "dexterity",
    },
    0x12: {
        "description": "Poisons someone, unless poison does nothing to them.",
        **_ON_SOMEONE,
        **_BY_STRENGTH,
    },
    0x13: {
        "description": "Brings back the last thing that Vanish took away.",
        **_ON_A_PLACE,
    },
    0x14: {
        "description": "Puts someone to sleep, unless they never sleep.",
        **_ON_SOMEONE,
        **_BY_INTELLIGENCE,
    },
    0x15: {
        "description": "Uses a crank or lever from afar, or pushes a thing by a square.",
        **_ON_A_THING,
    },
    0x16: {"description": "Puts a trap on what has none.", **_ON_A_LOCK},
    0x17: {"description": "Opens a magic lock.", **_ON_A_LOCK},
    0x18: {"description": "Takes away a trap.", **_ON_A_LOCK},
    0x19: {
        "description": "Makes a common thing vanish. Reappear brings back the last one.",
        **_ON_A_THING,
    },
    # -- the third circle
    0x20: {"description": f"Someone has {_CURSED}.", **_ON_SOMEONE},
    0x21: {
        "description": "Takes away a field of fire, poison, sleep or energy.",
        **_ON_A_PLACE,
    },
    0x22: {
        "description": f"Burns someone: {_FIRE}.",
        "damage": "1 to 20",
        **_ON_SOMEONE,
    },
    0x23: {"description": "Gives light for longer than Light.", "lasts": "255 minutes"},
    0x24: {"description": "Puts a magic lock on what is closed.", **_ON_A_LOCK},
    0x25: {"description": f"Wakes all {_NEAR_IT}.", **_ON_A_PLACE},
    0x26: {
        "description": f"Puts to sleep all {_NEAR_IT}, but for those who never sleep.",
        **_ON_A_PLACE,
        **_BY_INTELLIGENCE,
    },
    0x27: {"description": "Shows a map of the surroundings, as a gem does."},
    0x28: {"description": f"Someone has {_PROTECTED}.", **_ON_SOMEONE},
    0x29: {
        "description": "The undead around flee.",
        **_AROUND,
        **_BY_INTELLIGENCE,
    },
    # -- the fourth circle
    0x30: {
        "description": "Turns a thing one can wear or hold into a fighter on the caster's "
        "side.",
        **_ON_A_THING,
    },
    0x31: {
        "description": "Brings a troll, giant rat, giant spider, giant bat or snake, which "
        "fights on the caster's side.",
    },
    0x32: {
        "description": "Leaves someone with 1 health.",
        **_ON_SOMEONE,
        **_BY_INTELLIGENCE,
    },
    0x33: {
        "description": "Puts a fire at a place, which harms whoever is in it: "
        f"{_FIRE}.",
        "damage": "1 to 30",
        **_ON_A_PLACE,
    },
    0x34: {"description": "Gives back all health.", "heals": "all", **_ON_SOMEONE},
    0x35: {"description": "Tells where the party is, as a sextant does."},
    0x36: {
        "description": f"Ends sleep, poison, paralysis and charm of all {_NEAR_IT}.",
        **_ON_A_PLACE,
    },
    0x37: {
        "description": "Puts a field at a place, which poisons whoever is in it.",
        **_ON_A_PLACE,
    },
    0x38: {
        "description": "Puts a field at a place, in which one falls asleep.",
        **_ON_A_PLACE,
    },
    0x39: {"description": "Turns the wind."},
    # -- the fifth circle
    0x40: {
        "description": "Puts a field at a place, which nobody can pass and nothing can be "
        "shot through.",
        **_ON_A_PLACE,
    },
    0x41: {
        "description": f"Burns all {_NEAR_IT}: {_FIRE}.",
        "damage": "1 to 20",
        **_ON_A_PLACE,
    },
    0x42: {
        "description": "Brings up to 8 swarms of insects, which fight on the caster's side.",
    },
    0x43: {
        "description": "Makes someone invisible until it wears off, but no slime and none of "
        "the largest creatures.",
        **_ON_SOMEONE,
    },
    0x44: {
        "description": "Strikes someone with lightning.",
        "damage": "1 to 30",
        **_ON_SOMEONE,
    },
    0x45: {
        "description": "Someone can't move until it wears off: the stronger they are, the "
        "sooner.",
        **_ON_SOMEONE,
    },
    0x46: {
        "description": "Takes something that someone has with them, and 5 karma.",
        **_ON_SOMEONE,
    },
    0x47: {
        "description": "Shows the invisible around, and takes off their rings of "
        "invisibility.",
        **_AROUND,
    },
    0x48: {"description": "Talks with someone dead.", "cast_on": "a body"},
    0x49: {"description": "Shows for a moment what is behind walls."},
    # -- the sixth circle
    0x50: {
        "description": "Someone fights on the caster's side until it wears off. Ends the "
        "charm of someone who is charmed.",
        **_ON_SOMEONE,
        **_BY_INTELLIGENCE,
    },
    0x51: {
        "description": "Makes another one of someone, on the same side.",
        **_ON_SOMEONE,
    },
    0x52: {
        "description": "The evil around are on nobody's side any more.",
        **_AROUND,
        **_BY_INTELLIGENCE,
    },
    0x53: {
        "description": f"Burns all {_ON_ITS_WAY}: {_FIRE}.",
        "damage": "1 to 20",
        **_WIND,
    },
    0x54: {
        "description": "10 to 30 hailstones fall around a place. Each does 1 damage to "
        "whom it hits.",
        "cast_on": "a place",
    },
    0x55: {
        "description": f"All {_NEAR_IT} have {_PROTECTED}.",
        **_ON_A_PLACE,
    },
    0x56: {
        "description": "Keeps everybody from casting spells.",
        "lasts": "20 minutes",
    },
    0x57: {
        "description": f"Poisons all {_ON_ITS_WAY}, unless poison does nothing to them.",
        **_WIND,
        **_BY_STRENGTH,
    },
    0x58: {"description": "Makes another one of a common thing.", **_ON_A_THING},
    0x59: {
        "description": "Puts webs at a place and the squares around it. Whoever isn't strong "
        "enough gets stuck there, but no giant spider.",
        "cast_on": "a place",
        "range": 7,
    },
    # -- the seventh circle
    0x60: {
        "description": "Lightning that goes on to whoever is nearest, friend or foe, up to "
        "6 times.",
        "damage": "1 to 30",
        **_ON_SOMEONE,
    },
    0x61: {
        "description": "Puts one of the spells in the caster's spellbook into a staff, which "
        "holds up to 10.",
        "cast_on": "a staff",
    },
    0x62: {
        "description": f"Harms all {_ON_ITS_WAY}.",
        "damage": "1 to 30",
        **_WIND,
    },
    0x63: {
        "description": "All around who aren't good flee, but for those that know no fear.",
        **_AROUND,
        **_BY_INTELLIGENCE,
    },
    0x64: {
        "description": "Brings the party to where the moonstone of a phase, 1 to 8, is "
        "buried.",
    },
    0x65: {
        "description": "Kills someone, but for those that death does nothing to.",
        **_ON_SOMEONE,
        **_BY_INTELLIGENCE,
    },
    0x66: {"description": f"All {_NEAR_IT} have {_CURSED}.", **_ON_A_PLACE},
    0x67: {
        "description": f"Makes all {_NEAR_IT} invisible until it wears off, but no slime "
        "and none of the largest creatures.",
        **_ON_A_PLACE,
    },
    0x68: {
        "description": "A dragon flies over each foe one sees.",
        "damage": "1 to 20",
        **_IN_VIEW,
    },
    0x69: {
        "description": "Sends out an eye that goes up to 41 squares and sees through walls.",
    },
    # -- the eighth circle
    0x70: {
        "description": "Everybody is gone for good but the Avatar and Lord British.",
        "cast_on": "the whole world",
    },
    0x71: {
        "description": f"Kills all {_ON_ITS_WAY}, but for those that death does nothing to.",
        **_WIND,
        **_BY_INTELLIGENCE,
    },
    0x72: {"description": "Makes the day as dark as night.", "lasts": "20 minutes"},
    0x73: {
        "description": f"All {_NEAR_IT} fight on the caster's side until it wears off. Ends "
        "the charm of those who are charmed.",
        **_ON_A_PLACE,
        **_BY_INTELLIGENCE,
    },
    0x74: {
        "description": f"Kills all {_NEAR_IT}, but for those that death does nothing to.",
        **_ON_A_PLACE,
        **_BY_INTELLIGENCE,
    },
    0x75: {
        "description": "Brings someone dead back to life, with 1 health. Below 98 karma they "
        "keep only as many percent of their experience as there is karma.",
        "cast_on": "a body",
    },
    0x76: {
        "description": "Turns the evil in view into slimes, but none that swim except "
        "alligators.",
        **_IN_VIEW,
        **_BY_INTELLIGENCE,
    },
    0x77: {
        "description": "Brings a daemon, which fights on the caster's side unless it resists.",
        **_BY_INTELLIGENCE,
    },
    0x78: {
        "description": "Time stands still for all but the party.",
        "lasts": "10 minutes",
    },
    0x79: {
        "description": "The earth shakes under the evil in view, but not under those that "
        "fly.",
        "damage": "1 to 30",
        **_IN_VIEW,
    },
}
"""What each spell does. ``range`` counts squares, and ``lasts`` the game's minutes. Who can
resist does so the more often, the higher that is and the lower the caster's intelligence."""
