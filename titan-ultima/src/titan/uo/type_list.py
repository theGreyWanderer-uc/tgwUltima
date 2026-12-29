"""What the items and the land of Ultima Online are (a ``titan._meta.list_placed`` provider),
from ``tiledata.mul``, and its spells of Magery, named by the client's texts."""

from __future__ import annotations

__all__ = ["list_types"]

from functools import partial
from pathlib import Path
from typing import Iterator, Optional

from titan._archive_list import files, install_of
from titan._meta import Flavor, PlacedSetInfo
from titan._placed_list import listed_set, type_of
from titan.placed import Thing
from titan.uo.localization import UOCliloc
from titan.uo.spells import effect, read_spells
from titan.uo.tiledata import UOTileData

_WORN = (
    "",
    "one hand",
    "two hands",
    "shoes",
    "trousers",
    "shirt",
    "head",
    "gloves",
    "ring",
    "talisman",
    "neck",
    "hair",
    "waist",
    "inner torso",
    "bracelet",
    "face",
    "beard",
    "middle torso",
    "earrings",
    "arms",
    "cloak",
    "backpack",
    "outer torso",
    "outer legs",
    "inner legs",
    "mount",
)
"""Where something worn goes, by the ``quality`` of a wearable item."""
_KINDS = ("weapon", "armor", "wearable", "container", "door", "light_source")
"""The flags that say best what an item is."""
_SAID = {
    "unknown1": "",
    "unknown2": "",
    "article_a": "",
    "article_an": "",
    "no_shoot": "stops missiles",
    "generic": "stacks",
    "map": "a map",
}
"""Flags in other words than their names; left out where that says nothing."""
_CANT_MOVE = 255


def _flags(names: tuple[str, ...]) -> list[str]:
    return [said for name in names if (said := _SAID.get(name, name.replace("_", " ")))]


def _items(path: Path) -> Iterator[Thing]:
    for tile in UOTileData.from_file(path).statics:
        flags = tile.flag_names
        if not (tile.name.strip() or tile.flags or tile.height):
            continue
        worn = "wearable" in flags
        layer = _WORN[tile.quality] if worn and tile.quality < len(_WORN) else ""
        light = "light_source" in flags
        carried = tile.weight != _CANT_MOVE
        yield type_of(
            tile.tile_id,
            tile.singular,
            *(name.replace("_", " ") for name in _KINDS if name in flags),
            picture=(tile.tile_id, 0),
            weight=tile.weight if carried else None,
            can_be_taken=carried,
            height=tile.height or None,
            worn=layer,
            worn_look=tile.anim_id if worn else None,
            light=tile.quality if light and not worn else None,
            holds=tile.height if "container" in flags else None,
            value=tile.value or None,
            hue=tile.hue or None,
            flags=_flags(flags),
        )


def _land(path: Path) -> Iterator[Thing]:
    for tile in UOTileData.from_file(path).land:
        name = tile.name.strip()
        if not (name or tile.flags):
            continue
        flags = _flags(tile.flag_names)
        yield type_of(
            tile.tile_id,
            name,
            *flags[:2],
            picture=(tile.tile_id, 0),
            slope_texture=tile.texture_id or None,
            flags=flags,
        )


_NOTES = (
    "Only the spells of Magery, as on the official servers; others can have their own rules",
    "Damage is about what 100 Evaluating Intelligence does to someone without resistance",
)


def _spells(texts: Path, drawn: bool) -> Iterator[Thing]:
    entries = UOCliloc.from_file(texts).entries
    for spell in read_spells({number: text.text for number, text in entries.items()}):
        does = effect(spell)
        damage = does.get("damage")
        needs = [f"{spell.magery} Magery"]
        if spell.control_slots:
            needs.append(f"{spell.control_slots} control slots")
        time = spell.casting_time
        yield type_of(
            spell.number,
            spell.name,
            f"spell of circle {spell.circle}",
            f"{damage} damage" if damage else "",
            picture=(spell.picture, 0) if drawn else None,
            description=does.pop("description"),
            incantation=spell.incantation,
            circle=spell.circle,
            mana=spell.mana,
            reagents=spell.reagents,
            needs=needs,
            casting_time=f"{time:g} second{'' if time == 1 else 's'}",
            **does,
        )


def list_types(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    install = install_of(flavor, config)
    root = install.root if install else None
    found = [
        listed_set(
            "types",
            key,
            title,
            path,
            lambda path=path, read=read: read(path),  # type: ignore[misc]
            noun=noun,
            pictures=pictures,
        )
        for path in files(root, "tiledata.mul")
        for key, title, noun, read, pictures in (
            ("objects", "Items", "type", _items, "objects"),
            ("ground", "Ground", "tile", _land, "ground"),
        )
    ]
    drawn = bool(
        files(root, "gumpartLegacyMUL.uop")
        or (files(root, "gumpart.mul") and files(root, "gumpidx.mul"))
    )
    found += [
        listed_set(
            "types",
            "spells",
            "Spells",
            path,
            partial(_spells, path, drawn),
            *_NOTES,
            noun="spell",
            pictures="windows" if drawn else "",
        )
        for path in files(root, "Cliloc.enu")
    ]
    return found
