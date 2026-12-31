"""Who is in an Ultima VI install, and what they do all day (``titan._meta.list_placed``
provider).

The 256 actors are in the save's ``OBJLIST``, or behind the dungeons' objects in ``LZDNGBLK``
for a new game. Their names are only in their conversations, and what they carry is among the
objects of the map. ``SCHEDULE`` has their days and isn't part of a save. Martian Dreams and
Savage Empire work the same way and use :func:`engine_people` too.

The kinds of monsters are in the program (:mod:`titan.u6.monster_list`).
"""

from __future__ import annotations

__all__ = ["EnginePeople", "engine_people", "list_people"]

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterator, Mapping, Optional, Sequence

from titan._archive_list import files, install_of
from titan._meta import Flavor, MapInfo, PlacedSetInfo
from titan._placed_list import people_set, step, steps_text, words
from titan.placed import Thing
from titan.u6.actor import ALIGNMENT_NAMES, U6Actor, U6Actors
from titan.u6.game_profile import U6_PROFILE, U6GameProfile
from titan.u6.gamestate import U6GameState
from titan.u6.look import U6ObjectNames
from titan.u6.map_list import list_maps
from titan.u6.monster_list import U6_MONSTERS, EngineMonsters, monster_things
from titan.u6.object import U6WorldObjects, read_basetile
from titan.u6.picture_list import (
    avatar_and_strangers,
    object_frame_finder,
    portrait_numbers,
    speaker_names,
)
from titan.u6.placed_list import block_things
from titan.u6.schedule import ACTIVITY_NAMES, U6Schedules

_AVATAR = 1
_VARY = "Each one that comes has up to half more or less health and strengths"
_STATES = ("dead", "asleep", "poisoned", "paralyzed", "protected")


@dataclass(frozen=True)
class EnginePeople:
    """What differs between the games with this engine."""

    root: Path
    maps: Sequence[MapInfo]
    look: Callable[[], U6ObjectNames]
    """Reads what the game calls things and people."""
    actors: Callable[[bytes], Sequence[U6Actor]]
    party: Callable[[bytes], Mapping[int, str]]
    """The names of those who travel with the Avatar, by their numbers."""
    speakers: Callable[[], Mapping[int, str]]
    """Reads what people are called, by their numbers, from the conversations."""
    faces: Sequence[str]
    """The files with a portrait of each person."""
    first_face: int
    """Whose the first portrait is."""
    activities: Mapping[int, str]
    monster_tables: EngineMonsters
    states: Sequence[str] = _STATES
    """The ``is_...`` properties of an actor that say how they are."""
    profile: U6GameProfile = U6_PROFILE
    shared_faces: Callable[[bytes], Mapping[int, Optional[int]]] = lambda objlist: {}
    """Who has another's portrait, or none, by an ``OBJLIST``
    (:func:`titan.u6.picture_list.portrait_numbers`)."""
    magic: bool = True
    """Whether what titan reads as an actor's magic is known to be that."""

    def people(self, save: Optional[Path]) -> Iterator[tuple[int, Thing]]:
        if save is not None:
            world = U6WorldObjects.from_savegame(save)
        else:
            world = U6WorldObjects.from_directory(self.root, profile=self.profile)
        look = self.look()
        basetile = read_basetile(self.root / "BASETILE")
        find = object_frame_finder(self.root)
        names = dict(self.speakers())
        for number, name in self.party(world.objlist_tail).items():
            if name:
                names[number] = name.replace("_", " ")
        faces = portrait_numbers(
            files(self.root, *self.faces),
            self.first_face,
            self.shared_faces(world.objlist_tail),
        )
        maps = {info.key: info.title for info in self.maps}
        levels = [info.key for info in self.maps]
        # The first of them is what the party rides or sails in.
        for actor in self.actors(world.objlist_tail)[1:]:
            number = actor.actor_id
            if not actor.is_active:
                continue
            entry = look.get_entry(actor.tile_num(basetile))
            looks = entry.singular() if entry else ""
            name = names.get(number, "Avatar" if number == _AVATAR else "")
            level = levels[actor.z] if actor.z < len(levels) else ""
            states = [s for s in self.states if getattr(actor, f"is_{s}")]
            carried = world.actor_inventory.get(number, ())
            yield (
                number,
                Thing(
                    actor.obj_n,
                    name or looks,
                    (actor.x, actor.y, actor.z),
                    actor.frame_n,
                    role="person",
                    note=", ".join(
                        filter(
                            None, [looks if name not in ("", looks) else "", *states]
                        )
                    ),
                    details=words(
                        map=maps.get(level, ""),
                        alignment=ALIGNMENT_NAMES[actor.alignment],
                        in_party=actor.is_in_party,
                        met=actor.is_met,
                        level=actor.level,
                        health=actor.hp,
                        strength=actor.strength,
                        dexterity=actor.dexterity,
                        intelligence=actor.intelligence,
                        magic=(actor.magic or None) if self.magic else None,
                        experience=actor.experience or None,
                    ),
                    contents=tuple(
                        block_things(carried, look, basetile, find, on_map=False)
                    ),
                    picture=find(actor.obj_n, actor.frame_n),
                    portrait=(faces[number], 0) if number in faces else None,
                    map=level,
                ),
            )

    def monsters(self, program: Path) -> Iterator[tuple[int, Thing]]:
        world = U6WorldObjects.from_directory(self.root, profile=self.profile)
        actors = self.actors(world.objlist_tail)
        return monster_things(
            program, self.monster_tables, self.look(), self.maps, world, actors
        )

    def schedules(self, path: Path) -> Iterator[tuple[int, Thing]]:
        days = U6Schedules.from_file(path)
        people = dict(self.people(None))
        maps = {info.key: info.title for info in self.maps}
        levels = [info.key for info in self.maps]
        for number, entries in enumerate(days.per_actor):
            if not entries or number not in people:
                continue
            steps = []
            for entry in entries:
                activity = entry.worktype
                day = f"day {entry.day_of_week}, " if entry.day_of_week else ""
                level = levels[entry.z] if entry.z < len(levels) else ""
                steps.append(
                    step(
                        activity,
                        self.activities.get(activity, f"activity {activity:02X}"),
                        f"{day}{entry.hour:02}:00",
                        (entry.x, entry.y, entry.z),
                        details=words(map=maps.get(level, "")),
                        map=level,
                    )
                )
            person = people[number]
            yield (
                number,
                Thing(
                    person.kind,
                    person.name,
                    frame=person.frame,
                    role="person",
                    note=steps_text(steps),
                    details=words(map=person.details.get("map")),
                    contents=tuple(steps),
                    picture=person.picture,
                    portrait=person.portrait,
                    map=person.map,
                ),
            )


def engine_people(game: EnginePeople, save: Optional[Path]) -> list[PlacedSetInfo]:
    """The people of *game*, their schedules, and its monsters."""
    start = files(game.root, "LZDNGBLK") if files(game.root, "LZOBJBLK") else []
    path = save or next(iter(start), None)
    if path is None or not files(game.root, "BASETILE"):
        return []
    pictures = dict(
        pictures="objects",
        portraits="portraits" if files(game.root, *game.faces) else "",
    )
    found = [
        people_set(
            "npcs",
            path,
            lambda: game.people(save),
            f"Save {save.name}" if save else "",
            saves=True,
            **pictures,  # type: ignore[arg-type]
        )
    ]
    for days in files(game.root, "SCHEDULE"):
        found.append(
            people_set(
                "schedules",
                days,
                lambda days=days: game.schedules(days),
                **pictures,  # type: ignore[arg-type]
            )
        )
    for program in files(game.root, "GAME.EXE") if start else []:
        found.append(
            people_set(
                "monsters",
                program,
                lambda program=program: game.monsters(program),
                _VARY,
                pictures="objects",
            )
        )
    return found


def _party(objlist: bytes) -> dict[int, str]:
    members = U6GameState.parse(objlist).party.members
    return {member.actor_id: member.name.strip() for member in members}


def list_people(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    """The game's people, their schedules, and its monsters."""
    install = install_of(flavor, config)
    look = files(install.root, "LOOK.LZD") if install else []
    if install is None or not look:
        return []
    return engine_people(
        EnginePeople(
            install.root,
            list_maps(flavor, config),
            lambda: U6ObjectNames.from_file(look[0]),
            U6Actors.parse,
            _party,
            lambda: speaker_names(files(install.root, "CONVERSE.A", "CONVERSE.B")),
            ("PORTRAIT.A", "PORTRAIT.B", "PORTRAIT.Z"),
            1,
            ACTIVITY_NAMES,
            U6_MONSTERS,
            shared_faces=avatar_and_strangers,
        ),
        save,
    )
