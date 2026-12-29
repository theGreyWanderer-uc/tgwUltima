"""The spells of Ultima VIII: their words of power and reagents, and what each one does.

The spells are scripts in the game's usecode, which has their names and those of the reagents in the
game's own language: :func:`read_spells` reads these from the player's own file. The rest is spread
over scripts of many kinds and the program, so it is written down here (:func:`effect`). How it was
found is in ``reference/u8/spells/u8_spells.md``. What the scripts do is from the public project
``Ultima8_DecompPort``, checked against the game's file; no code or text is from there.

Each school works in a way of its own:

* *Necromancy*: a ritual turns the reagents in a bag into a token, which holds one use.
* *Sorcery*: reagents and candles on a pentagram charge a focus with uses.
* *Thaumaturgy*: the reagents enchant the spell's book, which is then used itself.
* *Theurgy*: needs no reagents, only the focus of the spell.

A spell's number is what the scripts know it by: the quality of its book, or for necromancy the frame
of its token.

Example::

    from titan.u8.spells import effect, read_spells
    from titan.u8.usecode_run import UsecodeClasses

    for spell in read_spells(UsecodeClasses.from_file("C:/ULTIMA8/ENGLISH/USECODE/EUSECODE.FLX")):
        print(spell.name, spell.incantation, spell.reagents, effect(spell).get("description"))
"""

from __future__ import annotations

__all__ = ["SCHOOLS", "Spell", "effect", "read_spells"]

from dataclasses import dataclass
from typing import Callable, Mapping, Optional

from titan.errors import InvalidDataError
from titan.u8.usecode_run import (
    BARK,
    LOOK,
    READERS,
    USE,
    UsecodeClasses,
    UsecodeRunner,
)

SCHOOLS = ("necromancy", "sorcery", "thaumaturgy", "theurgy")

_TOKEN, _BOOK, _AIR_FOCUS, _FOCUS = 746, 288, 396, 397
"""The shapes of a necromancer's token, a book of spells, and what the schools of air and of fire
cast with."""
_BAG, _KEY = 637, 232
"""What a necromancer's ritual takes besides the reagents."""
_ENCHANTED = 11
"""The frame of a book of thaumaturgy that is ready to use."""

# What the reagents and foci are called in the game is asked of its scripts; these names are for a
# file that doesn't tell.
_THINGS: Mapping[str, tuple[int, int]] = {
    "blood": (395, 0),
    "bone shards": (395, 6),
    "wood": (395, 8),
    "dirt": (395, 9),
    "executioner's hood": (395, 10),
    "blackmoor": (395, 14),
    "volcanic ash": (398, 0),
    "pumice": (398, 2),
    "obsidian": (398, 6),
    "iron": (398, 10),
    "brimstone": (398, 14),
    "daemon bone": (398, 18),
    "eye of newt": (399, 0),
    "bat wing": (399, 2),
    "snake skin": (399, 4),
    "dragon blood": (399, 10),
    "obelisk tip": (442, 0),
    "bag": (_BAG, 0),
    "Key of the Caretaker": (_KEY, 0),
    "wand": (_FOCUS, 0),
    "rod": (_FOCUS, 3),
    "staff": (_FOCUS, 6),
    "talisman": (_FOCUS, 9),
    "symbol": (_FOCUS, 12),
}
"""Shape and frame."""

_BLOOD, _BONE, _WOOD, _DIRT, _HOOD, _MOOR = list(_THINGS)[:6]
_ASH, _PUMICE, _OBSIDIAN, _IRON, _BRIMSTONE, _DAEMON_BONE = list(_THINGS)[6:12]
_EYE, _WING, _SKIN, _DRAGON, _TIP = list(_THINGS)[12:17]

_NECROMANCY: Mapping[int, tuple[str, int, tuple[str, ...]]] = {
    0: ("Kal Wis Corp", 1, (_BLOOD, _BONE)),
    1: ("Quas Corp", 1, (_WOOD, _HOOD)),
    2: ("Rel Sanct Ylem", 2, (_WOOD, _DIRT)),
    3: ("Kal Corp Xen", 2, (_BLOOD, _BONE, _WOOD)),
    4: ("Des Por Ylem", 3, (_BLOOD, _MOOR)),
    5: ("In Ort Ylem Xen", 3, (_BLOOD, _BONE, _WOOD, _DIRT, _MOOR)),
    6: ("Vas An Corp", 4, (_WOOD, _DIRT, _MOOR)),
    7: ("In Vas Corp", 5, (_HOOD, _MOOR)),
    8: ("Vas Por Ylem", 5, (_BONE, _WOOD, _DIRT, _MOOR)),
}
"""Words of power, the mana that casting takes, reagents."""

_PLACES = {
    "A": "Aphelion",
    "MP": "Mesostel Pa",
    "MZ": "Mesostel Ze",
    "VP": "Perivolcan Pa",
    "VZ": "Perivolcan Ze",
}
"""Where candles and reagents stand on the pentagram: at its top, on its arms, at its feet."""
_SORCERY: Mapping[int, tuple[str, tuple[int, int], str, Mapping[str, str]]] = {
    10: ("In Flam", (2, 3), "A", {_ASH: "A", _PUMICE: "VP VZ"}),
    11: ("An Flam", (2, 3), "", {_PUMICE: "A VP VZ"}),
    12: ("Flam Por", (3, 5), "A VP VZ", {_ASH: "MP MZ", _PUMICE: "A"}),
    13: ("In Ort Flam", (4, 6), "A MP VZ", {_ASH: "MP", _PUMICE: "VZ", _IRON: "MZ"}),
    14: ("Sanct Flam", (3, 5), "VP VZ", {_OBSIDIAN: "VP VZ", _IRON: "A"}),
    15: (
        "In Flam An Por",
        (4, 6),
        "MP VP VZ",
        {_ASH: "MP", _OBSIDIAN: "VP VZ", _IRON: "A"},
    ),
    16: (
        "Vas Sanct Flam",
        (5, 8),
        "MZ VP VZ",
        {_ASH: "MP", _OBSIDIAN: "VP VZ", _IRON: "A", _BRIMSTONE: "MZ"},
    ),
    17: (
        "In Flam Ylem",
        (6, 9),
        "MP MZ",
        {_ASH: "MP MZ", _PUMICE: "VZ", _OBSIDIAN: "VP"},
    ),
    18: (
        "Vas Ort Flam",
        (7, 10),
        "A MZ VP",
        {_ASH: "MZ", _PUMICE: "VP", _IRON: "MP", _BRIMSTONE: "A"},
    ),
    19: (
        "Kal Flam Corp Xen",
        (8, 13),
        "A MP VP VZ",
        {_ASH: "MZ", _PUMICE: "MP", _OBSIDIAN: "VP VZ", _DAEMON_BONE: "A"},
    ),
    20: (
        "An Flam Corp Xen",
        (8, 13),
        "A MZ VP VZ",
        {_ASH: "MP", _PUMICE: "MZ", _IRON: "VP VZ", _DAEMON_BONE: "A"},
    ),
    21: (
        "Kal Vas Flam Corp Xen",
        (10, 15),
        "A MP MZ VP VZ",
        {
            _ASH: "MZ",
            _PUMICE: "VZ",
            _OBSIDIAN: "VP",
            _IRON: "MP",
            _BRIMSTONE: "A",
            _DAEMON_BONE: "A VP VZ",
        },
    ),
}
"""Words of power, the least and most mana that charging a focus takes, where a red candle stands,
and where one of each reagent lies."""

_Uses = tuple[str, int, int, int]
"""A focus, the least and most uses it holds, and how much mana gives one more."""
_WEAK: tuple[_Uses, ...] = (("wand", 5, 10, 6), ("rod", 6, 12, 5), ("staff", 10, 20, 4))
_USES: Mapping[int, tuple[_Uses, ...]] = {
    10: (*_WEAK, ("symbol", 5, 10, 5)),
    11: (*_WEAK, ("symbol", 5, 10, 5)),
    12: _WEAK,
    13: (("wand", 4, 9, 7), *_WEAK[1:]),
    14: (("rod", 5, 10, 5), ("staff", 7, 14, 5)),
    15: (("rod", 4, 8, 7), ("staff", 5, 10, 5)),
    16: (("rod", 3, 6, 10), ("staff", 4, 8, 7)),
    17: (("staff", 4, 8, 7),),
    18: (("staff", 3, 6, 10),),
    19: (("talisman", 3, 6, 10),),
    20: (("talisman", 3, 6, 10),),
    21: (("talisman", 1, 1, 0),),
}
"""A symbol takes any spell, once where it isn't listed."""

_THAUMATURGY: Mapping[int, tuple[str, tuple[str, ...]]] = {
    81: ("In Quas Wis", (_EYE, _WING, _SKIN, _OBSIDIAN, _BRIMSTONE)),
    82: ("Kal Des Flam Ylem", (_ASH, _DIRT, _SKIN, _BRIMSTONE, _MOOR)),
    83: ("Kal Xen", (_WING, _PUMICE, _OBSIDIAN, _BONE)),
    84: ("Kal Vas Grav Corp", (_SKIN, _DRAGON, _ASH, _IRON, _HOOD)),
    85: (
        "In Vas Ort Corp",
        (_WING, _SKIN, _DRAGON, _IRON, _HOOD, _MOOR, _BRIMSTONE),
    ),
    86: ("Ort Grav Por", (_TIP,)),
}
_TIPS = 5
"""How many obelisk tips Ethereal Travel takes."""
_ENCHANTING = 3
"""The mana it takes to enchant any of the books."""

_THEURGY: Mapping[int, tuple[str, int, int, int]] = {
    93: ("In Wis", 3, 0, 8),
    94: ("In Mani", 5, 1, 9),
    95: ("Kal Ort Xen", 5, 2, 10),
    96: ("Ort Lor", 5, 16, 17),
    97: ("Vas In Mani", 15, 3, 11),
    98: ("Quas An Lor", 5, 4, 12),
    99: ("Vas Hur Por", 15, 5, 13),
    100: ("An Quas Lor", 3, 6, 14),
    101: ("In Sanct An Jux", 15, 7, 15),
}
"""Words of power, mana, and the frames of the focus before and after the spell is in it."""


@dataclass(frozen=True)
class Spell:
    number: int
    name: str
    school: str
    """One of :data:`SCHOOLS`."""
    incantation: str
    mana: tuple[int, int]
    """The least and the most it takes: to cast a spell of necromancy or theurgy, to charge a focus
    of sorcery or to enchant a book of thaumaturgy."""
    picture: tuple[int, int]
    """Shape and frame of what casts it. Of the foci of sorcery it's the one with the most uses."""
    reagents: tuple[str, ...] = ()
    """For sorcery with where on the pentagram each lies."""
    needs: str = ""
    """What it's cast with, or what makes its token."""
    candles: str = ""
    """Which of the five candles on the pentagram are red."""
    uses: tuple[str, ...] = ()
    """How many uses each focus holds."""


def _and(names: list[str], last: str = "and") -> str:
    return f" {last} ".join(filter(None, (", ".join(names[:-1]), *names[-1:])))


def _where(places: str) -> str:
    return _and([_PLACES[place] for place in places.split()])


def _candles(red: str) -> str:
    if not red:
        return "all black"
    if len(red.split()) == len(_PLACES):
        return "all red"
    return f"red at {_where(red)}, the others black"


def _held(focus: str, least: int, most: int, mana: int) -> str:
    if not mana:
        return f"{focus} 1, or 2 with at least 25 mana"
    return f"{focus} {least} to {most} and one more for every {mana} mana"


def _sorcery(called: Callable[[str], str]) -> dict[int, dict[str, object]]:
    found: dict[int, dict[str, object]] = {}
    for number, (words, mana, red, reagents) in _SORCERY.items():
        foci = _USES[number]
        most = foci[-1] if foci[-1][0] != "symbol" else foci[-2]
        taken = [focus for focus, *_ in foci if focus != "symbol"]
        uses = [_held(called(focus), *numbers) for focus, *numbers in foci]
        if len(taken) == len(foci):
            uses.append(f"{called('symbol')} 1")
        lies = []
        for name, places in reagents.items():
            count = len(places.split())
            lies.append(
                f"{f'{count} x ' if count > 1 else ''}{called(name)} ({_where(places)})"
            )
        found[number] = dict(
            incantation=words,
            mana=mana,
            picture=_THINGS[most[0]],
            reagents=tuple(lies),
            needs=_and([called(focus) for focus in (*taken, "symbol")], "or"),
            candles=_candles(red),
            uses=tuple(uses),
        )
    return found


def read_spells(classes: UsecodeClasses) -> list[Spell]:
    """The spells that *classes*, a game's usecode, tells the names of. A file without a single one
    isn't the game's."""
    runner = UsecodeRunner(classes)

    def seen(shape: int, frame: int = 0, quality: int = 0) -> str:
        """What the game calls a thing one looks at."""
        for how, text in runner.run(shape, LOOK, quality, frame, quantity=1):
            if how == BARK:
                return " ".join(text.split())
        return ""

    def heading(quality: int) -> str:
        """What stands above the text of a book."""
        for how, text in runner.run(_BOOK, USE, quality):
            if how in READERS:
                first = text.replace("*", "~").strip("%~ \n").split("~")[0]
                return " ".join(first.replace("%", " ").split())
        return ""

    names: dict[str, str] = {}

    def called(thing: str) -> str:
        if thing not in names:
            names[thing] = seen(*_THINGS[thing]) or thing
        return names[thing]

    def spell(number: int, name: str, school: str, **known: object) -> Optional[Spell]:
        return Spell(number, name, school, **known) if name else None  # type: ignore[arg-type]

    ritual = f"{called('bag')} and {called('Key of the Caretaker')} for the ritual"
    found = [
        spell(
            number, seen(_TOKEN, number), "necromancy", incantation=words,
            mana=(mana, mana), picture=(_TOKEN, number),
            reagents=tuple(map(called, reagents)), needs=ritual,
        )
        for number, (words, mana, reagents) in _NECROMANCY.items()
    ]  # fmt: skip
    found += [
        spell(number, heading(number), "sorcery", **known)
        for number, known in _sorcery(called).items()
    ]
    found += [
        spell(
            number, seen(_BOOK, quality=number), "thaumaturgy", incantation=words,
            mana=(_ENCHANTING, _ENCHANTING), picture=(_BOOK, _ENCHANTED),
            reagents=(f"{_TIPS} x {called(_TIP)}",)
            if reagents == (_TIP,)
            else tuple(map(called, reagents)),
            needs="its spellbook",
        )
        for number, (words, reagents) in _THAUMATURGY.items()
    ]  # fmt: skip
    found += [
        spell(
            number, seen(_BOOK, quality=number), "theurgy", incantation=words,
            mana=(mana, mana), picture=(_AIR_FOCUS, ready),
            needs=seen(_AIR_FOCUS, plain),
        )
        for number, (words, mana, plain, ready) in _THEURGY.items()
    ]  # fmt: skip
    spells = [one for one in found if one is not None]
    if not spells:
        raise InvalidDataError("this usecode has no names of spells")
    return spells


# -- what they do ----------------------------------------------------------------------------

_Does = Mapping[str, object]

_CASTER: _Does = {"cast_on": "the caster"}
_SOMEONE: _Does = {"cast_on": "someone"}
_A_PLACE: _Does = {"cast_on": "a place"}
_PERSON_OR_PLACE: _Does = {"cast_on": "someone or a place"}
_ENEMIES: _Does = {"cast_on": "everyone within 20 tiles who fights the Avatar"}

_FIGHTS_FOR = (
    "The game asks whom it shall fight; if that is nobody, it attacks the Avatar."
)
_SPARES = "It spares the caster, daemons, and those in an Armor of Flames."


def _harms(least: int, most: int, kind: str = "") -> _Does:
    damage = f"{least} to {most}" if least < most else f"{most}"
    return {"damage": damage, "damage_type": kind}


_EFFECTS: Mapping[int, _Does] = {
    0: {
        "description": "Has one of the dead necromancers talk. Other dead only groan.",
        "cast_on": "someone dead",
    },
    1: {
        "description": "The undead and daemons take the Avatar for dead and don't attack. All "
        "others aren't fooled.",
        **_CASTER,
        "lasts": "1 minute",
    },
    2: {
        "description": "Nothing harms the Avatar.",
        **_CASTER,
        "lasts": "1 minute 40 seconds",
    },
    3: {
        "description": f"Calls a skeleton with 30 to 50 health. {_FIGHTS_FOR}",
        **_A_PLACE,
    },
    4: {
        "description": "Opens the ground or a wall at the few places that are made for it. At "
        "Carthax Lake it sets Hydros free.",
        **_A_PLACE,
    },
    5: {
        "description": "Makes a golem out of mud. Told to, it follows, goes to a place, opens a "
        "door, attacks or leaves.",
        "cast_on": "mud",
    },
    6: {
        "description": "The next blow that would kill the Avatar gives full health instead.",
        **_CASTER,
        "lasts": "until it has saved the Avatar once",
    },
    7: {
        "description": "Kills all undead of the target's kind within 24 tiles of the Avatar. "
        "Someone who isn't undead dies one time in ten.",
        **_SOMEONE,
    },
    8: {
        "description": "The earth shakes and knocks down people within 25 tiles, but not "
        "golems. It harms nobody.",
        **_CASTER,
    },
    10: {
        "description": "Lights a candle, candlestick or candelabra, or, cast on the caster, all "
        "within 20 tiles.",
        "cast_on": "a candle or the caster",
    },
    11: {
        "description": "Puts out a candle, candlestick or candelabra, or, cast on the caster, "
        "all within 20 tiles.",
        "cast_on": "a candle or the caster",
    },
    12: {"description": "Takes the caster to a place in sight.", **_A_PLACE},
    13: {
        "description": "Throws a bolt of flame, which bursts. Those 2 to 4 tiles away from it "
        f"take 5 to 10. {_SPARES}",
        **_PERSON_OR_PLACE,
        **_harms(10, 25, "fire"),
    },
    14: {
        "description": "Plain flames and lava don't harm the caster.",
        **_CASTER,
        "lasts": "8 seconds, and 5 more for every 6 mana the caster has",
    },
    15: {
        "description": "Puts a ring of fire around the caster, which throws back and burns "
        "whoever strikes at it. There can be only one.",
        **_CASTER,
        **_harms(1, 5, "fire"),
        "lasts": "8 seconds, and 5 more for every 6 mana the caster has",
    },
    16: {
        "description": "Magic fire doesn't harm the caster.",
        **_CASTER,
        "lasts": "5 seconds for every 4 mana the caster has",
    },
    17: {
        "description": "Makes a field of fire, which burns those who stand in it again and "
        "again. Walking into it does 5 to 15. Daemons and those who endure heat aren't "
        "harmed.",
        **_PERSON_OR_PLACE,
        **_harms(1, 5, "fire"),
        "lasts": "longer the more intelligent the caster",
    },
    18: {
        "description": "Throws a ball of fire, which bursts. Those 3 to 6 tiles away from it "
        f"take 10 to 20. {_SPARES}",
        **_PERSON_OR_PLACE,
        **_harms(20, 30, "fire"),
    },
    19: {
        "description": "Calls a daemon with 60 to 90 health, which attacks the target. If that "
        "is nobody, it attacks the caster.",
        **_SOMEONE,
    },
    20: {
        "description": "Sends a daemon away. It never fails, though the book says it might.",
        "cast_on": "a daemon, or a place within 8 tiles of one",
    },
    21: {
        "description": "19 blasts of fire around the caster, each like a Flame Bolt or an "
        "Explosion. The caster isn't harmed.",
        **_CASTER,
        **_harms(10, 30, "fire"),
    },
    81: {
        "description": "Everyone who fights the Avatar stops and forgets about it. The book has "
        "to be enchanted again after each use.",
        **_ENEMIES,
    },
    82: {
        "description": "65 to 96 meteors fall within 6 tiles of the Avatar, whom they don't "
        "harm.",
        **_CASTER,
        **_harms(10, 29),
    },
    83: {
        "description": "Calls a changeling, a seeker, a troll or a kith with 30 to 50 health. "
        f"{_FIGHTS_FOR} Daemon bone will do instead of the bone shards.",
        **_A_PLACE,
    },
    84: {
        "description": "Lightning strikes all who fight the Avatar. The book gives the last "
        "word of power as Por, but the Avatar says Corp. Enchanting takes 3 mana, but only "
        "works with at least 4.",
        **_ENEMIES,
        **_harms(127, 127, "fire"),
    },
    85: {
        "description": "Destroys everyone within 30 tiles, and kills the Avatar too. Enchanting "
        "takes 3 mana, but only works with at least 5.",
        **_CASTER,
    },
    86: {
        "description": "Takes the Avatar to the Ethereal Void. The obelisk tips aren't used up "
        "by enchanting: all five must be carried when casting, too.",
        **_CASTER,
    },
    93: {
        "description": "Tells the place, the time and the day.",
        **_CASTER,
    },
    94: {"description": "Heals the caster.", "heals": "8 to 15", **_CASTER},
    95: {
        "description": "Moves a thing from afar, opens a door or uses a lever. Pointed at the "
        "caster, it puts the thing in the backpack.",
        "cast_on": "a thing",
    },
    96: {
        "description": "Shows everything invisible within 40 tiles.",
        **_CASTER,
    },
    97: {
        "description": "Gives the caster full health.",
        "heals": "everything",
        **_CASTER,
    },
    98: {
        "description": "Makes the caster invisible. Casting it again ends it.",
        **_CASTER,
        "lasts": "10 seconds for every 3 intelligence",
    },
    99: {
        "description": "Lets the caster jump much farther. Casting it again ends it.",
        **_CASTER,
        "lasts": "until the next full minute",
    },
    100: {
        "description": "Shows in brackets what people think but don't say. Only Aramina, "
        "Cyrrus, Orlok and Xavier have such thoughts.",
        **_CASTER,
        "lasts": "2 to 3 minutes",
    },
    101: {
        "description": "Nothing harms the caster.",
        **_CASTER,
        "lasts": "10 seconds for every 3 intelligence",
    },
}


def effect(spell: Spell) -> dict[str, object]:
    """What *spell* does, in the words other games' lists use for the same: ``description``, and
    ``cast_on``, ``damage``, ``damage_type``, ``heals`` and ``lasts`` where they say something."""
    return dict(_EFFECTS[spell.number])
