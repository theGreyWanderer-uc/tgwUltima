"""Who is in an Ultima VIII install (``titan._meta.list_placed`` provider).

The 256 people of a save are items of its ``ITEMCACH.DAT`` as well, wherever they are, and all
they carry is there too; ``NPCDATA.DAT`` has the rest of what's known of them. A new game starts
from the save the game brings, ``SAVEGAME/U8SAVE.000``.

The kinds of monsters are in the program (:mod:`titan.u8.monster_list`). What people do all day is
in the usecode, so there is no list of that.
"""

from __future__ import annotations

__all__ = ["list_people"]

from collections import defaultdict
from pathlib import Path
from typing import Iterator, Optional

from titan._archive_list import child, files, install_of
from titan._meta import Flavor, MapInfo, PlacedSetInfo
from titan._placed_list import people_set, words
from titan.errors import InvalidDataError
from titan.placed import Thing, walk
from titan.u8.map_list import list_maps
from titan.u8.monster_list import monster_things
from titan.u8.npc_names import describe_u8_npc_identity
from titan.u8.picture_list import drawn_shapes
from titan.u8.placed_list import PlacedReader, map_reader
from titan.u8.save_state import U8SaveSnapshot
from titan.u8.shape_names import load_u8_shape_names
from titan.u8.usecode_run import UsecodeClasses, names_of_things

_FREE = ("null", "free_npc", "free_item")
"""What the item cache says of a slot nobody is in."""
_STATES = (
    "dead",
    "poisoned",
    "stunned",
    "in_combat",
    "feign_death",
    "immortal",
    "invincible",
    "withstand_death",
)
_EVERYONES = ("dead", "poisoned", "stunned")
"""The states worth a word next to somebody's name."""


def _people(
    save: Path, typeflag: Path, maps: dict[int, MapInfo]
) -> Iterator[tuple[int, Thing]]:
    snapshot = U8SaveSnapshot.from_path(save)
    for name in ("NPCDATA.DAT", "ITEMCACH.DAT"):
        if name in snapshot.decode_errors:
            raise InvalidDataError(snapshot.decode_errors[name])
    cache, people = snapshot.item_cache, snapshot.npc_data
    if cache is None or people is None:
        raise InvalidDataError(f"{save}: no NPCDATA.DAT and ITEMCACH.DAT in it")
    reader = PlacedReader.of(typeflag)
    inside = defaultdict(list)
    for item in cache.iter_items():
        if item.container_id is not None:
            inside[item.container_id].append(item)
    for npc in people.npcs:
        item = cache.get_item(npc.npc_id)
        slot = cache.slot_membership(npc.npc_id)
        if not npc.npc_id or not item.shape or slot in _FREE:
            continue
        identity = describe_u8_npc_identity(
            {
                "npc_id": npc.npc_id,
                "item_shape": item.shape,
                "slot_membership": slot,
                "item_status": item.status,
            },
            avatar=snapshot.avatar,
        )
        looks = reader.names.get(item.shape, "")
        name = str(identity["npc_name"] or "")
        place = (item.x, item.y, item.z)
        # The map outlives the place of those who aren't anywhere.
        info = maps.get(item.map_num_raw) if any(place) else None
        flags = npc.flag_names()
        frame = npc.full_frame(item.frame_low)
        yield (
            npc.npc_id,
            Thing(
                item.shape,
                name or looks,
                place if info else None,
                frame,
                role="person",
                note=", ".join(
                    [
                        *([looks] if name and looks else []),
                        *(flag for flag in _EVERYONES if flag in flags),
                    ]
                ),
                details=words(
                    map=info.title if info else None,
                    health=npc.hitpoints,
                    strength=npc.strength,
                    dexterity=npc.dexterity,
                    intelligence=npc.intelligence,
                    mana=npc.mana or None,
                    **{state: state in flags for state in _STATES},
                ),
                contents=tuple(
                    reader.thing(held, inside, False)
                    for held in inside.get(npc.npc_id, ())
                ),
                picture=(item.shape, frame),
                map=info.key if info else "",
            ),
        )


def list_people(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    install = install_of(flavor, config)
    fixed = install.resources.get("fixed") if install else None
    typeflag = files(fixed.parent if fixed else None, "TYPEFLAG.DAT")
    if fixed is None or not typeflag:
        return []
    start = files(child(fixed.parent.parent, "SAVEGAME"), "U8SAVE.000")
    if save is None and not start:
        return []
    path = save or start[0]
    usecode = install.resources.get("usecode") if install else None

    def maps() -> dict[int, MapInfo]:
        return {int(info.args["map_num"]): info for info in list_maps(flavor, config)}

    def load() -> Iterator[tuple[int, Thing]]:
        return _people(path, typeflag[0], maps())

    def load_monsters(program: Path) -> Iterator[tuple[int, Thing]]:
        known = maps()
        read = map_reader(fixed, typeflag[0], start[0])
        named = usecode is not None and usecode.is_file()
        shapes = files(fixed.parent, "U8SHAPES.FLX")
        return monster_things(
            program,
            names_of_things(UsecodeClasses.from_file(usecode)) if named else {},  # type: ignore[arg-type]
            load_u8_shape_names(),
            drawn_shapes(shapes[0]) if shapes else None,
            next(iter(files(fixed.parent, "ANIM.DAT")), None),
            (person for _, person in _people(start[0], typeflag[0], known)),
            ((n, egg) for n in known for egg in walk(read(n)) if egg.role == "egg"),
            known,
        )

    found = [
        people_set(
            "npcs",
            path,
            load,
            "" if save else "New game",
            units="world units",
            pictures="objects",
            saves=True,
        )
    ]
    for program in files(fixed.parent.parent, "U8.EXE") if start else []:
        found.append(
            people_set(
                "monsters",
                program,
                lambda program=program: load_monsters(program),
                "Scripts bring some too, at times with numbers of their own",
                pictures="objects",
            )
        )
    return found
