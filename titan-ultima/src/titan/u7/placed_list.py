"""What is on an Ultima VII flavor's maps (``titan._meta.list_placed`` provider).

A map's fixed objects are in its ``U7IFIXnn`` files, a mod's over the game's as Exult shows
them. All that can move or change (containers with what's in them, eggs) is in the ``u7iregNN``
files of a save; those of a new game are in ``INITGAME.DAT``, a mod's own if it brings one.

What the ground's own chunks draw, trees and mountains among it, isn't an object and isn't
listed. What people carry is in a save's ``npc.dat``, so it isn't here either.
"""

from __future__ import annotations

__all__ = ["World", "flavor_world", "list_placed", "shown_frame"]

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterator, Optional

from titan._archive_list import child, files
from titan._meta import Flavor, PlacedSetInfo, flavor_config, list_mods
from titan._placed_list import map_sets, words
from titan.placed import Thing
from titan.u7.map import C_CHUNKS_PER_SCHUNK, C_NUM_SCHUNKS, C_TILES_PER_CHUNK
from titan.u7.map import EggMeta, U7MapObject, U7MapRenderer
from titan.u7.archive_targets import ArchiveTarget
from titan.u7.map_list import list_maps
from titan.u7.picture_list import flavor_target
from titan.u7.save import ALIGNMENT_NAMES, SCHEDULE_TYPE_NAMES, U7Save
from titan.u7.shape import FIRST_OBJ_SHAPE
from titan.u7.world import (
    WorldQueryParams,
    load_ireg_context,
    load_query_metadata,
    object_name,
)

_CONTAINER_KINDS = ("container", "body", "jawbone")
"""The IREG records whose things can hold others."""
_CONTAINER_CLASSES = (6, 13)
"""The shape classes with those records: containers, and people, whose bodies they are."""
_QUANTITY_CLASS = 3
_SCHUNK_TILES = C_CHUNKS_PER_SCHUNK * C_TILES_PER_CHUNK
_ROTATED = 32
"""Added to a frame's number: the frame is shown rotated."""
_EGG_NAMES = {"type_0": "egg", "jukebox": "music egg", "soundsfx": "sound effect egg"}
"""What eggs are called whose type's name says little; others are a ``"monster egg"``."""
_ANY_QUALITY = 255
"""A teleport with this quality has its place in it; others name a path egg."""


def shown_frame(shape: int, frame: int) -> Optional[tuple[int, int]]:
    """The picture of an object from a save: tiles of the ground have none."""
    if shape < FIRST_OBJ_SHAPE:
        return None
    return (shape, frame - _ROTATED if frame >= _ROTATED else frame)


@dataclass(frozen=True)
class World:
    """Where a flavor's files are, and how its objects get their names."""

    target: ArchiveTarget
    static: Path
    patch: Optional[Path]
    """What goes over the game's files: a mod's, or Exult's patch folder."""
    start: Optional[Path]
    """The ``INITGAME.DAT`` of a new game, or a mod's archive with one."""
    params: WorldQueryParams


def flavor_world(flavor: Flavor, config: dict) -> Optional[World]:
    """What there is to read of *flavor*; ``None`` when it has no files of the game."""
    target = flavor_target(flavor, config)
    if target is None or target.static is None:
        return None
    game = "bg" if flavor.game_id == "u7bg" else "si"
    layered = target.patch != target.static and target.patch.is_dir()
    patch = target.patch if layered else None
    mod = None
    if flavor.kind in ("mod", "exult-game"):
        key = flavor.args.get("mod", "")
        mod = next((m for m in list_mods(flavor.game_id, config) if m.key == key), None)
    starts = [mod.paths.get("archive")] if mod is not None else []
    starts += files(patch, "INITGAME.DAT")
    starts += files(target.static, "INITGAME.DAT")
    exult = flavor_config(flavor, config).get("exult", {}).get("paths", {})
    static = str(target.static)
    return World(
        target,
        target.static,
        patch,
        next((path for path in starts if path and path.is_file()), None),
        WorldQueryParams(
            static_dir=static,
            base_static=static,
            patch_dir=str(patch) if patch else None,
            game=game,
            exult_flx_path=exult.get(f"{game}_flx"),
            custom_game=flavor.kind == "exult-game",
        ),
    )


def _number(name: str) -> int:
    """A map file's superchunk: ``u7ireg3a`` -> 58."""
    return int(name[-2:], 16)


def _map_folder(folder: Optional[Path], number: int) -> Optional[Path]:
    return child(folder, f"map{number:02x}") if number else folder


def _fixed_files(folders: list[Optional[Path]], number: int) -> dict[int, Path]:
    """Superchunk -> its ``U7IFIXnn``, from the last of *folders* that has it."""
    found: dict[int, Path] = {}
    for folder in folders:
        for path in files(_map_folder(folder, number), "u7ifix[0-9a-f][0-9a-f]"):
            found[_number(path.name)] = path
    return found


def _movable(source: Path, number: int) -> Iterator[tuple[int, bytes]]:
    """Superchunk and data of each ``u7iregNN`` of map *number* in a save, an
    ``INITGAME.DAT`` or a GAMEDAT folder."""
    pattern = "u7ireg[0-9a-f][0-9a-f]"
    if source.is_dir():
        found = files(_map_folder(source, number), pattern)
        if not found and not number:
            found = files(child(source, "map00"), pattern)
        for path in found:
            yield _number(path.name), path.read_bytes()
        return
    save = U7Save.from_file(str(source))
    start = f"map{number:02x}/u7ireg" if number else "u7ireg"
    seen = set()
    for name in save.entry_names():
        low = name.lower().replace("\\", "/")
        if low.startswith(start) and len(low) == len(start) + 2 and low not in seen:
            seen.add(low)
            data = save.get_data(name)
            if data:
                yield _number(low), data


def _egg(egg: EggMeta, name_of: Callable[[int], str]) -> tuple[str, dict]:
    """What *egg* does in a few words, and all that's known of it."""
    low, high = egg.data1 & 0xFF, egg.data1 >> 8
    kind = egg.type_name
    note = ""
    more: dict[str, object] = {}
    if kind == "monster":
        monster = egg.monster_shape or 0
        name = name_of(monster) or f"#{monster}"
        count = egg.monster_count or 0
        note = f"up to {count} {name}" if count > 1 else name
        more = {
            "monster": monster,
            "monster_frame": egg.monster_frame,
            "monster_count": count,
            "schedule": SCHEDULE_TYPE_NAMES.get(
                egg.monster_schedule or 0, egg.monster_schedule
            ),
            "alignment": ALIGNMENT_NAMES.get(egg.monster_alignment or 0),
        }
    elif kind == "jukebox":
        note = f"song {low}"
        more = {"song": low, "goes_on": bool(high & 1)}
    elif kind == "soundsfx":
        note = f"sound effect {low}"
        more = {"sound_effect": low, "goes_on": bool(high & 1)}
    elif kind == "voice":
        note = f"speech {low}"
        more = {"speech": low}
    elif kind == "usecode":
        note = f"function {egg.data2:04X}"
        more = {"function": f"{egg.data2:04X}", "quality": low}
    elif kind == "missile":
        note = name_of(egg.data1) or f"#{egg.data1}"
        more = {
            "missile": egg.data1,
            "direction": egg.data2 & 0xFF,
            "delay": egg.data2 >> 8,
        }
    elif kind in ("teleport", "intermap"):
        to_map = low if kind == "intermap" else None
        if kind == "teleport" and low != _ANY_QUALITY:
            note = f"to path egg {low}"
            more = {"to_path_egg": low}
        else:
            x = high % C_NUM_SCHUNKS * _SCHUNK_TILES + (egg.data2 & 0xFF)
            y = high // C_NUM_SCHUNKS * _SCHUNK_TILES + (egg.data2 >> 8)
            z = egg.data3 & 0xFF
            note = f"to {x}, {y}, {z}"
            if to_map is not None:
                note += f" on map {to_map:02x}"
            more = {"to_x": x, "to_y": y, "to_z": z, "to_map": to_map}
    elif kind == "weather":
        note = f"weather {low} for {high}" if high else f"weather {low}"
        more = {"weather": low, "lasts": high}
    elif kind == "path":
        note = f"number {low}"
        more = {"path_egg": low}
    elif kind == "button":
        note = f"eggs within {low}"
        more = {"reach": low}
    if egg.probability < 100:
        note += f", {egg.probability}% of the time"
    return note, words(
        type=kind.replace("_", " "),
        **more,
        when=egg.criteria_name.replace("_", " "),
        distance=egg.distance,
        chance_percent=egg.probability,
        only_at_night=egg.nocturnal,
        only_once=egg.once,
        hatched=egg.hatched,
        resets_itself=egg.auto_reset,
    )


def _things(
    fixed: dict[int, Path],
    movable: Optional[Path],
    number: int,
    params: WorldQueryParams,
) -> list[Thing]:
    tfa, names, frames, _ = load_query_metadata(params)
    context = load_ireg_context(params, tfa)
    said: dict[tuple[int, int, int], str] = {}

    def name_of(shape: int) -> str:
        return names.get(shape).strip("\0 ") if names is not None else ""

    def called(obj: U7MapObject) -> str:
        """Names go by shape, frame and quality; there are few of those."""
        key = (obj.shape, obj.frame, obj.quality)
        if key not in said:
            said[key] = object_name(obj, names, frames, tfa).strip("\0 ")
        return said[key]

    def convert(obj: U7MapObject, top: bool = True) -> Thing:
        entry = tfa.get(obj.shape)
        shape_class = entry.shape_class if entry is not None else None
        name = called(obj)
        role = ""
        note = ""
        details: dict[str, object]
        if obj.egg_meta is not None:
            role = "egg"
            kind = obj.egg_meta.type_name
            name = _EGG_NAMES.get(kind, f"{kind} egg".replace("_", " "))
            note, details = _egg(obj.egg_meta, name_of)
        else:
            if obj.ireg_kind in _CONTAINER_KINDS and shape_class in _CONTAINER_CLASSES:
                role = "container"
            many = obj.quality & 0x7F if shape_class == _QUANTITY_CLASS else 0
            note = f"{many}" if many > 1 else ""
            data = obj.ireg_data
            person = data.get("npc_number", -1)
            details = words(
                amount=many or None,
                quality=None if many else obj.quality or None,
                of_person=person if person != -1 else None,
                resistance=(data.get("resistance") or None) if role else None,
                free_to_take=obj.is_okay_to_take,
                invisible=obj.is_invisible,
                temporary=obj.is_temporary,
                fixed=obj.source == "ifix",
            )
        frame = obj.frame
        if not obj.is_extended and frame >= _ROTATED:
            frame -= _ROTATED
        return Thing(
            obj.shape,
            name,
            (obj.tx, obj.ty, obj.tz) if top else None,
            obj.frame,
            role=role,  # type: ignore[arg-type]
            note=note,
            details=details,  # type: ignore[arg-type]
            contents=tuple(convert(inner, False) for inner in obj.children),
            picture=(obj.shape, frame) if obj.shape >= FIRST_OBJ_SHAPE else None,
        )

    found = [
        convert(obj)
        for schunk, path in sorted(fixed.items())
        for obj in U7MapRenderer.parse_ifix(str(path), schunk)
    ]
    if movable is not None:
        for schunk, data in sorted(_movable(movable, number)):
            found += map(
                convert,
                U7MapRenderer.parse_ireg_deep(
                    movable.name, schunk, tfa, data=data, context=context
                ),
            )
    return found


def list_placed(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    """Every map of the flavor."""
    world = flavor_world(flavor, config)
    if world is None:
        return []
    movable = save or world.start
    folders = [world.static, world.patch]
    found: list[PlacedSetInfo] = []
    for info in list_maps(flavor, config):
        number = int(info.args["map_num"])
        fixed = _fixed_files(folders, number)
        paths = list(fixed.values())
        path = movable or (paths[0] if paths else None)
        if path is None:
            continue
        found += map_sets(
            info.key,
            info.title,
            path,
            lambda fixed=fixed, number=number: _things(
                fixed, movable, number, world.params
            ),
            *info.notes,
            f"{len(fixed)} U7IFIX files" if fixed else "",
            pictures="objects",
            saves=True,
        )
    return found
