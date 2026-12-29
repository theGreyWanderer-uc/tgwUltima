"""Who is in an Ultima VII flavor, what they do all day, and its monsters
(``titan._meta.list_placed`` provider).

People are in the ``npc.dat`` of a save, or of the ``INITGAME.DAT`` a new game starts from, with
all they carry. Their days are in ``schedule.dat``: a step for some of the eight times of a day,
each lasting until the next. Serpent Isle's comes with the new game, Black Gate's is among the
game's files. ``MONSTERS.DAT`` has what all of a kind have in common, and ``EQUIP.DAT`` what
they may carry when they appear.
"""

from __future__ import annotations

__all__ = ["list_people", "name_finder"]

from pathlib import Path
from typing import Callable, Iterable, Iterator, Optional, Sequence

from titan._archive_list import files
from titan._meta import Flavor, MapInfo, PlacedSetInfo, list_pictures
from titan._placed_list import people_set, step, steps_text, words
from titan.errors import InvalidDataError
from titan.placed import Thing
from titan.u7 import monster_browser
from titan.u7.map_list import list_maps
from titan.u7.monster import U7MonsterDefinition
from titan.u7.npc_browser import Session, Source, load_session
from titan.u7.placed_list import World, flavor_world, shown_frame
from titan.u7.save import U7NPC, U7NPCInventoryItem, U7ScheduleEntry
from titan.u7.world import load_query_metadata

_HOURS = 3
"""How long each of the eight times of a day lasts."""
_ALL_DAYS = 0x7F
_NOWHERE = (0, 0, 0)
_MAIN_MAP = 0
_EVERY_CASE = 100


def name_finder(world: World) -> Callable[..., str]:
    """What an object of some shape, frame and quality is called."""
    tfa, names, frames, _ = load_query_metadata(world.params)

    def name_of(shape: int, frame: int = 0, quality: int = -1) -> str:
        if frames is None:
            said = names.get(shape) if names is not None else ""
        else:
            entry = tfa.get(shape)
            kind = entry.shape_class if entry is not None else None
            said = frames.label(
                shape,
                frame,
                names,
                quality=quality if kind in (2, 6, 7, 11) else -1,
                has_quality=kind in (2, 6, 7, 11, 12, 13) if entry else None,
            )
        return said.strip("\0 ")

    return name_of


def _carried(
    items: Sequence[U7NPCInventoryItem], name_of: Callable[..., str]
) -> tuple[Thing, ...]:
    """*items* as a tree: each is in the last one before it that's less deep."""

    def level(depth: int, position: int) -> tuple[list[Thing], int]:
        found = []
        while position < len(items) and items[position].depth >= depth:
            item = items[position]
            inside, position = level(item.depth + 1, position + 1)
            slot = item.ireg_index_id.slot_name if item.ireg_index_id else ""
            found.append(
                Thing(
                    item.shape,
                    name_of(item.shape, item.frame, item.quality),
                    None,
                    item.frame,
                    role="container" if inside else "",
                    details=words(
                        readied=slot.replace("_", " "), quality=item.quality or None
                    ),
                    contents=tuple(inside),
                    picture=shown_frame(item.shape, item.frame),
                )
            )
        return found, position

    return tuple(level(min((i.depth for i in items), default=0), 0)[0])


def _why(what: str, warnings: Sequence[str]) -> str:
    """*what* is missing, with what was said while reading."""
    return ": ".join((what, *warnings[:1]))


def _portraits(flavor: Flavor, config: dict) -> set[int]:
    """The numbers of the portraits there are."""
    for info in list_pictures(flavor, config, subject="sprites"):
        if info.key == "portraits":
            return {picture.index for picture in info.open().pictures}
    return set()


class _People:
    def __init__(
        self, flavor: Flavor, config: dict, world: World, save: Optional[Path]
    ) -> None:
        self.flavor, self.config, self.world, self.save = flavor, config, world, save

    def session(self) -> Session:
        path = self.save or self.world.start
        assert path is not None
        return load_session(
            self.world.target,
            Source(path, "save" if self.save else "initial"),
            self.world.params.game,
            exult_flx=self.world.params.exult_flx_path,
        )

    def maps(self) -> dict[int, MapInfo]:
        return {
            int(info.args["map_num"]): info
            for info in list_maps(self.flavor, self.config)
        }

    def people(self) -> Iterator[tuple[int, Thing]]:
        session = self.session()
        if session.npcs is None:
            raise InvalidDataError(_why("no people here", session.warnings))
        name_of = name_finder(self.world)
        faces = _portraits(self.flavor, self.config)
        maps = self.maps()
        for npc in session.npcs.npcs:
            if not npc.unused:
                yield npc.npc_num, _person(npc, name_of, faces, maps)

    def schedules(self) -> Iterator[tuple[int, Thing]]:
        session = self.session()
        if session.npcs is None or session.schedules is None:
            return
        name_of = name_finder(self.world)
        faces = _portraits(self.flavor, self.config)
        maps = self.maps()
        name = session.schedules.name_for_type
        for npc in session.npcs.npcs:
            entries = session.schedules.entries.get(npc.npc_num)
            if not entries or npc.unused:
                continue
            # A day doesn't say which map it's on.
            there = maps.get(npc.map_num) or maps.get(_MAIN_MAP)
            days = [
                _step(entry, name(entry.type), there)
                for entry in sorted(entries, key=lambda entry: entry.time)
            ]
            person = _person(npc, name_of, faces, maps)
            yield (
                npc.npc_num,
                Thing(
                    person.kind,
                    person.name,
                    role="person",
                    note=steps_text(days),
                    details=words(map=person.details.get("map")),
                    contents=tuple(days),
                    picture=person.picture,
                    portrait=person.portrait,
                    map=person.map,
                ),
            )


def _step(entry: U7ScheduleEntry, name: str, info: Optional[MapInfo]) -> Thing:
    hour = entry.time * _HOURS
    days = entry.days & _ALL_DAYS
    said = [str(day + 1) for day in range(7) if days & (1 << day)]
    return step(
        entry.type,
        name.replace("_", " "),
        f"{hour:02}:00",
        (entry.tx, entry.ty, entry.tz),
        details=words(
            map=info.title if info else None, days=said if days != _ALL_DAYS else None
        ),
        map=info.key if info else "",
    )


def _person(
    npc: U7NPC,
    name_of: Callable[..., str],
    faces: Iterable[int],
    maps: dict[int, MapInfo],
) -> Thing:
    looks = name_of(npc.shape)
    place = (npc.tile_x, npc.tile_y, npc.lift)
    info = maps.get(npc.map_num)
    there = place != _NOWHERE and info is not None
    states = [looks] if npc.name and npc.name != looks else []
    if npc.is_dead:
        states.append("dead")
    return Thing(
        npc.shape,
        npc.name or looks,
        place if there else None,
        npc.frame,
        role="person",
        note=", ".join(filter(None, states)),
        details=words(
            map=info.title if there and info else None,
            in_party=npc.in_party,
            female=npc.is_female,
            alignment=npc.alignment_name,
            activity=npc.schedule_name.replace("_", " "),
            health=npc.health,
            strength=npc.strength,
            dexterity=npc.dexterity,
            intelligence=npc.intelligence,
            combat=npc.combat,
            magic=npc.magic or None,
            mana=npc.mana or None,
            experience=npc.experience or None,
            training=npc.training or None,
            food=npc.food or None,
        ),
        contents=_carried(npc.inventory, name_of),
        picture=shown_frame(npc.shape, npc.frame),
        portrait=(npc.face_num, 0) if npc.face_num in faces else None,
        map=info.key if there and info else "",
    )


def _monsters(world: World, path: Path) -> Iterator[tuple[int, Thing]]:
    session = monster_browser.load_session(
        world.target,
        Source(path, "definitions"),
        world.params.game,
        exult_flx=world.params.exult_flx_path,
    )
    if not session.definitions.records:
        raise InvalidDataError(_why(f"no monsters in {path.name}", session.warnings))
    name_of = name_finder(world)
    carried: dict[int, list[Thing]] = {}
    for row in session.equipment_rows:
        shape = int(str(row["item_shape"]))
        percent = min(int(str(row["probability"])), _EVERY_CASE)
        least, most = row["min_quantity_if_created"], row["max_quantity_if_created"]
        amount = f"{least}" if least == most else f"{least} to {most}"
        always = percent == _EVERY_CASE
        carried.setdefault(int(str(row["monster_shape"])), []).append(
            Thing(
                shape,
                name_of(shape),
                note=", ".join(
                    filter(
                        None,
                        [
                            amount if amount != "1" else "",
                            "always" if always else f"{percent}% of the time",
                        ],
                    )
                ),
                details=words(
                    chance_percent=percent,
                    amount=amount,
                    charges=row["charges_if_created"],
                    comes_with=name_of(int(str(row["generated_from_item_shape"])))
                    if row["generated"]
                    else None,
                ),
                picture=shown_frame(shape, 0),
            )
        )
    for definition in session.definitions.records:
        yield (
            definition.shape,
            _monster(definition, name_of, carried.get(definition.shape, ())),
        )


def _monster(
    monster: U7MonsterDefinition,
    name_of: Callable[..., str],
    carried: Iterable[Thing],
) -> Thing:
    def said(names: str) -> str:
        return names.replace("|", ", ").replace("_", " ")

    safe = ("sleep", "charm", "curse", "paralysis", "poison", "power", "death")
    return Thing(
        monster.shape,
        name_of(monster.shape),
        role="monster",
        note=f"{monster.alignment_name}, strength {monster.strength}, "
        f"armour {monster.armor}",
        details=words(
            alignment=monster.alignment_name,
            strength=monster.strength,
            dexterity=monster.dexterity,
            intelligence=monster.intelligence,
            combat=monster.combat,
            armour=monster.armor,
            weapon=monster.weapon,
            reach=monster.reach,
            fights_as=monster.behavior_category_name.replace("_", " "),
            moves=said(monster.move_flags),
            vulnerable_to=said(monster.vulnerable_names),
            immune_to=said(monster.immune_names),
            safe_from=[name for name in safe if getattr(monster, f"{name}_safe")],
            splits=monster.splits,
            cannot_die=monster.cant_die,
            cannot_bleed=monster.cant_bleed,
            teleports=monster.can_teleport,
            summons=monster.can_summon,
            turns_invisible=monster.can_be_invisible,
        ),
        contents=tuple(carried),
        picture=shown_frame(monster.shape, 0),
    )


def list_people(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    """The flavor's people, their schedules and its monsters."""
    world = flavor_world(flavor, config)
    if world is None:
        return []
    found = []
    path = save or world.start
    if path is not None:
        people = _People(flavor, config, world, save)
        for subject, load in (("npcs", people.people), ("schedules", people.schedules)):
            found.append(
                people_set(
                    subject,
                    path,
                    load,
                    pictures="objects",
                    portraits="portraits",
                    saves=True,
                )
            )
    tables = files(world.patch, "MONSTERS.DAT") or files(world.static, "MONSTERS.DAT")
    for table in tables[:1]:
        found.append(
            people_set(
                "monsters",
                table,
                lambda: _monsters(world, table),
                pictures="objects",
            )
        )
    return found
