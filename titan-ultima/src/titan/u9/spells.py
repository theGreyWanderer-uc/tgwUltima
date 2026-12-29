"""The spells and rituals of Ultima IX: their words of power and reagents, and what each one does.

``static/misctext.flx`` has what the spellbook says of them, which :func:`read_spells` reads from
the player's own file: the names, the words of power, the reagents and what each ritual is for.
Everything else is only in ``u9.exe``, so it is written down here (:func:`effect`, :data:`PICTURES`).
How it was found is in ``reference/u9/spells/u9_spells_reference.md``.

A spell's number is its place in the spellbook of a saved game, which :mod:`titan.u9.npc` reads.

Example::

    from titan.u9.spells import effect, read_spells
    from titan.u9.text import U9TextArchive

    texts = U9TextArchive.from_file("static/misctext.flx").entries()
    for spell in read_spells({entry.index: entry.text for entry in texts}):
        print(spell.name, spell.incantation, spell.reagents, effect(spell).get("description"))
"""

from __future__ import annotations

__all__ = ["PICTURES", "RITUALS", "Spell", "effect", "read_spells"]

from dataclasses import dataclass
from typing import Mapping

from titan.errors import InvalidDataError

RITUALS = range(37, 46)
_LARGE_STONE = 47
"""46 is what happens when a spell fails."""

_NAMES, _RITUAL_NAMES, _RITUALS_ARE_FOR = 101, 113, 122
_WORDS, _NEEDED, _REAGENTS = 275, 311, 220
"""The texts' numbers, less those of the spells; and the first reagent's."""
_FIRST_WITH_REAGENTS = 5

_SHORT = ("BP", "BM", "MR", "SA", "GARLIC", "GINS", "NS", "SS")
"""What the lists of reagents call them, in the order of their names."""
_ELEMENTS = ("water", "earth", "air", "fire")
"""By the last two bits of a spell's number."""

_PAGES = (
    (1, 2, 3, 4),
    (5, 10, 7, 8),
    (9, 18, 11, 12),
    (17, 6, 15, 16),
    (29, 14, 19, 20),
    (21, 22, 23, 24),
    (13, 26, 27, 28),
    (25, 30, 31, 32),
    (33, 34, 35, 36),
)
"""The spells in each circle, as the spellbook shows them. The first are the linear ones."""

PICTURES: Mapping[int, int] = dict(
    enumerate(
        (
            654, 635, 638, 623, 617, 658, 642, 643, 618, 644, 639, 619,
            7010, 662, 627, 630, 616, 626, 620, 631, 656, 641, 629, 633,
            625, 640, 652, 646, 660, 659, 655, 632, 625, 645, 7011, 7012,
            684, 680, 682, 681, 685, 683, 686, 679, 678,
        ),
        start=1,
    )
)  # fmt: skip
"""The texture that the spellbook shows of each spell and ritual."""


@dataclass(frozen=True)
class Spell:
    number: int
    name: str
    incantation: str = ""
    reagents: tuple[str, ...] = ()
    """They go into the binding circle with the scroll, to put the spell in the spellbook."""
    purpose: str = ""
    """What the spellbook says of a ritual."""

    @property
    def is_ritual(self) -> bool:
        return self.number in RITUALS

    @property
    def for_creatures(self) -> bool:
        return self.number == _LARGE_STONE

    @property
    def circle(self) -> int:
        """0 for the linear spells, the rituals and what only creatures cast."""
        return next((n for n, page in enumerate(_PAGES) if self.number in page), 0)

    @property
    def mana(self) -> int:
        return 10 if self.for_creatures else 5 * self.circle

    @property
    def element(self) -> str:
        """What it belongs to, for those that are in one of the circles or linear."""
        belongs = any(self.number in page for page in _PAGES)
        return _ELEMENTS[self.number % 4] if belongs else ""


def read_spells(texts: Mapping[int, str]) -> list[Spell]:
    """The spells and rituals that *texts*, the entries of ``misctext.flx`` by their numbers, tell
    of. A file without a single name isn't the game's."""

    def text(number: int) -> str:
        return " ".join(texts.get(number, "").split())

    def name(number: int) -> str:
        # ``E - Stone``: earth is the element.
        before, dash, after = text(_NAMES + number).partition(" - ")
        return after if dash and len(before) == 1 else before + dash + after

    def reagents(number: int) -> tuple[str, ...]:
        if number < _FIRST_WITH_REAGENTS:
            return ()
        short = filter(None, map(str.strip, text(_NEEDED + number).split(",")))
        return tuple(
            text(_REAGENTS + _SHORT.index(one.upper())) or one
            if one.upper() in _SHORT
            else one
            for one in short
        )

    found = [
        Spell(n, name(n), text(_WORDS + n), reagents(n))
        for page in _PAGES
        for n in page
    ]
    found += [
        Spell(n, text(_RITUAL_NAMES + n), purpose=text(_RITUALS_ARE_FOR + n))
        for n in RITUALS
    ]
    if not any(spell.name for spell in found):
        raise InvalidDataError("this file has no names of spells")
    found.append(Spell(_LARGE_STONE, found[0].name))  # it has the small one's name
    return sorted(found, key=lambda spell: spell.number)


# -- what they do ----------------------------------------------------------------------------

_Does = Mapping[str, object]

_CASTER: _Does = {"cast_on": "the caster"}
_SOMEONE: _Does = {"cast_on": "someone"}
_A_PLACE: _Does = {"cast_on": "a place"}
_A_THING: _Does = {"cast_on": "a thing"}
_PERSON_OR_PLACE: _Does = {"cast_on": "someone or a place"}
_THING_OR_PLACE: _Does = {"cast_on": "a thing or a place"}


def _harms(least: int, most: int, kind: str = "") -> _Does:
    damage = f"{least} to {most}" if least < most else f"{most}"
    return {"damage": damage, "damage_type": kind}


def _lasts(mana: str, from_a_scroll: str = "") -> _Does:
    """It costs *mana* for as long as it goes on, but nothing when a scroll casts it."""
    scroll = f"; from a scroll {from_a_scroll}" if from_a_scroll else ""
    return {"lasts": f"as long as the mana does, {mana}{scroll}"}


_EFFECTS: Mapping[int, _Does] = {
    1: {"description": "Throws a stone.", **_A_PLACE, **_harms(1, 3)},
    2: {
        "description": "A gust of wind blows light things in front of the caster away.",
        **_A_PLACE,
    },
    3: {
        "description": "Lights a torch, lantern, candle and the like. Works on cobwebs and "
        "binding circles too.",
        **_A_THING,
    },
    4: {
        "description": "Puts out a torch, lantern, candle and the like.",
        **_THING_OR_PLACE,
    },
    5: {
        "description": "Makes a reagent appear nearby. Which one depends on the ground there.",
        **_CASTER,
    },
    6: {"description": "Uses a thing from afar.", **_A_THING},
    7: {
        "description": "Gives light.",
        **_CASTER,
        **_lasts("1 a minute", "5 minutes"),
    },
    8: {"description": "Heals the caster.", "heals": 30, **_CASTER},
    9: {"description": "Puts up a barrier of crystal.", **_A_PLACE},
    10: {
        "description": "Strikes with a bolt of lightning.",
        **_PERSON_OR_PLACE,
        **_harms(22, 25, "lightning"),
    },
    11: {
        "description": "Burns those near the caster again and again.",
        **_CASTER,
        **_harms(5, 10, "fire"),
        **_lasts("1 every 2 seconds", "45 seconds"),
    },
    12: {"description": "Ends the caster's poison.", **_CASTER},
    13: {
        "description": "Drops a meteorite, which harms those near the place where it lands. "
        "There must be nothing above that place.",
        **_A_PLACE,
        **_harms(50, 55),
    },
    14: {
        "description": "Lets the caster look around away from the body, as a floating eye.",
        **_CASTER,
        **_lasts("1 every 2 seconds", "30 seconds"),
    },
    15: {
        "description": "Throws a ball of fire, which harms those near the place where it "
        "bursts and throws things about.",
        **_PERSON_OR_PLACE,
        **_harms(30, 35, "fire"),
    },
    16: {
        "description": "Hides the land in fog, and everyone loses sight of whom they were "
        "after.",
        **_CASTER,
        **_lasts("1 every 4 seconds"),
    },
    17: {
        "description": "Brings someone over to the caster's side. The Guardian can't be "
        "charmed.",
        **_SOMEONE,
        **_lasts("1 every 4 seconds", "15 seconds"),
    },
    18: {
        "description": "Shows where something invisible is near the caster.",
        **_CASTER,
        **_lasts("1 every 20 seconds", "45 seconds"),
    },
    19: {
        "description": "Gives a great light.",
        **_CASTER,
        **_lasts("1 a minute", "2 minutes"),
    },
    20: {
        "description": "Freezes someone, who can't do anything until the ice is gone.",
        "cast_on": "someone or a thing",
    },
    21: {
        "description": "Calls a skeleton or a zombie, which is on the caster's side at first.",
        **_THING_OR_PLACE,
        "lasts": "15 seconds on the caster's side",
    },
    22: {
        "description": "Lifts the caster straight up on a platform, as far as there is room.",
        **_CASTER,
    },
    23: {
        "description": "Sprays flames.",
        **_A_PLACE,
        **_harms(10, 15, "fire"),
    },
    24: {
        "description": "Gives the caster full health.",
        "heals": "everything",
        **_CASTER,
    },
    25: {
        "description": "Kills. Those with 100 health or more when well, and those who can't "
        "die, aren't harmed.",
        **_SOMEONE,
        **_harms(100, 100),
    },
    26: {
        "description": "Makes the caster invisible.",
        **_CASTER,
        **_lasts("1 a second", "45 seconds"),
    },
    27: {
        "description": "A ring of fire spreads from the caster and burns everyone it reaches "
        "once.",
        **_CASTER,
        **_harms(20, 35, "fire"),
    },
    28: {
        "description": "Lets the caster breathe under water. It takes mana only there.",
        **_CASTER,
        **_lasts("5 every 2 seconds", "1 minute under water"),
    },
    29: {
        "description": "Stops everything but the caster. The game can't be saved meanwhile.",
        **_CASTER,
        **_lasts("20 a second", "10 seconds"),
    },
    30: {"description": "Takes the caster to the place aimed at.", **_A_PLACE},
    31: {
        "description": "Calls a demon, which is on the caster's side at first.",
        **_A_PLACE,
        **_lasts("1 every 4 seconds"),
    },
    32: {
        "description": "A storm of frost around the caster.",
        **_CASTER,
        **_harms(5, 40, "cold"),
    },
    33: {
        "description": "The earth shakes, and harms one after another of those near the "
        "caster.",
        **_CASTER,
        **_harms(30, 50),
        "lasts": "20 seconds",
    },
    34: {
        "description": "Lightning from above strikes one after another of those near a place.",
        **_A_PLACE,
        **_harms(40, 45, "lightning"),
    },
    35: {
        "description": "A ring of fire spreads from the caster, fire strikes up to four times "
        "at those near, and a second ring follows.",
        **_CASTER,
        **_harms(35, 40, "fire"),
    },
    36: {
        "description": "Rain sears one after another of those near the caster. The game "
        "counts its harm as cold.",
        **_CASTER,
        **_harms(10, 85, "cold"),
        **_lasts("5 every 2 seconds", "30 seconds"),
    },
    _LARGE_STONE: {
        "description": "Throws a large stone.",
        "cast_by": "creatures only",
        "cast_on": "a thing",
        **_harms(10, 20),
    },
}


def effect(spell: Spell) -> dict[str, object]:
    """What *spell* does, in the words other games' lists use for the same: ``description``, and
    ``cast_on``, ``damage``, ``damage_type``, ``heals``, ``lasts`` and ``cast_by`` where they say
    something. Of a ritual there is only what the game's own text says."""
    if spell.is_ritual:
        return {"description": spell.purpose}
    return dict(_EFFECTS.get(spell.number, {}))
