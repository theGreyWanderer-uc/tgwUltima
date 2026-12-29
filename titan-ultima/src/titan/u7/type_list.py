"""What the things of Ultima VII are (a ``titan._meta.list_placed`` provider): their class,
size, weight and flags (``TFA.DAT``, ``SHPDIMS.DAT``, ``WGTVOL.DAT``), and what weapons,
ammunition and armour do (``WEAPONS.DAT``, ``AMMO.DAT``, ``ARMOR.DAT``, ``READY.DAT``), a mod's
files over the game's. The spells are from ``USECODE`` (:mod:`titan.u7.spells`), and what they
throw at someone does what ``WEAPONS.DAT`` says of it."""

from __future__ import annotations

__all__ = ["list_types"]

from pathlib import Path
from typing import Iterator, Mapping, Optional

from titan._meta import Flavor, PlacedSetInfo
from titan._picture_list import listed_names
from titan._placed_list import listed_set, type_of
from titan.errors import InvalidDataError
from titan.placed import Thing
from titan.u7.function_names import flavor_usecode
from titan.u7.picture_list import layers
from titan.u7.placed_list import World, flavor_world
from titan.u7.shape import FIRST_OBJ_SHAPE, U7Shape
from titan.u7.shape_browser import ShapeLibrary, load_library
from titan.u7.shape_properties import ShapeProperties, metadata_entry, properties_for
from titan.u7.spells import REAGENT, effect, page, read_spells, thrown

_CLASSES = {
    "unusable": "scenery",
    "quality": "has a quality",
    "quantity": "comes in numbers",
    "has_hp": "can be broken",
    "quality_flags": "has flags of its own",
    "hatchable": "egg",
    "virtue_stone": "virtue stone",
    "building": "part of a building",
    "human": "person",
}
"""The game's class of a shape in words; the others are said as they are."""
_FLAGS = {
    "solid": "solid",
    "water": "water",
    "light_source": "gives light",
    "door": "door",
    "poisonous": "harms those who touch it",
    "has_sfx": "makes a sound",
    "strange_movement": "moves by itself",
    "transparent": "transparent",
    "translucency": "translucent",
    "barge_part": "part of a ship or cart",
    "occludes": "hides what is behind it",
}
_NOTED = ("gives light", "door")
"""The flags worth a word next to the name."""
_PER_STONE = 10


def _yes(row: Mapping[str, object], key: str) -> bool:
    return str(row.get(key, "0")) not in ("", "0")


def _number(row: Mapping[str, object], key: str) -> int:
    return int(str(row.get(key) or 0))


def _said(names: object) -> str:
    return str(names).replace("|", ", ").replace("_", " ")


def _combat(
    library: ShapeLibrary, props: ShapeProperties, shape: int
) -> tuple[list[str], dict[str, object]]:
    """What fighting with it, or in it, does: in a few words, and in full."""
    notes: list[str] = []
    facts: dict[str, object] = {}
    weapon = props.tables.get("weapon", {}).get(shape)
    if weapon:
        damage = _number(weapon, "exult_damage")
        notes.append(f"weapon, {damage} damage")
        ammunition = _number(weapon, "ammo")
        facts.update(
            damage=damage,
            damage_type=_said(weapon["damage_type_name"]),
            used=_said(weapon["uses_name"]),
            range=_number(weapon, "range"),
            ammunition=library.name(ammunition) if ammunition >= 0 else None,
            always_hits=_yes(weapon, "autohit"),
            lucky=_yes(weapon, "lucky"),
            explodes=_yes(weapon, "explodes"),
            comes_back=_yes(weapon, "returns"),
            powers=_said(weapon["power_names"]),
        )
    ammo = props.tables.get("ammo", {}).get(shape)
    if ammo:
        if not weapon:
            notes.append("ammunition")
        family = _number(ammo, "exult_loaded_family_shape")
        facts.update(
            ammunition_like=library.name(family) if family != shape else None,
            ammunition_damage=_number(ammo, "exult_damage") or None,
            ammunition_powers=_said(ammo["power_names"]),
            afterwards=_said(ammo["drop_type_name"]),
        )
    armour = props.tables.get("armor", {}).get(shape)
    if armour:
        protection = _number(armour, "protection")
        notes.append(f"armour, {protection} protection")
        facts.update(protection=protection)
    ready = props.tables.get("ready", {}).get(shape)
    if ready:
        facts.update(worn=_said(ready["slot_name"]))
    return notes, facts


def _types(library: ShapeLibrary, ground: bool) -> Iterator[Thing]:
    props = properties_for(library)
    windows = props.tables.get("container", {})
    for shape in library.ids:
        if (shape < FIRST_OBJ_SHAPE) != ground:
            continue
        notes, facts = _combat(library, props, shape)
        entry = metadata_entry(library, props, shape)
        if entry is not None:
            kind = entry.shape_class_name
            flags = [_FLAGS[flag] for flag in entry.flag_names() if flag in _FLAGS]
            notes += [flag for flag in flags if flag in _NOTED]
            if kind == "container":
                notes.append("container")
            animation = entry.anim_type_name if entry.anim_type >= 0 else ""
            facts = {
                "class": _CLASSES.get(kind, kind.replace("_", " ")),
                "size": None
                if ground
                else f"{entry.dims_x} x {entry.dims_y} x {entry.dims_z}",
                "weight": entry.weight / _PER_STONE if entry.weight else None,
                "volume": entry.volume or None,
                **facts,
                "flags": flags,
                "animation": _said(animation),
            }
        window = windows.get(shape)
        frames = U7Shape.count_frames_from_data(
            library.archive.effective.records[shape], is_tile=ground
        )
        named = library.frame_names
        looks = [named.get(shape, n) for n in range(frames)] if named else []
        yield type_of(
            shape,
            library.name(shape),
            *notes,
            picture=(shape, 0),
            **facts,
            opens_window=window["gump_shape"] if window else None,
            frames=frames,
            looks_like=listed_names(
                (n for n in looks if n and n != library.name(shape)), shown=12
            ),
        )


def _library(world: World, path: Path) -> ShapeLibrary:
    return load_library(
        world.target,
        world.params.game,
        path,
        exult_flx=world.params.exult_flx_path,
    )


_RESISTED = {
    "sleep": "intelligence",
    "charm": "intelligence",
    "curse": "intelligence",
    "poison": "strength",
    "paralyze": "strength",
}
"""What helps against each thing a hit can do besides damage."""


def _attack(
    library: ShapeLibrary, props: ShapeProperties, shape: int
) -> dict[str, object]:
    """What a spell does that throws *shape* at someone."""
    weapon = props.tables.get("weapon", {}).get(shape)
    if weapon is None:
        return {}
    damage = _number(weapon, "exult_damage")
    powers = str(weapon["power_names"]).split("|")
    return dict(
        damage=damage or None,
        damage_type=_said(weapon["damage_type_name"]) if damage else "",
        range=_number(weapon, "range"),
        always_hits=_yes(weapon, "autohit"),
        resisted_by=next((_RESISTED[p] for p in powers if p in _RESISTED), ""),
    )


def _spells(world: World, path: Path, mod: str, book: bool) -> Iterator[Thing]:
    game = world.params.game
    library = _library(world, path)
    props = properties_for(library)
    frames = library.frame_names
    known = {n: frames.get(REAGENT, n) for n in range(11)} if frames else {}
    spells = read_spells(flavor_usecode(world), game)
    if not spells:
        raise InvalidDataError("USECODE has no script of any spell")
    for spell in spells:
        shape = thrown(spell, game)
        does = _attack(library, props, shape) if shape is not None else {}
        does.update(effect(spell, game))
        damage = does.get("damage")
        yield type_of(
            spell.number,
            spell.name,
            f"spell of circle {spell.circle}" if spell.circle else "linear spell",
            f"{damage} damage" if damage else "",
            f"changed by {mod}" if spell.changed else "",
            picture=page(spell, game) if book else None,
            description=does.pop("description"),
            incantation=spell.incantation,
            circle=spell.circle or None,
            mana=spell.mana or None,
            reagents=spell.reagent_names(known),
            needs=f"level {spell.level}" if spell.level else "",
            **does,
            changed=f"{mod} has a script of its own for this spell. The words of power are "
            "from it; the rest describes the game's own."
            if spell.changed
            else "",
        )


def list_types(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    world = flavor_world(flavor, config)
    if world is None:
        return []
    paths, _ = layers(world.target, "SHAPES.VGA")
    if not paths or not layers(world.target, "TFA.DAT")[0]:
        return []
    found = [
        listed_set(
            "types",
            key,
            title,
            paths[-1],
            lambda ground=key == "ground": _types(_library(world, paths[-1]), ground),  # type: ignore[misc]
            "TFA.DAT",
            pictures=key,
        )
        for key, title in (("objects", "Objects and people"), ("ground", "Ground"))
    ]
    scripts, _ = layers(world.target, "USECODE")
    if scripts and not world.params.custom_game:
        book = bool(layers(world.target, "GUMPS.VGA")[0])
        found.append(
            listed_set(
                "types",
                "spells",
                "Spells",
                scripts[-1],
                lambda: _spells(world, paths[-1], flavor.title, book),
                noun="spell",
                pictures="windows" if book else "",
            )
        )
    return found
