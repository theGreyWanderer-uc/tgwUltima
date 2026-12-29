"""What moves in an Ultima Online client (``titan._meta.list_animations`` provider): its people
and creatures, what they wear, items with several pictures in turn, and its film.

A *body* has a number, and ``mobtypes.txt`` says what sort it is and with that what its moves
are. Which file its pictures are in takes several tables (:class:`UOAnimationResolver`): one
of the five pairs of ``anim*.mul``, or the ``AnimationFrame*.uop`` archives for the newer ones.
Five of the eight sides are stored; the game shows three of them mirrored as well.
"""

from __future__ import annotations

__all__ = ["list_animations"]

from functools import lru_cache
from pathlib import Path
from typing import Iterable, Mapping, Optional

from titan._animation_list import FACING_VIEWER, animation_set, said
from titan._archive_list import child, files, install_of
from titan._meta import AnimationSetInfo, Flavor
from titan._picture_list import listed_names
from titan._video import film_set
from titan.animations import Animation, AnimationSet, Figure, Move, mirrored
from titan.errors import InvalidDataError
from titan.pictures import Frame
from titan.uo.animation import (
    UOAnimationDecoder,
    UOAnimationPixels,
    action_names,
    load_mobtype_flags,
    load_mobtypes,
)
from titan.uo.animdata import UOAnimData
from titan.uo.animnames import load_animation_body_names
from titan.uo.animresolve import UOAnimationResolver, UOAnimationSequence
from titan.uo.definfo import load_all_defs
from titan.uo.hue import UOHuesFile
from titan.uo.picture_list import WEARABLE
from titan.uo.render import MulIndexReader, UOArtSource, UOHueTable, color16_image
from titan.uo.tiledata import UOTileData
from titan.uo.uop import UOPArchive, hash_uop_path

_SIDES: Mapping[str, tuple[int, bool]] = {
    "southeast": (0, False),
    "south": (1, False),
    "southwest": (2, False),
    "west": (3, False),
    "northwest": (4, False),
    "north": (3, True),
    "northeast": (2, True),
    "east": (1, True),
}
"""Where a body looks -> the direction stored for it, and whether that is shown mirrored."""
_BODIES = 2048
_MOST_MOVES = 100
_STEP = 100
"""Milliseconds between two frames of a body. The files don't say; the game itself goes from 80
to 120, by how fast someone is."""
_TICK = 50
"""What an item's interval counts, in milliseconds."""
_ANIMATED = 0x01000000
"""The flag of an item whose pictures the game shows in turn."""
_FILMS = {"intro": "Introduction"}


class _Bodies:
    """The moves of all bodies, wherever they are stored."""

    def __init__(self, root: Path) -> None:
        self._root = root
        self.kinds = load_mobtypes(_named(root, "mobtypes.txt"))
        flags = load_mobtype_flags(_named(root, "mobtypes.txt"))
        sequence = next(iter(files(root, "AnimationSequence.uop")), None)
        self._resolver = UOAnimationResolver(
            defs=load_all_defs(root),
            sequence=UOAnimationSequence.from_file(sequence) if sequence else None,
            mobtype_flags=flags,
        )
        self._stored = {
            f"anim{n if n > 1 else ''}": MulIndexReader(mul, index)
            for n in range(1, 7)
            for mul, index in zip(
                files(root, f"anim{n if n > 1 else ''}.mul"),
                files(root, f"anim{n if n > 1 else ''}.idx"),
            )
        }
        self._archives = [
            UOPArchive(path) for path in files(root, "AnimationFrame*.uop")
        ]
        self._newer = {body for body, flag in flags.items() if flag & 0x10000}
        self._hues: Optional[UOHueTable] = None

    def _packed(self, body: int, group: int) -> Optional[tuple[UOPArchive, int]]:
        """The archive with a move of a newer body, and its hash there."""
        name = hash_uop_path(f"build/animationlegacyframe/{body:06d}/{group:02d}.bin")
        for archive in self._archives:
            if name in archive.entries_by_hash:
                return archive, name
        return None

    def moves(self, body: int) -> tuple[Move, ...]:
        """What *body* does."""
        names = action_names(self.kinds.get(body, ("", _category(body)))[1])
        found = {}
        if body in self._newer:
            used = set()
            for number, name in enumerate(names):
                group = self._resolver.resolve(
                    body=body, action=number, direction=0
                ).final_action
                if group not in used and self._packed(body, group):
                    found[group] = name
                    used.add(group)
            for group in range(_MOST_MOVES):
                if group not in used and self._packed(body, group):
                    found[group] = f"move {group}"
        if not found:
            for number, name in enumerate(names):
                where = self._resolver.resolve(body=body, action=number, direction=0)
                reader = self._stored.get(where.final_set)
                if reader is not None and reader.has(where.raw_entry):
                    found[number] = name if name != "unknown" else f"move {number}"
        return tuple(
            Move(number, said(name), FACING_VIEWER) for number, name in found.items()
        )

    def frames(self, body: int, move: int, direction: int) -> list[UOAnimationPixels]:
        if body in self._newer and (packed := self._packed(body, move)):
            archive, name = packed
            data = archive.read_entry(archive.entries_by_hash[name])
            return UOAnimationDecoder.uop_pixels(data, direction)
        where = self._resolver.resolve(body=body, action=move, direction=direction)
        reader = self._stored.get(where.final_set)
        data = reader(where.raw_entry) if reader else None
        return UOAnimationDecoder.pixels(data) if data else []

    def looks_like(self, body: int) -> tuple[int, int]:
        """The body whose pictures *body* shows, and the hue they get."""
        if body in self._newer and self._packed(body, 0):
            return body, 0
        where = self._resolver.resolve(body=body, action=0, direction=0)
        return where.bodydef_body, where.bodydef_hue or 0

    def dyed(self, frame: UOAnimationPixels, hue: int) -> Frame:
        """A frame in the colours of *hue*, which counts from 1."""
        pixels = frame.pixels
        if hue > 0:
            if self._hues is None:
                self._hues = UOHueTable(
                    UOHuesFile.from_file(_named(self._root, "hues.mul"))
                )
            pixels = self._hues.apply(pixels, hue, partial=False)
        return Frame(color16_image(pixels), frame.anchor)

    def read(self, body: int, move: int, side: str) -> Animation:
        direction, mirror = _SIDES[side]
        frames = self.frames(body, move, direction)
        if not frames:
            raise InvalidDataError(f"body {body} has no pictures of move {move}")
        like, hue = self.looks_like(body)
        shown = [self.dyed(frame, hue) for frame in frames]
        if mirror:
            shown = [mirrored(frame) for frame in shown]
        details: dict[str, str | int | float] = {"frames": len(shown)}
        if like != body:
            details["looks_like"] = like
            details["hue"] = hue
        return Animation.of_frames(shown, [_STEP] * len(shown), details)


def _named(root: Path, name: str) -> Path:
    return next(iter(files(root, name)), root / name)


def _category(body: int) -> str:
    """What sort a body is that ``mobtypes.txt`` leaves out, by its number."""
    return "high" if body < 200 else "low" if body < 400 else "people"


def _figures(
    bodies: _Bodies, wanted: Iterable[int], names: Mapping[int, str]
) -> list[Figure]:
    found = []
    for body in wanted:
        moves = bodies.moves(body)
        if moves:
            found.append(Figure(body, names.get(body, ""), moves))
    return found


def _open_creatures(root: Path) -> AnimationSet:
    bodies = _Bodies(root)
    known = load_animation_body_names(client=root)
    names = {body: listed_names(known.names_for(body)) for body in range(_BODIES)}
    wanted = (
        body
        for body in range(_BODIES)
        if bodies.kinds.get(body, ("", ""))[0] != "equipment"
        and (body in bodies.kinds or body < 400)
    )
    return AnimationSet(_figures(bodies, wanted, names), bodies.read)


def _open_worn(root: Path, tiledata: Optional[Path]) -> AnimationSet:
    bodies = _Bodies(root)
    items: dict[int, list[str]] = {}
    for item in UOTileData.from_file(tiledata).statics if tiledata else ():
        if item.flags & WEARABLE and item.anim_id:
            items.setdefault(item.anim_id, []).append(item.singular)
    names = {body: listed_names(worn) for body, worn in items.items()}
    wanted = sorted(
        body for body, (kind, _) in bodies.kinds.items() if kind == "equipment"
    )
    return AnimationSet(_figures(bodies, wanted, names), bodies.read)


def _open_things(root: Path, table: Path, tiledata: Optional[Path]) -> AnimationSet:
    entries = UOAnimData.from_file(table).entries
    statics = UOTileData.from_file(tiledata).statics if tiledata else []
    items = {item.tile_id: item for item in statics}
    art = UOArtSource.from_client(root)
    there = set(art.static_ids())

    def pictures(number: int) -> list[int]:
        return [
            number + offset
            for offset in entries[number].active_offsets
            if number + offset in there
        ]

    @lru_cache(maxsize=8)
    def read(number: int, _move: int, _side: str) -> Animation:
        shown = []
        for picture in pictures(number):
            pixels = art.static(picture)
            if pixels is not None:
                height, width = pixels.shape
                shown.append(Frame(color16_image(pixels), (width // 2, height - 1)))
        step = max(1, entries[number].frame_interval) * _TICK
        return Animation.of_frames(
            shown, [step] * len(shown), {"frames": len(shown), "interval": step}
        )

    figures = [
        Figure(number, items[number].singular, (Move(0),))
        for number in sorted(entries)
        if number in items
        and items[number].flags & _ANIMATED
        and len(set(pictures(number))) > 1
    ]
    return AnimationSet(figures, read)


def list_animations(flavor: Flavor, config: dict) -> list[AnimationSetInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    root = install.root
    tiledata = next(iter(files(root, "tiledata.mul")), None)
    stored = files(root, "anim.mul") + files(root, "AnimationFrame*.uop")
    speed = "The files don't say how fast"
    found = []
    if stored:
        found = [
            animation_set(
                "creatures",
                "People & creatures",
                stored[0],
                lambda: _open_creatures(root),
                speed,
                noun="creature",
            ),
            animation_set(
                "worn",
                "Clothes, armour and weapons",
                stored[0],
                lambda: _open_worn(root, tiledata),
                speed,
                noun="item",
            ),
        ]
    for table in files(root, "animdata.mul"):

        def things(table: Path = table) -> AnimationSet:
            return _open_things(root, table, tiledata)

        if files(root, "artLegacyMUL.uop") or files(root, "art.mul"):
            found.append(animation_set("things", "Items", table, things, noun="item"))
    if films := files(child(root, "Music"), "*.bik") + files(root, "*.bik"):
        found.append(
            animation_set(
                "cutscenes",
                "Cutscenes",
                films[0],
                lambda: film_set(
                    (n, _FILMS.get(path.stem.casefold(), path.stem), path)
                    for n, path in enumerate(films)
                ),
                noun="cutscene",
            )
        )
    return found
