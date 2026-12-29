"""The 64 spells of Magery in Ultima Online: their words of power and reagents, and what each one does.

A client knows little of its spells: ``Cliloc.enu`` has the names of the spells and reagents, which
:func:`read_spells` reads from the player's own file, and ``gumpart`` the pictures of the spellbook
(:attr:`Spell.picture`). What a spell does is up to the server, so it is written down here
(:func:`effect`), as it is on the official servers. That is from https://uo.com, the client's own
texts, and for how far and how long some spells reach from the server ServUO, of which only facts are
taken. Where these differ is in ``reference/uo/spells/uo_magery.md``. A server of another kind can
have rules of its own.

The other schools of magic aren't here.

A spell's number is the one the client asks the server for, from 1 on.

Example::

    from titan.uo.localization import UOCliloc
    from titan.uo.spells import effect, read_spells

    texts = UOCliloc.from_file("Cliloc.enu").entries
    for spell in read_spells({number: entry.text for number, entry in texts.items()}):
        print(spell.name, spell.incantation, spell.reagents, effect(spell).get("description"))
"""

from __future__ import annotations

__all__ = ["FIRST_PICTURE", "NAMES", "Spell", "effect", "read_spells"]

from dataclasses import dataclass
from typing import Mapping

from titan.errors import InvalidDataError

NAMES = (
    "Clumsy", "Create Food", "Feeblemind", "Heal",
    "Magic Arrow", "Night Sight", "Reactive Armor", "Weaken",
    "Agility", "Cunning", "Cure", "Harm",
    "Magic Trap", "Magic Untrap", "Protection", "Strength",
    "Bless", "Fireball", "Magic Lock", "Poison",
    "Telekinesis", "Teleport", "Unlock", "Wall of Stone",
    "Arch Cure", "Arch Protection", "Curse", "Fire Field",
    "Greater Heal", "Lightning", "Mana Drain", "Recall",
    "Blade Spirits", "Dispel Field", "Incognito", "Magic Reflection",
    "Mind Blast", "Paralyze", "Poison Field", "Summon Creature",
    "Dispel", "Energy Bolt", "Explosion", "Invisibility",
    "Mark", "Mass Curse", "Paralyze Field", "Reveal",
    "Chain Lightning", "Energy Field", "Flamestrike", "Gate Travel",
    "Mana Vampire", "Mass Dispel", "Meteor Swarm", "Polymorph",
    "Earthquake", "Energy Vortex", "Resurrection", "Summon Air Elemental",
    "Summon Daemon", "Summon Earth Elemental", "Summon Fire Elemental",
    "Summon Water Elemental",
)  # fmt: skip
"""In the order of their numbers, eight to a circle."""
FIRST_PICTURE = 0x8C0
"""The gump of the first spell in the spellbook; the others follow in the same order."""

_REAGENTS = (
    "Black Pearl",
    "Blood Moss",
    "Garlic",
    "Ginseng",
    "Mandrake Root",
    "Nightshade",
    "Sulfurous Ash",
    "Spiders' Silk",
)
_REAGENT_TEXT, _NAME_TEXT = 1044353, 1044381
"""Where the names are in the client's texts. Those of the spells begin with Reactive Armor."""
_REACTIVE_ARMOR = 7

_P, _B, _G, _I, _M, _N, _A, _S = range(len(_REAGENTS))
_WORDS: tuple[tuple[str, tuple[int, ...]], ...] = (
    ("Uus Jux", (_B, _N)),
    ("In Mani Ylem", (_G, _I, _M)),
    ("Rel Wis", (_I, _N)),
    ("In Mani", (_G, _I, _S)),
    ("In Por Ylem", (_A,)),
    ("In Lor", (_A, _S)),
    ("Flam Sanct", (_G, _A, _S)),
    ("Des Mani", (_G, _N)),
    ("Ex Uus", (_B, _M)),
    ("Uus Wis", (_M, _N)),
    ("An Nox", (_G, _I)),
    ("An Mani", (_N, _S)),
    ("In Jux", (_G, _A, _S)),
    ("An Jux", (_B, _A)),
    ("Uus Sanct", (_G, _I, _A)),
    ("Uus Mani", (_M, _N)),
    ("Rel Sanct", (_G, _M)),
    ("Vas Flam", (_P,)),
    ("An Por", (_B, _G, _A)),
    ("In Nox", (_N,)),
    ("Ort Por Ylem", (_B, _M)),
    ("Rel Por", (_B, _M)),
    ("Ex Por", (_B, _A)),
    ("In Sanct Ylem", (_B, _G)),
    ("Vas An Nox", (_G, _I, _M)),
    ("Vas Uus Sanct", (_G, _I, _M, _A)),
    ("Des Sanct", (_G, _N, _A)),
    ("In Flam Grav", (_P, _A, _S)),
    ("In Vas Mani", (_G, _I, _M, _S)),
    ("Por Ort Grav", (_M, _A)),
    ("Ort Rel", (_P, _M, _S)),
    ("Kal Ort Por", (_P, _B, _M)),
    ("In Jux Hur Ylem", (_P, _M, _N)),
    ("An Grav", (_P, _G, _A, _S)),
    ("Kal In Ex", (_B, _G, _N)),
    ("In Jux Sanct", (_G, _M, _S)),
    ("Por Corp Wis", (_P, _M, _N, _A)),
    ("An Ex Por", (_G, _M, _S)),
    ("In Nox Grav", (_P, _N, _S)),
    ("Kal Xen", (_B, _M, _S)),
    ("An Ort", (_G, _M, _A)),
    ("Corp Por", (_P, _N)),
    ("Vas Ort Flam", (_B, _M)),
    ("An Lor Xen", (_B, _N)),
    ("Kal Por Ylem", (_P, _B, _M)),
    ("Vas Des Sanct", (_G, _M, _N, _A)),
    ("In Ex Grav", (_P, _I, _S)),
    ("Wis Quas", (_B, _A)),
    ("Vas Ort Grav", (_P, _B, _M, _A)),
    ("In Sanct Grav", (_P, _M, _A, _S)),
    ("Kal Vas Flam", (_A, _S)),
    ("Vas Rel Por", (_P, _M, _A)),
    ("Ort Sanct", (_P, _B, _M, _S)),
    ("Vas An Ort", (_P, _G, _M, _A)),
    ("Kal Des Flam Ylem", (_B, _M, _A, _S)),
    ("Vas Ylem Rel", (_B, _M, _S)),
    ("In Vas Por", (_B, _I, _M, _A)),
    ("Vas Corp Por", (_P, _B, _M, _N)),
    ("An Corp", (_B, _G, _I)),
    ("Kal Vas Xen Hur", (_B, _M, _S)),
    ("Kal Vas Xen Corp", (_B, _M, _A, _S)),
    ("Kal Vas Xen Ylem", (_B, _M, _S)),
    ("Kal Vas Xen Flam", (_B, _M, _A, _S)),
    ("Kal Vas Xen An Flam", (_B, _M, _S)),
)
"""Words of power and reagents."""

_IN_CIRCLE = 8
_MANA = (4, 6, 9, 11, 14, 20, 40, 50)
_MAGERY = (0.1, 0.1, 10.1, 24.1, 38.1, 52.1, 66.1, 80.1)
"""What a spell of each circle takes, and the skill below which casting it always fails."""
_LONG = (33, 40)
"""Blade Spirits and Summon Creature take more mana and time than the rest of their circle."""
_ARCH_CURE = 25
_SLOTS: Mapping[int, int] = {33: 2, 58: 2, 60: 2, 61: 4, 62: 2, 63: 4, 64: 3}
"""How many control slots what a spell calls takes up; a character has a few for all pets."""


@dataclass(frozen=True)
class Spell:
    number: int
    name: str
    incantation: str
    reagents: tuple[str, ...]
    """One of each; a scroll takes none."""

    @property
    def circle(self) -> int:
        return (self.number - 1) // _IN_CIRCLE + 1

    @property
    def mana(self) -> int:
        return 18 if self.number in _LONG else _MANA[self.circle - 1]

    @property
    def magery(self) -> float:
        """The least skill it takes; from a scroll that of two circles lower."""
        return _MAGERY[self.circle - 1]

    @property
    def control_slots(self) -> int:
        """0 also for Summon Creature, of which no source says it."""
        return _SLOTS.get(self.number, 0)

    @property
    def casting_time(self) -> float:
        """In seconds."""
        circle = 3 if self.number == _ARCH_CURE else self.circle
        return 0.25 + 0.25 * circle + (6 if self.number in _LONG else 0)

    @property
    def picture(self) -> int:
        """The gump the spellbook shows of it."""
        return FIRST_PICTURE + self.number - 1


def read_spells(texts: Mapping[int, str]) -> list[Spell]:
    """The spells of Magery as *texts*, a client's own by their numbers, call them and their
    reagents. Texts without a single one aren't a client's."""

    def called(number: int, usual: str) -> str:
        return texts.get(number, "").strip() or usual

    def place(number: int) -> int:
        if number == _REACTIVE_ARMOR:
            return _NAME_TEXT
        return _NAME_TEXT + number - (number > _REACTIVE_ARMOR)

    if not any(texts.get(_NAME_TEXT + n, "").strip() for n in range(len(NAMES))):
        raise InvalidDataError("this file has no names of spells")
    reagents = [called(_REAGENT_TEXT + n, name) for n, name in enumerate(_REAGENTS)]
    return [
        Spell(n, called(place(n), name), words, tuple(reagents[r] for r in needed))
        for n, (name, (words, needed)) in enumerate(zip(NAMES, _WORDS), 1)
    ]


# -- what they do ----------------------------------------------------------------------------

_Does = Mapping[str, object]

_CASTER: _Does = {"cast_on": "the caster"}
_SOMEONE: _Does = {"cast_on": "someone", "range": 10}
_A_PLACE: _Does = {"cast_on": "a place", "range": 10}
_A_THING: _Does = {"cast_on": "a thing", "range": 10}
_A_FIELD: _Does = {"cast_on": "a place", "range": 15}
_RESISTED: _Does = {"resisted_by": "Resisting Spells"}
_A_WHILE: _Does = {"lasts": "6 seconds for every 5 Evaluating Intelligence"}
_CALLED: _Does = {"lasts": "4 seconds for each point of Magery"}
_UNTIL_AGAIN: _Does = {"lasts": "until cast again or death"}

_OVER = "the caster's Evaluating Intelligence is above the target's Resisting Spells"
_SHARED = "If there is more than one, they share twice the damage evenly. It finds the hidden, too."


def _harms(least: int, most: int, kind: str) -> _Does:
    return {"damage": f"{least} to {most}", "damage_type": kind}


def _lowers(what: str) -> _Does:
    return {
        "description": f"Lowers someone's {what} by 8%, and 1% more for every 10 points that "
        f"{_OVER}.",
        **_SOMEONE,
        **_A_WHILE,
    }


def _raises(what: str) -> _Does:
    return {
        "description": f"Raises someone's {what} by 1%, and 1% more for every 10 Evaluating "
        "Intelligence.",
        **_SOMEONE,
        **_A_WHILE,
    }


_EFFECTS: tuple[_Does, ...] = (
    # The first circle.
    _lowers("dexterity"),
    {"description": "Puts some food in the caster's backpack."},
    _lowers("intelligence"),
    {
        "description": "Heals someone, half as much again if it isn't the caster. It doesn't "
        "work on the poisoned.",
        "heals": "1 to 3, and 1 more for every 10 Magery",
        **_SOMEONE,
    },
    {
        "description": "Strikes with a small bolt of fire. Cast at the same target again and "
        "again, only the first does harm.",
        **_harms(14, 18, "fire"),
        **_SOMEONE,
    },
    {
        "description": "Lets someone see in the dark, the better the more Magery they have; "
        "below 10 it does nothing.",
        **_SOMEONE,
        "lasts": "until dawn",
    },
    {
        "description": "Adds 15 to the caster's physical resistance, and 1 more for every 20 "
        "Inscription, but takes 5 off that to fire, cold, poison and energy.",
        **_CASTER,
        **_UNTIL_AGAIN,
    },
    _lowers("strength"),
    # The second.
    _raises("dexterity"),
    _raises("intelligence"),
    {
        "description": "Ends poison, if it works: the chance is 110%, with 0.75% more for each "
        "point of Magery and 33% less for each level of the poison.",
        **_SOMEONE,
    },
    {
        "description": "Strikes with cold. It does half as much from 2 tiles away, and a "
        "quarter from farther.",
        **_harms(23, 29, "cold"),
        **_SOMEONE,
    },
    {
        "description": "Sets a trap on a container or the like, which burns the next to use it.",
        **_A_THING,
    },
    {
        "description": "Takes away a trap that Magic Trap has set, or the simple one of a "
        "chest. On uo.com it's called Remove Trap.",
        **_A_THING,
    },
    {
        "description": "Blows no longer interrupt the caster's spells, but physical "
        "resistance, Resisting Spells and the speed of casting are lower.",
        **_CASTER,
        **_UNTIL_AGAIN,
    },
    _raises("strength"),
    # The third.
    _raises("strength, dexterity and intelligence"),
    {
        "description": "Throws a ball of fire.",
        **_harms(26, 31, "fire"),
        **_SOMEONE,
    },
    {"description": "Locks a container, until Unlock opens it.", **_A_THING},
    {
        "description": "Poisons someone, whom neither spells nor bandages heal meanwhile. Its "
        "level goes by the mean of Magery and Poisoning: 1, or 2 from 65.1, 3 from 85.1 and 4 "
        "from 100. It is weaker from afar.",
        **_SOMEONE,
        **_RESISTED,
    },
    {
        "description": "Uses a thing from afar: opens a container or a door that isn't locked, "
        "or sets off a trap.",
        **_A_THING,
    },
    {
        "description": "Takes the caster to a place in sight.",
        "cast_on": "a place",
        "range": 11,
    },
    {
        "description": "Opens a lock that Magic Lock has closed, or with enough Magery that of "
        "a treasure chest up to level 3.",
        **_A_THING,
    },
    {
        "description": "Puts up a wall that nobody can pass.",
        **_A_FIELD,
        "lasts": "10 seconds",
    },
    # The fourth.
    {
        "description": "Ends the poison of all friends within 2 tiles of a place, more surely "
        "than Cure.",
        **_A_PLACE,
    },
    {
        "description": "Casts Protection on everyone in the caster's party within 3 tiles.",
        **_A_PLACE,
        **_UNTIL_AGAIN,
    },
    {
        "description": "Lowers strength, dexterity and intelligence, as Weaken, Clumsy and "
        "Feeblemind do. Between players it also takes 10 off the most that resistances can be.",
        **_SOMEONE,
        **_A_WHILE,
        **_RESISTED,
    },
    {
        "description": "Puts up a wall of fire, which burns those who stand in it every second.",
        "damage": 2,
        "damage_type": "fire",
        **_A_FIELD,
        "lasts": "4 seconds, and 1 more for every 2 Magery",
    },
    {
        "description": "Heals someone. It doesn't work on the poisoned.",
        "heals": "1 to 10, and 4 more for every 10 Magery",
        **_SOMEONE,
    },
    {
        "description": "Strikes with lightning, at once.",
        **_harms(30, 34, "energy"),
        **_SOMEONE,
    },
    {
        "description": f"Takes 40 mana from someone, and 1 more for each point that {_OVER}. "
        "It comes back afterwards.",
        **_SOMEONE,
        "lasts": "4 seconds",
        **_RESISTED,
    },
    {
        "description": "Takes the caster to where a rune was marked. A runebook or the key of "
        "a ship will do, too.",
        "cast_on": "a marked rune",
    },
    # The fifth.
    {
        "description": "Calls a whirl of blades, which attacks anyone within 6 tiles, the "
        "strongest fighters first.",
        "damage": "up to 15",
        **_A_PLACE,
        "lasts": "2 minutes",
    },
    {
        "description": "Takes away one tile of a field, or a gate that Gate Travel has opened.",
        "cast_on": "a field or gate",
        "range": 10,
    },
    {
        "description": "Gives the caster another name and look, but no other clothes.",
        **_CASTER,
        "lasts": "6 seconds for every 5 Magery",
    },
    {
        "description": "Throws spells back at who casts them, until its power is used up. It "
        "can't be renewed for 30 seconds. It adds 10 to the caster's resistance to fire, cold, "
        "poison and energy, but takes 25 off the physical one, 1 less for every 20 Inscription.",
        **_CASTER,
        "lasts": "until cast again",
    },
    {
        "description": "Strikes the mind with cold, after a moment. The damage goes by Magery "
        "and intelligence.",
        **_harms(40, 42, "cold"),
        **_SOMEONE,
    },
    {
        "description": "Keeps someone from moving, until they are harmed.",
        **_SOMEONE,
        "lasts": f"3 seconds for every 10 points that {_OVER}",
        **_RESISTED,
    },
    {
        "description": "Puts up a wall of poison, as strong as that of Poison.",
        **_A_FIELD,
        "lasts": "3 seconds, and 2 more for every 5 Magery",
    },
    {
        "description": "Calls some weaker creature, which obeys the caster.",
        "lasts": "4 seconds for each point of Magery, 8 minutes at most",
    },
    # The sixth.
    {
        "description": "Sends away a creature that was called. The more Magery its owner has, "
        "the more often it stays.",
        "cast_on": "a creature that was called",
        "range": 10,
    },
    {
        "description": "Strikes with a bolt of energy.",
        **_harms(51, 56, "energy"),
        **_SOMEONE,
    },
    {
        "description": "Strikes with an explosion, 2 seconds later.",
        **_harms(51, 56, "fire"),
        **_SOMEONE,
    },
    {
        "description": "Makes someone invisible.",
        **_SOMEONE,
        "lasts": "6 seconds for every 5 Magery",
    },
    {
        "description": "Marks a rune with the place where the caster stands, for Recall and "
        "Gate Travel. Some places can't be marked.",
        "cast_on": "a rune",
    },
    {
        "description": "Curses everyone within 2 tiles of a place, but doesn't change what "
        "their resistances can be. It finds the hidden, too.",
        **_A_PLACE,
        **_A_WHILE,
        **_RESISTED,
    },
    {
        "description": "Puts up a field that paralyzes those who enter it.",
        **_A_FIELD,
        "lasts": "3 seconds, and 1 more for every 3 Magery",
        **_RESISTED,
    },
    {
        "description": "Shows who is hidden near a place: always those that Invisibility "
        "hides, others by the caster's Magery and Detecting Hidden against their Hiding and "
        "Stealth.",
        **_A_PLACE,
    },
    # The seventh.
    {
        "description": f"Lightning strikes everyone within 2 tiles of a place. {_SHARED}",
        **_harms(64, 69, "energy"),
        **_A_PLACE,
    },
    {
        "description": "Puts up a field that nobody can pass.",
        **_A_FIELD,
        "lasts": "2 seconds, and 7 more for every 25 Magery",
    },
    {
        "description": "Strikes with a column of flame.",
        **_harms(64, 69, "fire"),
        **_SOMEONE,
    },
    {
        "description": "Opens a gate to where a rune was marked, which anyone can go through. "
        "Some places can't be reached.",
        "cast_on": "a marked rune",
        "lasts": "30 seconds",
    },
    {
        "description": f"Gives the caster 1 mana of someone else's for each point that {_OVER}.",
        **_SOMEONE,
        **_RESISTED,
    },
    {
        "description": "Sends away all creatures within 8 tiles of a place that were called, "
        "unless they resist.",
        **_A_PLACE,
    },
    {
        "description": f"Meteors strike everyone within 2 tiles of a place. {_SHARED}",
        **_harms(64, 69, "fire"),
        **_A_PLACE,
    },
    {
        "description": "Turns the caster into a creature from a list. Others see the caster as "
        "a criminal meanwhile.",
        **_CASTER,
        **_UNTIL_AGAIN,
    },
    # The eighth.
    {
        "description": "The earth shakes and takes about a third of the health of everyone "
        "nearby whom the caster can see. It finds the hidden, too.",
        **_harms(10, 100, "physical"),
    },
    {
        "description": "Calls a whirl of energy, which attacks anyone within 6 tiles, those "
        "with the most Magery and intelligence first.",
        "damage": "up to 26",
        **_A_PLACE,
        "lasts": "1 minute 30 seconds",
    },
    {
        "description": "Brings a player's ghost back to life.",
        "cast_on": "a ghost",
        "range": 1,
    },
    {
        "description": "Calls an air elemental, which rather casts spells than fights.",
        **_CALLED,
    },
    {
        "description": "Calls a daemon, which fights well and casts spells up to the seventh "
        "circle. It costs the caster much karma.",
        **_CALLED,
    },
    {
        "description": "Calls an earth elemental, which fights well, but casts no spells.",
        **_CALLED,
    },
    {
        "description": "Calls a fire elemental, which fights and casts spells better than "
        "those of air and water.",
        **_CALLED,
    },
    {
        "description": "Calls a water elemental, which both fights and casts spells.",
        **_CALLED,
    },
)


def effect(spell: Spell) -> dict[str, object]:
    """What *spell* does, in the words other games' lists use for the same: ``description``, and
    ``cast_on``, ``range`` (in tiles), ``damage``, ``damage_type``, ``heals``, ``lasts`` and
    ``resisted_by`` where they say something. The damage is about what 100 Evaluating
    Intelligence does to someone without any resistance; the caster's intelligence and
    Inscription add to it."""
    return dict(_EFFECTS[spell.number - 1])
