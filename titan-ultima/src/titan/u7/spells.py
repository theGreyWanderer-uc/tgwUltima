"""The spells of Ultima VII, The Black Gate and Serpent Isle: their names, words of power and
reagents, and what each one does.

Both games have 72, eight to a circle. Spell *n* is the function ``0x640 + n`` of ``USECODE``, and
the first thing the caster says there is its words of power, which :func:`read_spells` reads from the
player's own file, or from a mod's. No file says the rest in a way titan could read:

- the names are drawn on the pages of the spellbook (``GUMPS.VGA``, :func:`page`);
- the reagents are a table in ``U7.EXE`` and ``SI.EXE`` with a bit for each, which Exult has too.
  :data:`REAGENTS` is the same table, so that installs without the programs have it;
- what a spell does (:func:`effect`) is written down here, from the scripts and from what the
  programs do for them, as the public project ``Ultima7_Decomp`` has it. No code or text is from
  there.

Example::

    from titan.u7.function_names import flavor_usecode
    from titan.u7.spells import read_spells

    for spell in read_spells(flavor_usecode(world), "bg"):
        print(spell.circle, spell.name, spell.incantation, spell.reagents)
"""

from __future__ import annotations

__all__ = ["NAMES", "REAGENTS", "Spell", "effect", "page", "read_spells", "thrown"]

from dataclasses import dataclass
from typing import Mapping, Optional

from titan.u7.usecode_analysis import U7UsecodeDefinition, U7UsecodeWorld

FIRST_FUNCTION = 0x640
IN_CIRCLE = 8

_WORDS = frozenset(
    "An Bet Corp Des Ex Flam Frio Grav Hur In Jux Kal Lor Mani Nox Oort Ort Por Quas Rel Sact "
    "Sanct Tym Uus Vas Wis Xen Ylem Zu".split()
)
"""The words of power, with the two that a spell of the game spells its own way."""

NAMES: Mapping[str, tuple[str, ...]] = {
    game: tuple(name for line in lines for name in line.split(", "))
    for game, lines in {
        "bg": (
            "Awaken, Weather, Douse, Fireworks, Glimmer, Help, Ignite, Thunder",
            "Create Food, Cure, Detect Trap, Great Douse, Great Ignite, Light, Locate, Awaken All",
            "Destroy Trap, Enchant, Fire Blast, Great Light, Mass Cure, Protection, Telekinesis, "
            "Wizard Eye",
            "Curse, Heal, Swarm, Protect All, Paralyze, Peer, Poison, Sleep",
            "Conjure, Lightning, Mark, Mass Curse, Recall, Reveal, Seance, Unlock Magic",
            "Charm, Dance, Dispel Field, Explosion, Great Heal, Invisibility, Fire Field, "
            "Mass Sleep",
            "Cause Fear, Clone, Fire Ring, Flame Strike, Magic Storm, Poison Field, Sleep Field, "
            "Tremor",
            "Create Gold, Death Bolt, Delayed Blast, Energy Field, Energy Mist, Mass Charm, "
            "Mass Might, Restoration",
            "Armageddon, Death Vortex, Mass Death, Invisible All, Resurrect, Summon, Swordstrike, "
            "Time Stop",
        ),
        "si": (
            "Create Food, Cure, Detect Trap, Great Douse, Great Ignite, Light, Locate, Telekinesis",
            "Awaken, Destroy Trap, False Coin, Cold Blast, Great Light, Heal, Mass Cure, Protection",
            "Chill, Curse, Enchant Missiles, Columna's Intuition, Protect All, Paralyze, Sleep, "
            "Translation",
            "Blink, Deter, Flash, Create Soul Prism, Mass Curse, Reveal, Transcribe, Unlock Magic",
            "Conjure, Dispel Field, Explosion, Great Heal, Invisibility, Mass Sleep, Summon Shade, "
            "Erstam's Surprise",
            "Betray, Dispel Illusion, Cause Fear, Fire Field, Fire Ring, Cold Strike, Create Ammo, "
            "Create Automaton",
            "Energy Field, Energy Mist, Mass Awaken, Mass Might, Poison Mist, Restoration, Vibrate, "
            "Lightning",
            "Create Ice, Mind Blast, Delayed Blast, Fetch, Invoke Snow Serpent, Serpent Bond, "
            "Fire Snake, Swordstrike",
            "Death Vortex, Mass Death, Invisible All, Spiral Missile, Stop Storm, Summon, Time Stop, "
            "Imbalance",
        ),
    }.items()
}
"""As the spellbook has them (it writes "Dispell Illusion")."""

REAGENT = 842
"""The shape of a reagent. Its frame says which one it is."""
_REAGENT_NAMES = (
    "black pearl", "bloodmoss", "nightshade", "mandrake root", "garlic", "ginseng",
    "spider silk", "sulfurous ash", "bloodspawn", "serpent scale", "worm heart",
)  # fmt: skip
"""By frame. Black Gate has the first eight."""
_NO_REAGENTS = (0,) * IN_CIRCLE
REAGENTS: Mapping[str, tuple[int, ...]] = {
    "bg": (
        *_NO_REAGENTS,
        0x38, 0x30, 0x44, 0x50, 0xC0, 0x80, 0x04, 0x30,
        0x82, 0x09, 0x81, 0x88, 0x38, 0xB0, 0x0B, 0xCF,
        0x94, 0x70, 0x0E, 0xB8, 0x44, 0x0C, 0x07, 0x45,
        0x48, 0x89, 0x0B, 0x9C, 0x0B, 0x82, 0xCE, 0x82,
        0x45, 0x1A, 0xD1, 0x8B, 0x78, 0x06, 0xC1, 0x64,
        0x1C, 0xEE, 0xC9, 0x83, 0x8E, 0x45, 0x61, 0x8A,
        0x48, 0x85, 0xCB, 0xC9, 0x8E, 0x4D, 0x29, 0x78,
        0xFF, 0x8E, 0x3E, 0x0F, 0xF0, 0x1A, 0x0D, 0x1A,
    ),
    "si": (
        0x038, 0x030, 0x044, 0x050, 0x0C0, 0x080, 0x004, 0x00B,
        0x030, 0x082, 0x084, 0x481, 0x088, 0x070, 0x038, 0x0B0,
        0x430, 0x094, 0x009, 0x011, 0x0B8, 0x044, 0x045, 0x0C9,
        0x00A, 0x050, 0x088, 0x2DA, 0x09C, 0x082, 0x041, 0x082,
        0x048, 0x0D1, 0x08B, 0x078, 0x006, 0x064, 0x0CE, 0x099,
        0x045, 0x01C, 0x01C, 0x4C1, 0x4C9, 0x483, 0x0A2, 0x2C8,
        0x0C9, 0x08E, 0x030, 0x029, 0x086, 0x078, 0x04B, 0x089,
        0x440, 0x185, 0x0CB, 0x00B, 0x652, 0x653, 0x098, 0x10D,
        0x08E, 0x13E, 0x00F, 0x187, 0x0D9, 0x05A, 0x01A, 0x784,
    ),
}  # fmt: skip
"""What each spell uses up, one of each: bit *n* is the reagent of frame *n*."""


@dataclass(frozen=True)
class Spell:
    number: int
    name: str
    incantation: str
    """``""`` if its script says no words of power."""
    circle: int
    """0 for the first eight of Black Gate, which belong to none."""
    mana: int
    level: int
    """What the caster has to have reached."""
    reagents: tuple[int, ...]
    """The frames of :data:`REAGENT`."""
    changed: bool = False
    """Whether a mod has its own script for it."""

    def reagent_names(self, known: Mapping[int, str] = {}) -> tuple[str, ...]:
        """What the reagents are called: as *known* has it, or as the game does."""
        return tuple(known.get(n) or _REAGENT_NAMES[n] for n in self.reagents)


def _texts(function: U7UsecodeDefinition) -> list[str]:
    record, data = function.record, function.stream.data
    start = record.data_offset
    texts = data[start : start + record.data_size].split(b"\0")
    return [text.decode("cp437") for text in texts]


def _body(function: U7UsecodeDefinition) -> bytes:
    record = function.record
    return function.stream.data[
        record.end_offset - record.func_size : record.end_offset
    ]


def _incantation(usecode: U7UsecodeWorld, function: U7UsecodeDefinition) -> str:
    """The first text made of words of power alone, here or in a function it calls."""
    called = [usecode.get_function(number) for number in function.record.externs]
    for script in (function, *filter(None, called)):
        for text in _texts(script):
            said = text.strip("@ ")
            if said and _WORDS.issuperset(said.split()):
                return said
    return ""


def read_spells(usecode: U7UsecodeWorld, game: str) -> list[Spell]:
    """The spells of *game* (``"bg"`` or ``"si"``) that *usecode* has a script for."""
    first = 0 if game == "bg" else 1
    found = []
    for number, name in enumerate(NAMES[game]):
        function = usecode.get_function(FIRST_FUNCTION + number)
        if function is None:
            continue
        before = usecode.get_function(FIRST_FUNCTION + number, original=True)
        needed, step = REAGENTS[game][number], number // IN_CIRCLE
        found.append(
            Spell(
                number,
                name,
                _incantation(usecode, function),
                circle=step + first,
                mana=step + first,
                level=step,
                reagents=tuple(
                    n for n in range(needed.bit_length()) if needed >> n & 1
                ),
                changed=before is not None and _body(before) != _body(function),
            )
        )
    return found


def page(spell: Spell, game: str) -> tuple[int, int]:
    """Its picture in the spellbook: the shape and frame in ``GUMPS.VGA``."""
    first = 33 if game == "bg" else 28
    return first + spell.number % IN_CIRCLE, spell.number // IN_CIRCLE


# -- what they do ----------------------------------------------------------------------------

_Does = Mapping[str, object]

_THROWN: Mapping[str, Mapping[str, int]] = {
    "bg": {
        "Fire Blast": 856, "Curse": 281, "Paralyze": 408, "Poison": 424, "Sleep": 72,
        "Lightning": 807, "Charm": 80, "Explosion": 78, "Death Bolt": 527,
        "Delayed Blast": 621, "Energy Mist": 399, "Death Vortex": 639, "Swordstrike": 287,
    },
    "si": {
        "Cold Blast": 856, "Curse": 281, "Paralyze": 408, "Sleep": 234, "Explosion": 32,
        "Betray": 31, "Energy Mist": 399, "Lightning": 807, "Mind Blast": 527,
        "Delayed Blast": 621, "Swordstrike": 287, "Death Vortex": 639, "Spiral Missile": 807,
    },
}  # fmt: skip


def thrown(spell: Spell, game: str) -> Optional[int]:
    """The shape a spell attacks with. ``WEAPONS.DAT`` says what a hit with it does."""
    return _THROWN[game].get(spell.name)


_SOMEONE: _Does = {"cast_on": "someone"}
_A_THING: _Does = {"cast_on": "a thing"}
_A_PLACE: _Does = {"cast_on": "a place"}
_PARTY: _Does = {"cast_on": "the party"}
_ENEMIES: _Does = {"cast_on": "everyone within 25 squares who isn't in the party"}

# The game's clock has 25 ticks to a minute. What wears off by chance does so with 5 in 1000 at
# each of them, or with 10 in 1000.
_A_WHILE: _Does = {"lasts": "8 minutes on average"}
_HALF_AS_LONG: _Does = {"lasts": "4 minutes on average"}
_UNTIL_LEFT: _Does = {"lasts": "until the party goes away"}
_CALLED: _Does = {"lasts": "40 minutes on average, then they turn on everyone"}

_PROTECTED = "harder to hit and safe from the sleep, charm, curses, poison and paralysis of a hit"
_CURSED = "takes 3 off strength, dexterity and intelligence"
_FIELDS = "a field of energy, fire, poison or sleep"
_NEVER: _Does = {"description": "Never works: it always fizzles."}


def _around(squares: int) -> dict[str, object]:
    return {"cast_on": f"everything within {squares} squares of a place"}


_BOTH: Mapping[str, _Does] = {
    "Awaken": {"description": "Wakes someone.", **_SOMEONE},
    "Create Food": {
        "description": "Puts a portion of food beside everyone in the party.",
        **_PARTY,
    },
    "Cure": {"description": "Ends poison and paralysis.", **_SOMEONE},
    "Detect Trap": {
        "description": "Makes the traps and trapped chests around the caster sparkle.",
        "range": "21, and 1 more for each level",
    },
    "Great Douse": {
        "description": "Puts out all torches, lamps and candles around the caster.",
        "range": 25,
    },
    "Great Ignite": {
        "description": "Lights all torches, lamps and candles around the caster.",
        "range": 25,
    },
    "Great Light": {"description": "Gives light.", "lasts": "3 hours 20 minutes"},
    "Mass Cure": {
        "description": "Ends the party's poison and paralysis.",
        **_PARTY,
    },
    "Protection": {
        "description": f"Makes someone {_PROTECTED}.",
        **_SOMEONE,
        **_A_WHILE,
    },
    "Protect All": {
        "description": f"Makes the party {_PROTECTED}.",
        **_PARTY,
        **_A_WHILE,
    },
    "Telekinesis": {
        "description": "Uses a thing from afar, as if the caster stood beside it.",
        "range": 30,
        **_A_THING,
    },
    "Curse": {
        "description": f"Curses someone, which {_CURSED}.",
        **_SOMEONE,
        **_A_WHILE,
    },
    "Mass Curse": {
        "description": f"Curses two in three of the caster's enemies, which {_CURSED}.",
        "cast_on": "everyone within 30 squares who isn't in the party",
        **_A_WHILE,
    },
    "Heal": {"description": "Gives back half the health someone has lost.", **_SOMEONE},
    "Great Heal": {
        "description": "Gives back all the health someone has lost.",
        **_SOMEONE,
    },
    "Paralyze": {
        "description": "Keeps someone from moving.",
        **_SOMEONE,
        **_HALF_AS_LONG,
    },
    "Sleep": {"description": "Puts someone to sleep.", **_SOMEONE, **_HALF_AS_LONG},
    "Mass Sleep": {
        "description": "Puts everyone around the party to sleep.",
        **_ENEMIES,
        **_HALF_AS_LONG,
    },
    "Lightning": {"description": "Strikes a place with lightning.", **_around(7)},
    "Reveal": {
        "description": "Shows everything invisible on the screen, and a little beyond it."
    },
    "Unlock Magic": {
        "description": "Opens the lock of a door that is locked by magic.",
        "cast_on": "a door",
    },
    "Dispel Field": {"description": f"Removes {_FIELDS}.", "cast_on": "a field"},
    "Explosion": {
        "description": "Sets off an explosion, which spares only the caster.",
        **_around(7),
    },
    "Invisibility": {"description": "Makes someone invisible.", **_SOMEONE, **_A_WHILE},
    "Invisible All": {
        "description": "Makes the party invisible.",
        **_PARTY,
        **_A_WHILE,
    },
    "Fire Field": {
        "description": "Makes a field of fire.",
        **_A_PLACE,
        "lasts": "4 minutes",
    },
    "Fire Ring": {
        "description": "Makes a ring of fire around a place, 5 squares wide.",
        **_A_PLACE,
        "lasts": "more than a minute",
    },
    "Cause Fear": {
        "description": "Makes everyone around the party flee who has more than 5 intelligence.",
        **_ENEMIES,
    },
    "Delayed Blast": {
        "description": "Sets off an explosion half a minute later, which spares only the caster.",
        **_around(7),
    },
    "Energy Field": {
        "description": "Makes a field of energy that nobody can pass.",
        **_A_PLACE,
        "lasts": "8 minutes",
    },
    "Energy Mist": {
        "description": "Makes a cloud of energy that spares only the caster.",
        **_around(3),
    },
    "Mass Might": {
        "description": "Doubles the party's strength, dexterity and intelligence, to 30 at most.",
        **_PARTY,
        **_A_WHILE,
    },
    "Death Vortex": {
        "description": "Makes a whirlwind that harms what is near it.",
        **_around(4),
    },
    "Mass Death": {
        "description": "Kills everyone around the party, but for those who can't die in the game. "
        "If there is anyone, the party is left with 2 health each.",
        **_ENEMIES,
    },
    "Swordstrike": {
        "description": "Strikes a place with blades, which spare only the caster.",
        **_around(6),
    },
}
_MASS_CHARM: _Does = {
    "description": "Makes two in three of the caster's enemies fight for the party.",
    **_ENEMIES,
    **_A_WHILE,
}
_CHARM: _Does = {
    "description": "Makes someone fight for the caster.",
    **_SOMEONE,
    **_A_WHILE,
}
_AWAKEN_ALL: _Does = {
    "description": "Wakes everyone around the caster.",
    "range": 25,
}

_OWN: Mapping[str, Mapping[str, _Does]] = {
    "bg": {
        "Weather": {
            "description": "Ends bad weather. If there is none, it begins to rain or snow."
        },
        "Douse": {"description": "Puts out a torch, lamp or candle.", **_A_THING},
        "Fireworks": {"description": "Shows fireworks, and does nothing else."},
        "Glimmer": {"description": "Gives light.", "lasts": "4 minutes"},
        "Help": {
            "description": "Takes the party to Lord British's castle and ends its poison, curses, "
            "charm and paralysis. Fails until the party has seen the stables of Trinsic.",
            **_PARTY,
        },
        "Ignite": {"description": "Lights a torch, lamp or candle.", **_A_THING},
        "Thunder": {"description": "Makes thunder, and does nothing else."},
        "Light": {"description": "Gives light.", "lasts": "20 minutes"},
        "Locate": {
            "description": "Says how far north or south and east or west of Lord British's castle "
            "the caster is."
        },
        "Awaken All": _AWAKEN_ALL,
        "Destroy Trap": {
            "description": "Removes the traps within 2 squares of a place, and those of locked "
            "chests within 2 squares of the caster.",
            **_A_PLACE,
        },
        "Enchant": {
            "description": "Turns arrows and bolts into magic ones.",
            "cast_on": "arrows or bolts",
        },
        "Fire Blast": {"description": "Throws fire at someone.", **_SOMEONE},
        "Wizard Eye": {
            "description": "Lets the player look around beyond the party for a short time."
        },
        "Swarm": {
            "description": "Calls 7 to 10 swarms of insects to fight for the party.",
            **_CALLED,
        },
        "Peer": {
            "description": "Shows the map of Britannia. With a sextant in the party and nothing "
            "overhead, it also shows where the party is."
        },
        "Poison": {
            "description": "Poisons someone, who loses 1 health every 8 minutes or so.",
            **_SOMEONE,
            "lasts": "80 minutes on average",
        },
        "Conjure": {
            "description": "Calls 1 to 7 animals to fight for the party, more and stronger ones "
            "with a higher level: birds, rabbits, rats, foxes, snakes, deer and wolves.",
            **_CALLED,
        },
        "Mark": {
            "description": "Makes a virtue stone remember the place where the caster is, for "
            "Recall. Fails in a ship or cart and inside the generators.",
            "cast_on": "a virtue stone",
        },
        "Recall": {
            "description": "Takes the party to the place a virtue stone remembers.",
            "cast_on": "a virtue stone",
        },
        "Seance": {
            "description": "Lets the caster talk with the dead of Skara Brae.",
            "lasts": "until midnight, or until 6 in the morning if it's after midnight",
        },
        "Charm": _CHARM,
        "Dance": {
            "description": "Makes everyone around the party dance who has 6 to 24 intelligence.",
            **_ENEMIES,
            "lasts": "2 to 3 minutes",
        },
        "Clone": {
            "description": "Makes a second one of someone, who fights on the same side.",
            **_SOMEONE,
        },
        "Flame Strike": {
            "description": "Puts a field of fire under each of the caster's enemies.",
            **_ENEMIES,
            "lasts": "1 to 2 minutes",
        },
        "Magic Storm": {
            "description": "Makes a storm whose lightning strikes one of the caster's enemies "
            "again and again.",
            "cast_on": "everyone within 45 squares who isn't in the party",
            "damage": 12,
            "damage_type": "lightning",
            "lasts": "3 minutes",
        },
        "Poison Field": {
            "description": "Makes a field that poisons who is in it.",
            **_A_PLACE,
            **_UNTIL_LEFT,
        },
        "Sleep Field": {
            "description": "Makes a field that puts to sleep who is in it.",
            **_A_PLACE,
            **_UNTIL_LEFT,
        },
        "Tremor": {
            "description": "Shakes the earth, so that everyone around the party stumbles and "
            "falls.",
            "cast_on": "everyone within 40 squares who isn't in the party",
        },
        "Create Gold": {
            "description": "Turns each lump of lead into 10 gold nuggets.",
            "cast_on": "lumps of lead",
        },
        "Death Bolt": {
            "description": "Kills someone who has less intelligence than the Avatar, but for those "
            "who can't die in the game.",
            **_SOMEONE,
        },
        "Mass Charm": _MASS_CHARM,
        "Restoration": {
            "description": "Gives the party back all its health and ends its poison and "
            "paralysis.",
            **_PARTY,
        },
        "Armageddon": {
            "description": "Kills everyone in the world but the Avatar, Lord British and Batlin.",
        },
        "Resurrect": {
            "description": "Brings someone back to life.",
            "cast_on": "a body",
        },
        "Summon": {
            "description": "Calls monsters of one kind to fight for the party, up to 7: "
            "skeletons, ghosts, mongbats, headlesses, mages, cyclopes, drakes, scorpions, "
            "gargoyles, trolls, a dragon or a liche.",
            **_CALLED,
        },
        "Time Stop": {
            "description": "Stops time for everyone but the party.",
            "lasts": "4 minutes",
        },
    },
    "si": {
        "Light": {"description": "Gives light.", "lasts": "27 minutes"},
        "Locate": {
            "description": "Says the name of the town or land the caster is in."
        },
        "Destroy Trap": {
            "description": "Removes the traps around a place, those of chests too.",
            "cast_on": "a place, and 5 squares and 1 more for each level around it",
        },
        "False Coin": {
            "description": "Makes five more piles of money like one, which are gone when the party "
            "goes away.",
            "cast_on": "gold coins, monetari, guilders or filari",
        },
        "Cold Blast": {
            "description": "Throws cold at someone, which the game counts as fire.",
            **_SOMEONE,
        },
        "Chill": {
            "description": "Keeps the heat of Furnace from harming the party.",
            **_PARTY,
            "lasts": "80 minutes, and 8 more for each level",
        },
        "Enchant Missiles": {
            "description": "Turns arrows and bolts into magic ones.",
            "cast_on": "arrows or bolts",
        },
        "Columna's Intuition": {
            "description": "Makes the traps and hidden triggers around the caster sparkle.",
            "range": 15,
        },
        "Translation": {
            "description": "Lets the Avatar read what is written in foreign letters.",
            "lasts": "6 hours 40 minutes",
        },
        "Blink": _NEVER,
        "Deter": _MASS_CHARM,
        "Flash": {
            "description": "Makes everyone around the party stumble and fall.",
            "cast_on": "everyone within 40 squares who isn't in the party",
        },
        "Create Soul Prism": {
            "description": "Turns a worm gem into an empty soul prism.",
            "cast_on": "a worm gem",
        },
        "Transcribe": {
            "description": "Writes the spell of a scroll into the party's spellbook. The scroll is "
            "gone then.",
            "cast_on": "a magic scroll",
        },
        "Conjure": {
            "description": "Calls 1 to 7 animals to fight for the party, more and stronger ones "
            "with a higher level: birds, rabbits, rats, foxes, deer, wolves and bears.",
            **_CALLED,
        },
        "Summon Shade": {
            "description": "Calls someone dead to talk with. Only two answer, each in one place, "
            "and only if the party has one of the old serpent artifacts.",
        },
        "Erstam's Surprise": {
            "description": "Makes everyone around the party flee, fall asleep or be poisoned, by "
            "chance.",
            "cast_on": "everyone within 30 squares who isn't in the party",
        },
        "Betray": _CHARM,
        "Dispel Illusion": {
            "description": "Removes the walls and snakes around the caster that aren't real.",
            "range": 25,
        },
        "Cold Strike": {
            "description": "Puts a field of blue fire under each of the caster's enemies.",
            **_ENEMIES,
            "lasts": "1 to 2 minutes",
        },
        "Create Ammo": {
            "description": "Makes arrows, or bolts if the party has more crossbows than bows: 8 "
            "for each level and up to 20 more, 99 at most. They are gone when the party goes away.",
        },
        "Create Automaton": {
            "description": "Makes a broken automaton work again.",
            "cast_on": "a broken automaton",
        },
        "Mass Awaken": _AWAKEN_ALL,
        "Poison Mist": {
            "description": "Makes a field that poisons who is in it.",
            **_A_PLACE,
            **_UNTIL_LEFT,
        },
        "Restoration": {
            "description": "Gives the party back all its health, also to those who are "
            "unconscious, and ends its sleep, poison and paralysis.",
            **_PARTY,
        },
        "Vibrate": {
            "description": "Shakes everything someone carries to the ground.",
            **_SOMEONE,
        },
        "Create Ice": {
            "description": "Makes a block of ice.",
            **_A_PLACE,
            "lasts": "8 minutes",
        },
        "Mind Blast": {
            "description": "Harms someone, and once more by as much as the Avatar has more "
            "intelligence. If the Avatar has less, that much harms the Avatar.",
            **_SOMEONE,
        },
        "Fetch": {
            "description": "Brings a very light thing to the caster, such as a key, a scroll or a "
            "potion.",
            **_A_THING,
        },
        "Invoke Snow Serpent": {
            "description": "Calls an ice worm to fight for the party.",
            **_CALLED,
        },
        "Serpent Bond": {
            "description": "Turns the Avatar into a snake, which leaves the party behind. When "
            "the Avatar turns back, the party returns. Fails in Petra's body.",
            "lasts": "12 minutes, and longer where there is no room to stand",
        },
        "Fire Snake": {
            "description": "Sends a snake of fire along the ground to a place, where it bursts. It "
            "spares the party.",
            **_around(5),
            "damage": "10 to 20",
            "damage_type": "fire, magic",
        },
        "Spiral Missile": {
            "description": "Strikes the caster's enemies with 6 to 9 bolts of lightning, each at "
            "one of them by chance.",
            **_ENEMIES,
        },
        "Stop Storm": {"description": "Ends bad weather."},
        "Summon": {
            "description": "Calls monsters of one kind to fight for the party, up to 7: "
            "skeletons, ghosts, mongbats, headlesses, cyclopes, scorpions or trolls.",
            **_CALLED,
        },
        "Time Stop": _NEVER,
        "Imbalance": {
            "description": "Makes fields of fire and blue fire flare up around the party, 15 and 1 "
            "more for each level, by chance under its enemies.",
        },
    },
}


def effect(spell: Spell, game: str) -> dict[str, object]:
    """What the game's own spell does, and for how long and to whom."""
    return {**(_OWN[game].get(spell.name) or _BOTH[spell.name])}
