"""What is on an Ultima VI install's maps (``titan._meta.list_placed`` provider).

A new game's objects are in ``LZOBJBLK`` (the surface) and ``LZDNGBLK`` (the dungeons); a save
has them in its ``OBJBLK`` files. Martian Dreams and Savage Empire work the same way and use
:func:`engine_maps` too.

The game's files don't say which things are containers, so only those holding something count
as one. What people carry is listed with them, not here.
"""

from __future__ import annotations

__all__ = ["block_things", "engine_maps", "list_placed"]

from functools import partial
from pathlib import Path
from typing import Callable, Collection, Iterable, Optional

from titan._archive_list import files, install_of
from titan._files import game_file
from titan._meta import Flavor, PlacedSetInfo
from titan._placed_list import map_sets, words
from titan.placed import Thing, contents_text
from titan.u6.actor import ALIGNMENT_NAMES
from titan.u6.game_profile import U6_PROFILE, U6GameProfile
from titan.u6.look import U6ObjectNames
from titan.u6.object import EGG_OBJ_N, U6Object, U6WorldObjects, read_basetile
from titan.u6.picture_list import object_frame_finder

DUNGEON_LEVELS = 5
CERTAIN = 100
"""An egg's chance from which on it always brings something, and at exactly this all of it. With
any other, even the few of 101, how many come is left to chance."""
_TIMES = ("", "by day", "by night")
"""When an egg can bring something, by the tens of its quality. The ones are the alignment of
who comes."""
_SERPENT = 0x19D
"""Always comes alone; the number in its egg is how long it is."""


def block_things(
    objects: Iterable[U6Object],
    names: U6ObjectNames,
    basetile: tuple[int, ...],
    find: Callable[[int, int], Optional[tuple[int, int]]],
    egg: int = EGG_OBJ_N,
    on_map: bool = True,
    alone: Collection[int] = (),
    hatches: Callable[[int], bool] = lambda quality: True,
    comes: Optional[Callable[[U6Object, U6Object], str]] = None,
) -> list[Thing]:
    """*objects* and what is in them. *find* gives an object's picture. What someone carries
    isn't *on_map*. Of the things *alone*, an egg brings one whatever number it has. *hatches*
    says of an egg's quality whether it ever brings anything. *comes* says how many of something
    an egg brings (``"up to 3"``, ``""`` for one), for a game where that isn't as in Ultima VI, and
    whose eggs have no time of day and take no side."""

    def convert(obj: U6Object, top: bool = on_map) -> Thing:
        entry = names.get_entry(obj.tile_num(basetile))
        name = entry.singular() if entry else ""
        amount = 0
        note = ""
        # Things that come in numbers have a plural, and a second byte for the number.
        if entry and entry.name != name:
            amount = obj.qty + (obj.quality << 8)
            note = f"{amount:,}" if amount > 1 else ""
        contents = tuple(convert(inner, False) for inner in obj.contains)
        is_egg = obj.obj_n == egg
        if is_egg:
            name = "egg"
            note = _egg_note(
                obj, contents, comes or partial(_many, alone), comes is None
            )
            if not hatches(obj.quality):
                note = f"never hatches ({note})"
        when, side = divmod(obj.quality, 10) if is_egg else (0, 0)
        known = is_egg and when < len(_TIMES) and side <= len(ALIGNMENT_NAMES)
        known = known and comes is None
        return Thing(
            obj.obj_n,
            name,
            (obj.x, obj.y, obj.z) if top else None,
            obj.frame_n,
            role="egg" if is_egg else "",
            note=note,
            details=words(
                amount=amount or None,
                readied=obj.is_readied,
                chance_percent=min(obj.qty, CERTAIN) if is_egg else None,
                only_by_day=known and when == 1,
                only_at_night=known and when == 2,
                never_hatches=is_egg and not hatches(obj.quality),
                alignment=ALIGNMENT_NAMES.get(side) if known else None,
                quantity=None if amount or is_egg else obj.qty or None,
                quality=None if amount or known else obj.quality or None,
                free_to_take=obj.is_ok_to_take,
                invisible=obj.is_invisible,
                charmed=obj.is_charmed,
                temporary=obj.is_temporary,
                lit=obj.is_lit,
            ),
            contents=contents,
            picture=find(obj.obj_n, obj.frame_n),
        )

    return [convert(obj) for obj in objects]


def _many(alone: Collection[int], egg: U6Object, template: U6Object) -> str:
    """How many like *template* an egg of Ultima VI or Martian Dreams brings."""
    many = template.qty if template.obj_n not in alone else 1
    most = "up to " if egg.qty != CERTAIN else ""
    return f"{most}{many}" if many > 1 else ""


def _egg_note(
    egg: U6Object,
    brings: tuple[Thing, ...],
    comes: Callable[[U6Object, U6Object], str],
    timed: bool,
) -> str:
    """``"up to 2 sea serpent, by night, 75% of the time"``."""
    said = [
        f"{comes(egg, template)} {thing.name or f'#{thing.kind}'}".strip()
        for template, thing in zip(egg.contains, brings)
    ]
    when = egg.quality // 10 if timed else 0
    known = [
        " and ".join(said) if len(said) < 4 else contents_text(brings),
        _TIMES[when] if when < len(_TIMES) else "",
        "" if egg.qty >= CERTAIN else f"{egg.qty}% of the time",
    ]
    return ", ".join(filter(None, known))


def engine_maps(
    root: Path,
    save: Optional[Path],
    names: Callable[[], U6ObjectNames],
    levels: tuple[str, str],
    profile: U6GameProfile = U6_PROFILE,
    egg: int = EGG_OBJ_N,
    alone: Collection[int] = (),
    hatches: Callable[[int], bool] = lambda quality: True,
    comes: Optional[Callable[[U6Object, U6Object], str]] = None,
    below: int = DUNGEON_LEVELS,
) -> list[PlacedSetInfo]:
    """The sets of the surface and of the *levels* (their key and their title) *below* it, of a
    game with this engine."""
    blocks = files(root, "LZOBJBLK")
    tables = files(root, "BASETILE")
    if save is not None:
        blocks = files(game_file(save, "OBJBLKAA").parent, "OBJBLKAA")
    if not (blocks and tables):
        return []

    def read(level: Optional[int]) -> list[Thing]:
        if save is not None:
            world = U6WorldObjects.from_savegame(save)
        else:
            world = U6WorldObjects.from_directory(root, profile=profile)
        there = world.iter_surface() if level is None else world.iter_dungeon(level)
        basetile = read_basetile(tables[0])
        find = object_frame_finder(root)
        return block_things(
            there,
            names(),
            basetile,
            find,
            egg,
            alone=alone,
            hatches=hatches,
            comes=comes,
        )

    where = f"Save {save.name}" if save is not None else ""
    path = save if save is not None else blocks[0]
    more = dict(pictures="objects", saves=True)
    found = map_sets("surface", "Surface", path, lambda: read(None), where, **more)
    dungeons = files(root, "LZDNGBLK")
    if save is None:
        if not dungeons:
            return found
        path = dungeons[0]
    for level in range(below):
        key, title = f"{levels[0]}:{level}", f"{levels[1]} {level}"
        found += map_sets(
            key, title, path, lambda level=level: read(level), where, **more
        )
    return found


def list_placed(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    """The surface and each dungeon level."""
    install = install_of(flavor, config)
    look = files(install.root, "LOOK.LZD") if install else []
    if install is None or not look:
        return []
    return engine_maps(
        install.root,
        save,
        lambda: U6ObjectNames.from_file(look[0]),
        ("dungeon", "Dungeon level"),
        alone=(_SERPENT,),
    )
