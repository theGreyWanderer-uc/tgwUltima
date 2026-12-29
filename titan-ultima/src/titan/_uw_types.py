"""What the things of the two Ultima Underworld games are, from ``COMOBJ.DAT``, and what weapons,
armour, containers, lights and food do, from ``OBJECTS.DAT``. Both games store them the same
way, and they're called what ``STRINGS.PAK`` says. The spells are from the games' programs
(:mod:`titan._uw_spells`)."""

from __future__ import annotations

__all__ = ["uw_types"]

from pathlib import Path
from typing import Iterator, Optional

from titan._archive_list import child, files, install_of
from titan._meta import Flavor, PlacedSetInfo
from titan._placed_list import listed_set, type_of
from titan._uw_pictures import icon_numbers, object_names
from titan._uw_spells import (
    FIRST_NAME,
    NAMES,
    effect,
    icon,
    missile,
    read_spells,
    rolled,
)
from titan.placed import Thing
from titan.uw2.object_data import UW2CommonObjectTable, UW2ItemTables
from titan.uw2.strings import GameStrings

_SKILLS = {3: "sword", 4: "axe", 5: "mace", 6: "unarmed"}
_WORN = {
    0: "shield",
    1: "body",
    3: "legs",
    4: "hands",
    5: "feet",
    8: "head",
    9: "finger",
}
_TAKES = {0: "runes", 1: "arrows", 2: "scrolls", 3: "food", 4: "keys"}
_CONDITIONS, _PER_KIND = 5, 6
"""The block of the texts that says what state things are in, and how many words there are for
each kind: from ruined to as new."""
_NEVER_WEARS = 255
_FIST = 15
_PROGRAMS = {"uw1": "UW.EXE", "uw2": "UW2.EXE"}


def _durability(value: int) -> str | int:
    return "never wears" if value == _NEVER_WEARS else value


def _does(
    number: int, items: UW2ItemTables, names: dict[int, str]
) -> tuple[str, dict[str, object]]:
    """What the thing *number* is good for: in a few words, and in full."""
    if weapon := items.melee.get(number):
        best = max(weapon.slash, weapon.bash, weapon.stab)
        return f"weapon, up to {best} damage", {
            "slash": weapon.slash,
            "bash": weapon.bash,
            "stab": weapon.stab,
            "skill": _SKILLS.get(weapon.skill, weapon.skill),
            "durability": _durability(weapon.durability),
        }
    if ranged := items.ranged.get(number):
        if ranged.ammunition is not None:
            shot = names.get(ranged.ammunition) or f"thing {ranged.ammunition}"
            return "weapon", {"shoots": shot}
        return f"missile, {ranged.damage} damage", {"damage": ranged.damage}
    if armour := items.armour.get(number):
        where = _WORN.get(armour.worn, str(armour.worn))
        return (
            f"armour, {armour.protection} protection" if armour.protection else where
        ), {
            "worn": where,
            "protection": armour.protection,
            "durability": _durability(armour.durability),
        }
    if container := items.containers.get(number):
        takes = _TAKES.get(container.accepts)
        return f"holds {takes}" if takes else "container", {
            "holds": container.capacity_tenths / 10 or None,
            "holds_only": takes,
        }
    light = items.lights.get(number)
    if light and light.brightness:
        return "light", {"brightness": light.brightness, "lasts": light.duration}
    if feeds := items.nutrition.get(number):
        return "food" if feeds > 0 else "drink", {"feeds": max(feeds, 0) or None}
    return "", {}


def _types(data: Path, common: Path) -> Iterator[Thing]:
    texts = next(map(GameStrings.from_file, files(data, "STRINGS.PAK")), None)
    names = object_names(texts) if texts else {}
    conditions = texts.blocks.get(_CONDITIONS, ()) if texts else ()
    items = next(map(UW2ItemTables.from_file, files(data, "OBJECTS.DAT")), None)
    for thing in UW2CommonObjectTable.from_file(common).records:
        number = thing.item_id
        name = names.get(number, "")
        if not name and number != _FIST:
            continue
        note, facts = _does(number, items, names) if items else ("", {})
        first = thing.quality_type * _PER_KIND
        states = dict.fromkeys(filter(None, conditions[first : first + _PER_KIND]))
        yield type_of(
            number,
            name,
            note,
            picture=(number, 0),
            **facts,
            weight=thing.mass_tenths / 10 if thing.can_pick_up else None,
            value=thing.monetary_value or None,
            can_be_taken=thing.can_pick_up,
            can_be_stolen=thing.can_be_owned,
            can_be_used=thing.is_usable,
            things_go_on_it=thing.can_place_item,
            acts_on_impact=thing.activate_on_impact,
            may_be=[state.strip() for state in states],
            drawn_as={"npc": "creature", "3d_model": "3D model"}.get(
                thing.render_type_name, ""
            ),
        )


def _spells(game: str, program: Path, data: Optional[Path]) -> Iterator[Thing]:
    texts = next(map(GameStrings.from_file, files(data, "STRINGS.PAK")), None)
    names = texts.blocks.get(NAMES, ())[FIRST_NAME:] if texts else ()
    items = next(map(UW2ItemTables.from_file, files(data, "OBJECTS.DAT")), None)
    icons = icon_numbers(data)
    for spell in read_spells(program.read_bytes(), game):
        does = effect(spell, game)
        sent = items.ranged.get(missile(spell, game) or -1) if items else None
        if sent:
            does["damage"] = rolled(sent.damage)
        damage = does.get("damage")
        shown = icons.get(number) if (number := icon(spell, game)) is not None else None
        yield type_of(
            spell.number,
            names[spell.number].strip() if spell.number < len(names) else "",
            f"spell of circle {spell.circle}"
            if spell.circle
            else "spell without runes",
            f"{damage} damage" if damage else "",
            picture=None if shown is None else (shown, 0),
            description=does.pop("description", ""),
            incantation=spell.incantation,
            circle=spell.circle or None,
            mana=spell.mana or None,
            needs=f"level {spell.level}" if spell.level else "",
            **does,
        )


def uw_types(flavor: Flavor, config: dict) -> list[PlacedSetInfo]:
    install = install_of(flavor, config)
    data: Optional[Path] = child(install.root, "DATA") if install else None
    game = flavor.game_id
    found = [
        listed_set(
            "types",
            "objects",
            "Objects and creatures",
            path,
            lambda path=path: _types(data, path),  # type: ignore[misc,arg-type]
            "OBJECTS.DAT",
            pictures="objects",
        )
        for path in files(data, "COMOBJ.DAT")
    ]
    for program in files(install.root if install else None, _PROGRAMS[game]):
        found.append(
            listed_set(
                "types",
                "spells",
                "Spells",
                program,
                lambda program=program: _spells(game, program, data),  # type: ignore[misc]
                noun="spell",
                pictures="icons" if files(data, "SPELLS.GR") else "",
            )
        )
    return found
