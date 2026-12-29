"""Who is in an Ultima IX install, what they do, and its monsters
(``titan._meta.list_placed`` provider).

People are records of ``runtime/NPC.FLX``, or of a save's ``processes.dat``. Some records are
only there to be copied whenever the game needs another goblin or guard; those are its monsters.
What people carry isn't listed: how a save ties it to them isn't known.

``static/activity.flx`` has what a person does, as sequences of steps that go by how long
something takes far more often than by the time of day. The first one is what they start with;
the others are called by it or by what happens in the game.
"""

from __future__ import annotations

__all__ = ["list_people"]

from collections import defaultdict
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Callable, Iterator, Mapping, Optional

from titan._archive_list import child, files, install_of
from titan._meta import Flavor, MapInfo, PlacedSetInfo
from titan._placed_list import people_set, step, steps_text, words
from titan.placed import Thing
from titan.u9.activity import U9Activities, U9ActivityRecord, U9ActivityStep
from titan.u9.map_list import list_maps
from titan.u9.nonfixed import U9Nonfixed
from titan.u9.npc import U9Npc, U9Npcs, U9NpcState, U9NpcTrait
from titan.u9.placed_list import MARKER, by_region
from titan.u9.savegame import U9SaveArchive
from titan.u9.triggers import TRIGGER_PHASE_MEANINGS
from titan.u9.typename import U9TypeNames

_AVATAR = 0
Place = tuple[int, int, int]


def _said(name: Optional[str]) -> str:
    return (name or "").replace("_", " ")


@dataclass
class _People:
    runtime: Path
    static: Path
    maps: Mapping[int, MapInfo]
    save: Optional[Path]

    @cached_property
    def new_game(self) -> Optional[U9Npcs]:
        return next(map(U9Npcs.from_file, files(self.runtime, "NPC.FLX")), None)

    def records(self) -> Iterator[U9Npc]:
        """The people of the save, or of a new game."""
        if self.save is None:
            yield from self.new_game or ()
            return
        data = U9SaveArchive.from_file(self.save).processes.data
        yield from U9Npcs.from_process_bytes(data)

    def people(self) -> Iterator[tuple[int, Thing]]:
        for npc in self.records():
            if not _is_kind(npc) and (npc.name or npc.is_slot_used):
                yield npc.index, self.person(npc)

    def person(self, npc: U9Npc) -> Thing:
        info = self.maps.get(npc.region) if npc.is_slot_used else None
        flags = npc.state_flags
        return Thing(
            npc.index,
            npc.name or ("Avatar" if npc.index == _AVATAR else ""),
            npc.position if info else None,
            role="person",
            note=", ".join(_traits(npc)),
            details=words(
                map=info.title if info else None,
                female=npc.is_female,
                **_strengths(npc),
                cannot_die=U9NpcState.CANNOT_DIE in flags,
                asleep=U9NpcState.SLEEPING in flags,
                hidden=U9NpcState.HIDDEN in flags,
                name_known=U9NpcState.NAME_REVEALED in flags,
            ),
            map=info.key if info else "",
        )

    def monsters(self) -> Iterator[tuple[int, Thing]]:
        for npc in self.new_game or ():
            if not _is_kind(npc):
                continue
            traits = _traits(npc)
            yield (
                npc.index,
                Thing(
                    npc.index,
                    npc.name,
                    role="monster",
                    note=", ".join(
                        [
                            f"health {npc.health_max}",
                            f"armour {npc.armor_rating}",
                            *traits,
                        ]
                    ),
                    details=words(female=npc.is_female, **_strengths(npc)),
                ),
            )

    @cached_property
    def markers(self) -> Mapping[int, Callable[[int], Optional[Place]]]:
        """Region -> where the marker with a number is, if there's just one."""

        class Regions(dict[int, Callable[[int], Optional[Place]]]):
            def __missing__(regions, region: int) -> Callable[[int], Optional[Place]]:
                spots: dict[int, list[Place]] = defaultdict(list)
                if region in movable:
                    for thing in U9Nonfixed.from_file(movable[region]).entities():
                        if thing.type_index == MARKER:
                            spot = (thing.world_x, thing.world_y, thing.z)
                            spots[thing.link].append(spot)
                known = {link: at[0] for link, at in spots.items() if len(at) == 1}
                regions[region] = known.get
                return known.get

        movable = by_region(self.runtime, "nonfixed")
        return Regions()

    def schedules(self, path: Path) -> Iterator[tuple[int, Thing]]:
        days = U9Activities.from_file(path)
        names = next(
            map(U9TypeNames.from_file, files(self.static, "TYPENAME.FLX")), None
        )
        for npc in self.new_game or ():
            if npc.index >= days.num_entries:
                break
            activity = days.activity(npc.index)
            if activity is None or not activity.records:
                continue
            titles = {record.ordinal: record.name for record in activity.records}
            region = npc.region
            done = []
            for record in activity.records:
                steps, region = self.steps(record, region, titles, names)
                if not steps:
                    continue
                done.append(
                    step(
                        record.ordinal,
                        record.name or f"Sequence {record.ordinal}",
                        note=steps_text(steps),
                        contents=tuple(steps),
                    )
                )
            if not done:
                continue
            info = self.maps.get(npc.region) if npc.is_slot_used else None
            yield (
                npc.index,
                Thing(
                    npc.index,
                    npc.name,
                    role="person",
                    note=steps_text(
                        inner for outer in done for inner in outer.contents
                    ),
                    details=words(map=info.title if info else None),
                    contents=tuple(done),
                    map=info.key if info else "",
                ),
            )

    def steps(
        self,
        record: U9ActivityRecord,
        region: int,
        titles: Mapping[int, str],
        names: Optional[U9TypeNames],
    ) -> tuple[list[Thing], int]:
        """What is done in *record*, begun in *region*, and the region it ends in."""
        found = []
        for done in record.steps:
            name, more = _does(done, titles, names)
            point = None
            if done.movement_points:
                point = done.movement_points[1]
            elif done.relocation_target:
                point, region = done.relocation_target
            place = self.markers[region](point) if point is not None else None
            info = self.maps.get(region) if place else None
            minute = done.scheduled_minute
            found.append(
                step(
                    done.opcode,
                    name,
                    f"{minute // 60:02}:{minute % 60:02}" if minute else "",
                    place,
                    details=words(
                        map=info.title if info else None,
                        **more,
                        point=point,
                        seconds=done.duration_value or None,
                    ),
                    map=info.key if info else "",
                )
            )
        return found, region


def _does(
    done: U9ActivityStep, titles: Mapping[int, str], names: Optional[U9TypeNames]
) -> tuple[str, dict[str, object]]:
    """What a step is called, and what else is known of it."""
    code = done.opcode
    if done.movement_points:
        return "walk carefully" if code == 2 else "walk", {}
    if done.relocation_target:
        return "appear elsewhere", {}
    if done.npc_action_kind is not None:
        kind = done.npc_action_kind
        name = "do nothing" if kind.name == "none" else _said(kind.name)
        return name or f"action {kind.value}", {
            "argument": done.parameter_1 or None,
            "does_nothing": not kind.performed,
        }
    if done.conversation_topic is not None:
        return "talk", {"topic": done.conversation_topic}
    if done.object_selector is not None:
        kind_name = names.name_for(done.object_selector) if names else None
        return f"use {(kind_name or 'something').strip()}", {
            "object": done.object_selector
        }
    if done.sequence_ordinal is not None:
        title = titles.get(done.sequence_ordinal) or f"{done.sequence_ordinal}"
        return f"{'do' if code == 7 else 'go on with'} {title}", {
            "sequence": done.sequence_ordinal
        }
    if done.trigger_phase is not None:
        phases = tuple(TRIGGER_PHASE_MEANINGS)
        phase = done.trigger_phase
        said = phases[phase] if phase < len(phases) else f"{phase}"
        return "run a trigger", {"trigger": f"{said}"}
    if done.branch_label is not None:
        label = done.branch_label
        return ("mark" if code == 0x0B else "go to mark"), {"mark": label}
    return ("nothing" if not code else done.semantic_name), {}


def _is_kind(npc: U9Npc) -> bool:
    """Whether *npc* is there to be copied rather than somebody."""
    return not npc.is_slot_used and U9NpcState.CLONED_ARCHETYPE in npc.state_flags


def _traits(npc: U9Npc) -> list[str]:
    said = []
    if U9NpcTrait.BOSS in npc.trait_flags:
        said.append("boss")
    if U9NpcTrait.UNDEAD_BODY in npc.trait_flags:
        said.append("undead")
    return said


def _strengths(npc: U9Npc) -> dict[str, object]:
    weapon = _said(npc.active_weapon_category_name)

    def level(code: int) -> Optional[int]:
        """A dozen records have the level in the wrong bytes, which makes it millions."""
        return code if 0 < code < 256 else None

    return {
        "health": npc.health_max,
        "mana": npc.mana_max or None,
        "armour": npc.armor_rating or None,
        "might": level(npc.might_code),
        "agility": level(npc.agility_code),
        "intellect": level(npc.intellect_code),
        "fights_as": _said(npc.combat_behavior_name),
        "moves_as": _said(npc.movement_behavior_name),
        "weapon": weapon if weapon != "fists" else None,
        "spells": npc.known_spell_names,
    }


def list_people(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    install = install_of(flavor, config)
    static = child(install.root, "static") if install else None
    runtime = child(install.root, "runtime") if install else None
    if static is None or runtime is None:
        return []
    table = files(runtime, "NPC.FLX")
    activities = files(static, "activity.flx")

    def read() -> _People:
        maps = {
            int(info.key.partition(":")[2]): info for info in list_maps(flavor, config)
        }
        return _People(runtime, static, maps, save)

    found = []
    if save is not None or table:
        found.append(
            people_set(
                "npcs",
                save or table[0],
                lambda: read().people(),
                units="world units",
                saves=True,
            )
        )
    if table and activities:
        found.append(
            people_set(
                "schedules",
                activities[0],
                lambda: read().schedules(activities[0]),
                units="world units",
            )
        )
    if table:
        found.append(people_set("monsters", table[0], lambda: read().monsters()))
    return found
