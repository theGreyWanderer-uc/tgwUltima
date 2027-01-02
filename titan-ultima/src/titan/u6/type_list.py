"""What the things of Ultima VI are (a ``titan._meta.list_placed`` provider), from
``TILEFLAG``: what each object weighs, and what holds for the tile it starts at. What weapons and
armour do is from the program (:mod:`titan.u6.weapons`), and so are the spells
(:mod:`titan.u6.spells`).

Martian Dreams and Savage Empire work the same way and use :func:`engine_types` too. They have
no book of spells.
"""

from __future__ import annotations

__all__ = ["engine_types", "list_types"]

import logging
from pathlib import Path
from typing import Callable, Collection, Iterator, Optional

from titan._archive_list import files, install_of
from titan._dos_program import program_image
from titan._meta import Flavor, PlacedSetInfo
from titan._placed_list import listed_set, type_of
from titan.errors import InvalidDataError
from titan.placed import Thing
from titan.u6.look import U6ObjectNames
from titan.u6.object import read_basetile
from titan.u6.picture_list import object_frames
from titan.u6.spells import EFFECTS, read_spells
from titan.u6.tileflag import U6TileFlagEntry, U6TileFlags
from titan.u6.weapons import (
    OWN_CHARGES,
    U6_WEAPONS,
    EngineWeapons,
    Weapons,
    read_weapons,
)

logger = logging.getLogger(__name__)

_PER_STONE = 10
_CERTAIN = 255
"""That much damage is always the same, and no armour helps."""
_FIXED = (0, 255)
"""The weights of what nobody can pick up: what can't be moved, and what can be pushed."""
_LIGHT = (0x58, *range(0x41, 0x49))
"""Gold and the reagents, of which ten weigh as much as ``TILEFLAG`` says; as the game's
program has it."""


def _flags(tile: U6TileFlagEntry) -> list[str]:
    said = {
        "can't be walked on": tile.is_impassable,
        "water": tile.is_wet,
        "wall": tile.is_wall,
        "does damage": tile.is_damaging,
        "blocks the view": tile.is_opaque,
        "window": tile.is_window,
        "drawn on top": tile.is_foreground,
        "stops missiles": tile.no_shoot_through,
        "warm": tile.is_warm,
        "things can stand on it": tile.is_supporting,
        "makes the ground passable": tile.is_breakthrough,
        "not looked at": tile.is_ignored_on_look,
    }
    return [words for words, holds in said.items() if holds]


def _noted(tile: U6TileFlagEntry) -> str:
    return "gives light" if tile.light_level else ""


def _weapons(program: Optional[Path], game: EngineWeapons) -> Optional[Weapons]:
    """What the program says of them. The rest of the list doesn't need it, so another
    version of the program only leaves it out."""
    if program is None:
        return None
    try:
        return read_weapons(program_image(program.read_bytes()), game)
    except InvalidDataError as error:
        logger.warning("%s: %s; what weapons and armour do is left out", program, error)
        return None


def _aimed(number: int, game: EngineWeapons) -> Optional[str]:
    if not game.can_miss:
        return None
    return "strength" if number in game.by_strength else "dexterity"


def _fights(
    number: int,
    tile: int,
    weapons: Weapons,
    game: EngineWeapons,
    name_of: Callable[[int], str],
) -> tuple[list[str], dict[str, object]]:
    """What fighting with it, or in it, does: in a few words, and in full."""
    notes: list[str] = []
    facts: dict[str, object] = {}
    worn = game.worn(number, tile)
    if number in weapons.damage:
        most = game.does_instead.get(number, weapons.damage[number])
        damage = f"1 to {most}" if 1 < most < _CERTAIN else f"{most or ''}"
        # Nobody holds a cannon.
        notes += ["weapon" if worn else "", f"{damage} damage" if damage else ""]
        loads = [*game.ammunition.get(number, ())]
        loaded_with = weapons.loaded_with.get(number, 0)
        if loaded_with > 0:
            loads.insert(0, loaded_with)
        facts = {
            "damage": damage,
            "range": weapons.reach.get(number, 1),
            "hits_by": _aimed(number, game),
            "ammunition": "its own charges"
            if loaded_with == OWN_CHARGES
            else [name_of(load) for load in loads],
            **game.facts.get(number, {}),
        }
    elif any(
        number in loads
        for loads in (*game.ammunition.values(), weapons.loaded_with.values())
    ):
        notes.append("ammunition")
    if protection := weapons.protection.get(number):
        notes.append(f"armour, {protection} protection")
        facts.update(protection=protection)
    facts.update(worn=worn, warmth=weapons.warmth.get(number))
    return notes, facts


def _objects(
    root: Path,
    names: U6ObjectNames,
    light: Collection[int],
    program: Optional[Path],
    game: EngineWeapons,
) -> Iterator[Thing]:
    flags = U6TileFlags.from_file(root / "TILEFLAG")
    basetile = read_basetile(root / "BASETILE")
    weapons = _weapons(program, game)

    def name_of(number: int) -> str:
        entry = names.get_entry(basetile[number])
        return entry.singular() if entry else ""

    for number, frames in object_frames(basetile, flags).items():
        entry = names.get_entry(basetile[number])
        notes, facts = (
            _fights(number, basetile[number], weapons, game, name_of)
            if weapons
            else ([], {})
        )
        tile, weight = flags[basetile[number]], flags[number].weight
        carried = weight not in _FIXED or number in light
        stones = weight / _PER_STONE / (10 if number in light else 1)
        yield type_of(
            number,
            name_of(number),
            *notes,
            f"{stones:g} stones" if carried and stones else "",
            _noted(tile),
            picture=(number, 0),
            **facts,
            weight=stones if carried and stones else None,
            can_be_taken=carried,
            comes_in_numbers=bool(entry and entry.name != entry.singular()),
            light=tile.light_level or None,
            flags=_flags(tile),
            frames=len(frames),
            first_tile=basetile[number],
        )


def _tiles(root: Path, names: U6ObjectNames) -> Iterator[Thing]:
    for tile in U6TileFlags.from_file(root / "TILEFLAG"):
        entry = names.get_entry(tile.tile_num)
        flags = _flags(tile)
        yield type_of(
            tile.tile_num,
            entry.singular() if entry else "",
            *flags[:2],
            _noted(tile),
            picture=(tile.tile_num, 0),
            light=tile.light_level or None,
            slows_by=None if tile.is_wall else tile.movement_impedance or None,
            flags=flags,
        )


def _spells(program: Path) -> Iterator[Thing]:
    for spell in read_spells(program_image(program.read_bytes())):
        does = {**EFFECTS.get(spell.number, {})}
        damage = does.get("damage")
        yield type_of(
            spell.number,
            spell.name,
            f"spell of circle {spell.circle}",
            f"{damage} damage" if damage else "",
            picture=None,
            description=does.pop("description", ""),
            incantation=spell.incantation,
            circle=spell.circle,
            mana=spell.circle,
            reagents=spell.reagents,
            **does,
        )


def engine_types(
    root: Path,
    names: Callable[[], U6ObjectNames],
    light: Collection[int],
    weapons: EngineWeapons,
) -> list[PlacedSetInfo]:
    """The objects and the tiles of a game with this engine. Ten of a *light* thing weigh as much
    as one of another with the same number."""
    tables = files(root, "TILEFLAG")
    program = next(iter(files(root, "GAME.EXE")), None)
    if not tables or not files(root, "BASETILE"):
        return []
    return [
        listed_set(
            "types",
            "objects",
            "Objects and people",
            tables[0],
            lambda: _objects(root, names(), light, program, weapons),
            program.name if program else "",
            pictures="objects",
        ),
        listed_set(
            "types",
            "tiles",
            "Tiles",
            tables[0],
            lambda: _tiles(root, names()),
            noun="tile",
            pictures="all",
        ),
    ]


def list_types(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    root = install.root
    found = engine_types(
        root, lambda: U6ObjectNames.from_file(root / "LOOK.LZD"), _LIGHT, U6_WEAPONS
    )
    for program in files(root, "GAME.EXE"):
        found.append(
            listed_set(
                "types",
                "spells",
                "Spells",
                program,
                lambda program=program: _spells(program),  # type: ignore[misc]
                noun="spell",
            )
        )
    return found
