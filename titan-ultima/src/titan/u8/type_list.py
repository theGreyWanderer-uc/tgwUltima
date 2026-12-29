"""What the things and spells of Ultima VIII are (a ``titan._meta.list_placed`` provider).

The things are from ``TYPEFLAG.DAT``, and are called after their class in the game's usecode. What
weapons and armour do is from the program (:mod:`titan.u8.weapons`). The spells are from the usecode
(:mod:`titan.u8.spells`).
"""

from __future__ import annotations

__all__ = ["list_types"]

import logging
from functools import partial
from pathlib import Path
from typing import Iterator, Optional, Sequence

from titan._archive_list import files, install_of
from titan._meta import Flavor, PlacedSetInfo
from titan._placed_list import listed_set, type_of
from titan.errors import InvalidDataError
from titan.placed import Thing
from titan.u8.picture_list import drawn_shapes
from titan.u8.shape_names import load_u8_shape_names
from titan.u8.spells import Spell, effect, read_spells
from titan.u8.typeflag import U8TypeFlags
from titan.u8.usecode_run import UsecodeClasses
from titan.u8.weapons import U8Weapon, read_armour, read_weapons

logger = logging.getLogger(__name__)

_FAMILIES = {
    "generic": "",
    "quality": "has a quality",
    "quantity": "comes in numbers",
    "globegg": "glob",
    "unkegg": "egg",
    "monsteregg": "monster egg",
    "teleportegg": "teleport egg",
}
"""The families whose name says little, in words."""
_FLAGS = {
    "SI_FIXED": "can't be moved",
    "SI_SOLID": "solid",
    "SI_SEA": "water",
    "SI_LAND": "ground",
    "SI_OCCL": "hides what is behind it",
    "SI_BAG": "bag",
    "SI_DAMAGING": "does damage",
    "SI_NOISY": "makes a sound",
    "SI_DRAW": "drawn first",
    "SI_IGNORE": "ignored",
    "SI_ROOF": "roof",
    "SI_TRANSL": "translucent",
    "SI_EDITOR": "seen in the editor only",
    "SI_EXPLODE": "explodes",
}


_BLOWS = {
    1: "plain",
    2: "blade",
    4: "blunt",
    8: "fire",
    0x20: "magic",
}
_AGAINST_UNDEAD, _SLAYER = 0x10, 0x40
_SPECIAL = {
    842: "plain fire does no harm",
    845: "kicks do 3 more damage",
}
"""What only one piece of armour does."""


def _weapon(weapon: U8Weapon) -> tuple[str, dict[str, object]]:
    damage = f"{weapon.damage[0]} to {weapon.damage[1]}"
    special = []
    if weapon.hits_with & _SLAYER:
        special.append("one blow in ten does 255 damage")
    if weapon.hits_with & _AGAINST_UNDEAD:
        special.append(
            "meant to harm undead twice as much, which the program never does"
        )
    return f"weapon, {damage} damage", {
        "damage": damage,
        "damage_type": [n for bit, n in _BLOWS.items() if weapon.hits_with & bit],
        "dexterity_in_attack": weapon.attack or None,
        "dexterity_in_defence": weapon.defence or None,
        "protection": weapon.protection or None,
        "special": special,
    }


def _armour(shape: int, protection: Sequence[int]) -> tuple[str, dict[str, object]]:
    least, most = min(protection), max(protection)
    said = f"{least} to {most}" if least < most else f"{least}"
    return f"armour, {said} protection", {
        "protection": said,
        "protection_by_frame": [
            f"{value} in {2 * n} and {2 * n + 1}" for n, value in enumerate(protection)
        ]
        if least < most
        else None,
        "special": _SPECIAL.get(shape),
    }


def _fights(program: Optional[Path]) -> dict[int, tuple[str, dict[str, object]]]:
    """What fighting with things, or in them, does, by their shapes: in a few words, and in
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
        **{weapon.shape: _weapon(weapon) for weapon in weapons},
        **{shape: _armour(shape, values) for shape, values in armour.items()},
    }


def _types(
    path: Path, shapes: Optional[Path], program: Optional[Path]
) -> Iterator[Thing]:
    """Those that show something or have a name; the file has as many that don't."""
    names = load_u8_shape_names()
    fights = _fights(program)
    drawn = drawn_shapes(shapes) if shapes else {}
    for entry in U8TypeFlags.from_file(str(path)):
        shape = entry.shape_num
        if shape not in drawn and not names.get(shape):
            continue
        family = entry.family_name()
        family = _FAMILIES.get(family, family)
        worn = entry.equip_name() if entry.equiptype else ""
        used = "weapon" if worn == "weapon" else f"worn: {worn}" if worn else ""
        note, facts = fights.get(shape, (used, {}))
        yield type_of(
            shape,
            names.get(shape, ""),
            family,
            note,
            picture=(shape, 0) if shape in drawn else None,
            **facts,
            family=family,
            worn=worn,
            size=f"{entry.x} x {entry.y} x {entry.z}",
            weight=entry.weight or None,
            volume=entry.volume or None,
            flags=[_FLAGS[name] for name in entry.flag_names() if name in _FLAGS],
            animation=entry.animtype or None,
            frames=drawn[shape][1] if shape in drawn else None,
        )


_NOTES = (
    "Reagents are used up when a spell is made ready, not when it's cast",
    "Resurrection has a book, but nobody can cast it",
)


def _mana(spell: Spell) -> object:
    least, most = spell.mana
    if spell.school == "sorcery":
        return f"{least} to {most} to charge a focus"
    if spell.school == "thaumaturgy":
        return f"{most} to enchant the book"
    return most


def _spells(usecode: Path, drawn: bool) -> Iterator[Thing]:
    for spell in read_spells(UsecodeClasses.from_file(usecode)):
        does = effect(spell)
        damage = does.get("damage")
        yield type_of(
            spell.number,
            spell.name,
            spell.school,
            f"{damage} damage" if damage else "",
            picture=spell.picture if drawn else None,
            description=does.pop("description"),
            incantation=spell.incantation,
            school=spell.school,
            mana=_mana(spell),
            reagents=spell.reagents,
            candles=spell.candles,
            needs=spell.needs,
            uses=spell.uses,
            **does,
        )


def list_types(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    install = install_of(flavor, config)
    fixed = install.resources.get("fixed") if install else None
    static = fixed.parent if fixed else None
    shapes = next(iter(files(static, "U8SHAPES.FLX")), None)
    program = next(iter(files(static.parent if static else None, "U8.EXE")), None)
    found = [
        listed_set(
            "types",
            "objects",
            "Objects and people",
            path,
            lambda path=path: _types(path, shapes, program),  # type: ignore[misc]
            program.name if program else "",
            pictures="objects",
        )
        for path in files(static, "TYPEFLAG.DAT")
    ]
    usecode = install.resources.get("usecode") if install else None
    if usecode and usecode.is_file():
        found.append(
            listed_set(
                "types",
                "spells",
                "Spells",
                usecode,
                partial(_spells, usecode, shapes is not None),
                *_NOTES,
                noun="spell",
                pictures="objects" if shapes else "",
            )
        )
    return found
