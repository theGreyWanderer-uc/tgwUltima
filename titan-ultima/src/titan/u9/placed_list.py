"""What is on an Ultima IX install's maps (``titan._meta.list_placed`` provider).

A region's trees, buildings and clutter are in ``static/fixed.N``; what can change, people
included, is in ``runtime/nonfixed.N``. A save has the ``nonfixed`` of each region the Avatar
has been to; the others are still as in a new game.

Nothing is an egg here: any object can have triggers, and the ones only there to run them are
models the game doesn't draw and has no name for.
"""

from __future__ import annotations

__all__ = ["MARKER", "KnownTypes", "by_region", "list_placed"]

import re
from pathlib import Path
from typing import Iterator, Optional

from titan._archive_list import child, files, install_of
from titan._meta import Flavor, PlacedSetInfo
from titan._placed_list import map_sets, words
from titan.placed import Thing
from titan.u9.fixed import U9Fixed
from titan.u9.map_list import list_maps
from titan.u9.nonfixed import U9Entity, U9Nonfixed
from titan.u9.picture_list import FIRST_ICON
from titan.u9.savegame import U9SaveArchive
from titan.u9.trigger_listing import what_it_does
from titan.u9.triggers import TRIGGER_PHASE_MEANINGS, U9Triggers, U9TriggersError
from titan.u9.typename import DEFAULT_OBJECT_ICON_ID, U9TypeNames
from titan.u9.types_dat import U9TypesDat

_CONTENTS = 5
"""The property with the first of the things inside; each names the next."""
MARKER = 1134
"""The type of the unseen places triggers send things to. It has no name of its own."""


class KnownTypes:
    """What the game's files say of each type of thing."""

    def __init__(self, static: Path) -> None:
        names, types = files(static, "TYPENAME.FLX"), files(static, "TYPES.DAT")
        self.names = U9TypeNames.from_file(names[0]) if names else None
        self.types = U9TypesDat.from_file(types[0]) if types else None
        self._known: dict[int, tuple[str, str, Optional[tuple[int, int]]]] = {}

    def known(self, number: int) -> tuple[str, str, Optional[tuple[int, int]]]:
        """The name, role and picture of type *number*."""
        if number not in self._known:
            name = (self.names and self.names.name_for(number)) or ""
            icon = (self.names and self.names.object_icon_id_for(number)) or 0
            record = self.types.record_for(number) if self.types else None
            holds = record is not None and "container" in record.object_flag_names
            self._known[number] = (
                name.strip() or ("marker" if number == MARKER else ""),
                "container" if holds else "",
                (icon, 0)
                if icon >= FIRST_ICON and icon != DEFAULT_OBJECT_ICON_ID
                else None,
            )
        return self._known[number]


class _Region(KnownTypes):
    """Makes things of a region's objects."""

    def __init__(self, static: Path) -> None:
        super().__init__(static)
        triggers = files(static, "TRIGGERS.FLX")
        self.triggers = U9Triggers.from_file(triggers[0]) if triggers else None

    def commands(self, trigger: int) -> str:
        """``"play speech, show object, and 2 more"``: what a trigger does."""
        try:
            found = self.triggers.trigger(trigger) if self.triggers else None
        except (U9TriggersError, IndexError):
            found = None
        return what_it_does(found) or f"trigger {trigger}"

    def fixed(self, path: Path) -> Iterator[Thing]:
        for thing in U9Fixed.from_file(path).objects():
            name, role, picture = self.known(thing.type_index)
            yield Thing(
                thing.type_index,
                name,
                (thing.world_x, thing.world_y, thing.z),
                role=role,  # type: ignore[arg-type]
                details={"fixed": True},
                picture=picture,
            )

    def movable(self, region: U9Nonfixed) -> Iterator[Thing]:
        there = {thing.offset: thing for thing in region.allocated_entities()}

        def contents(thing: U9Entity, holders: frozenset[int]) -> Iterator[Thing]:
            extra = region.extra_data(thing)
            following = next(
                (
                    value
                    for tag, value in (extra.args if extra else ())
                    if tag == _CONTENTS
                ),
                0,
            )
            seen = set(holders)
            while following in there and following not in seen:
                seen.add(following)
                yield convert(there[following], frozenset(seen))
                following = there[following].next_entity

        def convert(thing: U9Entity, holders: frozenset[int] = frozenset()) -> Thing:
            name, role, picture = self.known(thing.type_index)
            triggers = region.entity_triggers(thing)
            phases = {
                phase: trigger
                for phase, trigger in zip(TRIGGER_PHASE_MEANINGS, triggers.by_phase)
                if trigger
            }
            does = "; ".join(
                f"on {phase}: {self.commands(trigger)}"
                for phase, trigger in phases.items()
            )
            return Thing(
                thing.type_index,
                name or ("trigger" if phases else ""),
                None if holders else (thing.world_x, thing.world_y, thing.z),
                role=role,  # type: ignore[arg-type]
                does=does,
                details=words(
                    link=thing.link or None,
                    **{f"{phase}_trigger": number for phase, number in phases.items()},
                ),
                contents=tuple(contents(thing, holders | {thing.offset})),
                picture=picture,
            )

        yield from map(convert, region.entities())


def _things(
    static: Path,
    fixed: Optional[Path],
    movable: Optional[Path],
    save: Optional[Path],
    number: int,
) -> list[Thing]:
    region = _Region(static)
    found = list(region.fixed(fixed)) if fixed else []
    changed = None
    if save is not None:
        archive = U9SaveArchive.from_file(save)
        changed = archive.member(f"nonfixed.{number}")
    if changed is not None:
        found += region.movable(U9Nonfixed(changed.data))
    elif movable is not None:
        found += region.movable(U9Nonfixed.from_file(movable))
    return found


def by_region(folder: Optional[Path], kind: str) -> dict[int, Path]:
    return {
        int(path.suffix[1:]): path
        for path in files(folder, f"{kind}.*")
        if re.fullmatch(r"\.\d+", path.suffix)
    }


def list_placed(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    """Every region."""
    install = install_of(flavor, config)
    static = child(install.root, "static") if install else None
    if install is None or static is None:
        return []
    fixed = by_region(static, "fixed")
    movable = by_region(child(install.root, "runtime"), "nonfixed")
    found: list[PlacedSetInfo] = []
    for info in list_maps(flavor, config):
        number = int(info.key.partition(":")[2])
        paths = [paths[number] for paths in (movable, fixed) if number in paths]
        if not paths:
            continue
        found += map_sets(
            info.key,
            info.title,
            paths[0],
            lambda number=number: _things(
                static, fixed.get(number), movable.get(number), save, number
            ),
            *(path.name for path in paths[1:]),
            f"Save {save.name}" if save else "",
            *info.notes,
            units="world units",
            pictures="items",
            saves=True,
            nouns={"eggs": "trigger"},
        )
    return found
