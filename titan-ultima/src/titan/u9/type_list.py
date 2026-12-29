"""What the things and spells of Ultima IX are (a ``titan._meta.list_placed`` provider).

The things are from ``TYPES.DAT`` and ``TYPENAME.FLX``; the first of them are its people. What
weapons and armour do is from the program (:mod:`titan.u9.weapons`). The names, words of power and
reagents of the spells are in ``misctext.flx``. What they do only the program knows, so
:mod:`titan.u9.spells` has it written down.
"""

from __future__ import annotations

__all__ = ["list_types"]

import logging
from functools import partial
from pathlib import Path
from typing import Iterator, Optional

from titan._archive_list import child, files, install_of
from titan._meta import Flavor, PlacedSetInfo
from titan._placed_list import listed_set, type_of
from titan.errors import InvalidDataError
from titan.placed import Thing
from titan.u9.npc import WEAPON_CATEGORY_NAMES
from titan.u9.picture_list import stored_textures
from titan.u9.placed_list import KnownTypes
from titan.u9.spells import PICTURES, Spell, effect, read_spells
from titan.u9.text import U9TextArchive
from titan.u9.weapons import (
    BOW,
    LIGHT,
    SHIELD,
    U9Weapon,
    read_armour,
    read_weapons,
)

logger = logging.getLogger(__name__)

_FLAGS = {
    "actor_only_collision": "stops people only",
    "partial_collision": "stops some things",
    "non_camera_blocker": "doesn't block the view",
    "portal_blocker": "closes a doorway",
    "optional_detail": "detail that can be turned off",
    "container": "container",
    "mesh_collision": "solid in its exact shape",
}
"""What :attr:`~titan.u9.types_dat.U9TypeRecord.object_flag_names` says of how a thing acts, in
words."""


_ONE_HANDED = 1
_ATTACKS = ("plain", "first special", "second special", "third special")
"""The three have to be learned from a trainer."""
_HITS = {
    5: "knocks down",
    6: "pushes back",
    7: "the Crusty takes ten times the damage for some seconds",
    11: "stuns",
}
"""What an attack does besides its damage."""
_WITH_IT = {
    13: "10 more damage to the undead",
    15: "one blow in five casts Charm",
    17: "one blow in five casts Freeze",
    18: "breaks when it hits",
}
"""The same for what goes with all attacks of one weapon."""
_ELEMENTS = {0x40: "fire", 0x80: "cold", 0x400: "lightning"}
_SPECIAL = {
    5217: "the only weapon that harms Lothar",
    5671: "each shot takes 2 of the archer's health",
    5426: "adds 5 to the most mana",
    4936: "magic does a tenth less damage",
    5420: "spells take a quarter of their mana",
    5422: "heals 1 health every 10 seconds",
    5423: "adds 5 to the damage of blows",
    5424: "gives light",
    5425: "jumps go half as far again, and a quarter higher",
    5216: "works in Ambrosia only",
    4814: "a halberd, though the game names it a suit of armour",
}
"""What the program does for only one type of thing."""
_IOLOS_BOW = 5689


def _range(least: int, most: int) -> str:
    return f"{least} to {most}" if least < most else f"{most}"


def _attacks(weapon: U9Weapon) -> list[str]:
    """What stands out in each attack."""
    if weapon.category == BOW:
        mana = 10 if weapon.type_id == _IOLOS_BOW else 20
        return [
            "first special: three arrows",
            "second special: bursts into flames for 30 damage and takes a flask of oil",
            f"third special: bursts for 45 damage and takes {mana} mana",
        ]
    found = []
    for name, attack in zip(_ATTACKS, weapon.attacks):
        said = [_HITS.get(attack.effect, "")]
        if not attack.can_be_blocked:
            said.append("can't be blocked")
        if not attack.damage_kinds:
            said = ["no damage"]
        found.append((name, " and ".join(filter(None, said))))
    if weapon.category == SHIELD:
        # The others are in the program's table, but nothing strikes with a shield alone.
        blow = f"strikes for {_range(*weapon.damage)} damage"
        return [f"third special of a one-handed weapon: {blow}, {found[-1][1]}"]
    if weapon.category == _ONE_HANDED:
        found[-1] = (_ATTACKS[-1], "strikes with the shield")
    return [f"{name}: {said}" for name, said in found if said]


def _weapon(weapon: U9Weapon) -> tuple[str, dict[str, object]]:
    if weapon.category == LIGHT:
        return "gives light", {}
    special = dict.fromkeys(_WITH_IT.get(attack.effect) for attack in weapon.attacks)
    facts: dict[str, object] = {
        "attacks": _attacks(weapon),
        "special": [*filter(None, (*special, _SPECIAL.get(weapon.type_id)))],
    }
    if weapon.category == SHIELD:
        protection = _range(*weapon.protection)
        return f"shield, {protection} protection", {
            "protection": protection,
            "worn": "shield hand",
            **facts,
        }
    damage = _range(*weapon.damage)
    kinds = weapon.attacks[0].damage_kinds
    blood = ", with blood on it" if weapon.bloodied else ""
    return f"weapon, {damage} damage{blood}", {
        "damage": damage,
        "damage_type": [name for bit, name in _ELEMENTS.items() if kinds & bit],
        "skill": WEAPON_CATEGORY_NAMES[weapon.category].replace("_", "-"),
        "range" if weapon.category == BOW else "reach": weapon.reach,
        **facts,
    }


def _armour(thing: int, covers: dict[str, int]) -> tuple[str, dict[str, object]]:
    most = sum(covers.values())
    return f"armour, up to {most} protection", {
        "protection": f"up to {most}",
        "worn": [*covers],
        "special": _SPECIAL.get(thing),
    }


def _fights(program: Optional[Path]) -> dict[int, tuple[str, dict[str, object]]]:
    """What fighting with things, or in them, does, by their types: in a few words, and in
    full. The rest of the list doesn't need the program, so another version of it only leaves
    this out."""
    if program is None:
        return {}
    data = program.read_bytes()
    try:
        weapons, armour = read_weapons(data), read_armour(data)
    except InvalidDataError as error:
        logger.warning("%s: %s; what weapons and armour do is left out", program, error)
        return {}
    return {
        **{weapon.type_id: _weapon(weapon) for weapon in weapons},
        **{thing: _armour(thing, covers) for thing, covers in armour.items()},
    }


def _types(static: Path, program: Optional[Path]) -> Iterator[Thing]:
    known = KnownTypes(static)
    fights = _fights(program)
    assert known.types is not None
    people = known.types.header.npc_type_count
    for record in known.types:
        number = record.type_id
        name, role, picture = known.known(number)
        if not name and not record.default_model_id:
            continue
        person = number < people
        moves = record.can_drag and not person
        text = known.names and known.names.readable_text_id_for(number)
        like = record.base_type_id
        fight, facts = fights.get(number, ("", {}))
        yield type_of(
            number,
            name,
            "person" if person else "",
            role,
            fight,
            "can be taken along" if moves and record.can_inventory else "",
            picture=picture,
            **facts,
            model=record.default_model_id or None,
            can_be_moved=moves,
            can_be_taken=moves and record.can_inventory,
            mass_code=record.mass_code if moves and record.can_inventory else None,
            volume_code=record.volume_code or None,
            durability=record.durability_points or None,
            acts_like=(known.known(like)[0] or like)
            if like not in (0, number)
            else None,
            text=text if text and text > 0 else None,
            flags=[_FLAGS[flag] for flag in record.object_flag_names if flag in _FLAGS],
        )


_FIGHTING = (
    "Strength adds 2, 4 or 8 to the damage of blows, but not of shots",
    "A piece of armour takes off a random number up to its protection",
)
_NOTES = (
    "The reagents are only for binding a spell into the spellbook",
    "Intelligence adds 2, 4 or 8 to the damage",
    "The Arms of the Magi leave a quarter of the mana to pay",
)


def _kind(spell: Spell) -> str:
    if spell.is_ritual:
        return "ritual"
    if spell.for_creatures:
        return "creatures' spell"
    return f"spell of circle {spell.circle}" if spell.circle else "linear spell"


def _needs(spell: Spell) -> str:
    shrines = (
        "1 cleansed shrine" if spell.circle == 1 else f"{spell.circle} cleansed shrines"
    )
    return f"{shrines} to put it in the spellbook" if spell.circle else ""


def _spells(texts: Path, book: bool) -> Iterator[Thing]:
    entries = U9TextArchive.from_file(texts).entries()
    for spell in read_spells({entry.index: entry.text for entry in entries}):
        does = effect(spell)
        damage = does.get("damage")
        shown = PICTURES.get(spell.number) if book else None
        yield type_of(
            spell.number,
            spell.name,
            _kind(spell),
            f"{damage} damage" if damage else "",
            picture=(shown, 0) if shown is not None else None,
            description=does.pop("description", ""),
            incantation=spell.incantation,
            circle=spell.circle or None,
            element=spell.element,
            mana=spell.mana or None,
            reagents=spell.reagents,
            needs=_needs(spell),
            **does,
        )


def list_types(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    install = install_of(flavor, config)
    static = child(install.root, "static") if install else None
    if install is None or static is None:
        return []
    program = next(iter(files(install.root, "u9.exe")), None)
    found = [
        listed_set(
            "types",
            "objects",
            "Objects and people",
            path,
            partial(_types, static, program),
            "TYPENAME.FLX",
            *((program.name, *_FIGHTING) if program else ()),
            pictures="items",
        )
        for path in files(static, "TYPES.DAT")
    ]
    book = stored_textures(static)[0] is not None
    found += [
        listed_set(
            "types",
            "spells",
            "Spells",
            path,
            partial(_spells, path, book),
            *_NOTES,
            noun="spell",
            pictures="windows" if book else "",
        )
        for path in files(static, "misctext.flx")
    ]
    return found
