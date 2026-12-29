"""What is in an Ultima IX save, and the game's story flags (``titan._meta.list_placed``
provider).

A save's header has the day, and it holds a picture of the game and the Avatar's diary. The
flags are the 1,024 bytes at 8 in its ``processes.dat``. The triggers in
``static/triggers.flx`` set and check them, and the objects that run those are in the regions.
A new game has no file with them.
"""

from __future__ import annotations

__all__ = ["TriggerOwner", "list_story", "trigger_owners"]

import re
from pathlib import Path
from typing import Iterable, Iterator, Mapping, Optional

from titan._archive_list import child, files, install_of
from titan._meta import Flavor, MapInfo, PlacedSetInfo
from titan._picture_list import Part, joined
from titan._placed_list import SaveState, Uses, flag, flag_set, save_sets, words
from titan.pictures import ColorTable, Frame, PictureSet
from titan.placed import Thing
from titan.u9.map_list import list_maps
from titan.u9.nonfixed import U9Nonfixed
from titan.u9.palette import U9Palette
from titan.u9.picture_list import texture_frames
from titan.u9.placed_list import MARKER, by_region
from titan.u9.savegame import U9SaveArchive
from titan.u9.triggers import U9Triggers
from titan.u9.typename import U9TypeNames

_AVATAR = 0
_FLAGS = slice(8, 0x408)
_TICKS_PER_MINUTE = 150 * 60
_SET, _CHECK, _CHECK_HIGH = 0x0D, 0x0E, 0x5B
_HIGH = 8
"""What the second kind of check adds to the value it has."""
_SHRINES = {
    0x02: "Britain",
    0x31: "Moonglow",
    0x75: "Trinsic",
    0x7B: "Valoria",
    0xA4: "New Magincia",
    0xDE: "Skara Brae",
    0xEC: "Minoc",
    0xF9: "Yew",
}
"""The flags the game counts to know how many shrines are cleansed, by their towns."""

TriggerOwner = tuple[int, str, Optional[tuple[int, int, int]], Optional[MapInfo]]


def trigger_owners(
    static: Path, runtime: Optional[Path], maps: Mapping[int, MapInfo]
) -> dict[int, list[TriggerOwner]]:
    """Trigger -> the objects that run it: type, name, place and map."""
    names = next(map(U9TypeNames.from_file, files(static, "TYPENAME.FLX")), None)
    found: dict[int, list[TriggerOwner]] = {}
    for number, path in sorted(by_region(runtime, "nonfixed").items()):
        region = U9Nonfixed.from_file(path)
        for thing in region.allocated_entities():
            for trigger in filter(None, region.entity_triggers(thing).by_phase):
                name = (names and names.name_for(thing.type_index)) or ""
                if thing.type_index == MARKER:
                    name = "marker"
                found.setdefault(trigger, []).append(
                    (
                        thing.type_index,
                        name.strip(),
                        (thing.world_x, thing.world_y, thing.z),
                        maps.get(number),
                    )
                )
    return found


def _uses(triggers: Path, owners: Mapping[int, list[TriggerOwner]]) -> Uses:
    uses = Uses()
    for trigger in U9Triggers.from_file(triggers).triggers():
        for record in trigger.records:
            if record.opcode not in (_SET, _CHECK, _CHECK_HIGH):
                continue
            stored = record.parameters
            assert stored is not None
            number, value = stored.get("datum_index"), stored.get("datum_value")
            assert number is not None and value is not None
            sets = checks = ""
            if record.opcode == _SET:
                does = {0: "turns it off", 1: "turns it on"}
                sets = does.get(value, f"sets it to {value}")
            else:
                if record.opcode == _CHECK_HIGH:
                    value += _HIGH
                below = stored.get("below")
                checks = "checks it"
                if value != below:
                    checks = f"checks if it's {'below' if below else 'above'} {value}"
            by = owners.get(trigger.trigger_id, [])
            kind, name, place, info = by[0] if by else (0, "", None, None)
            # The game comes with its makers' copies of some maps.
            others = sum(1 for owner in by[1:] if info and owner[3] is info)
            uses.add(
                number,
                kind,
                name or f"Trigger {trigger.trigger_id}",
                sets,
                checks,
                place if info else None,
                info.key if info else "",
                trigger=trigger.trigger_id if name else None,
                map=info.title if info else None,
                others_that_run_it=others or None,
            )
    return uses


def _flags(
    static: Path,
    runtime: Optional[Path],
    maps: Mapping[int, MapInfo],
    save: Optional[Path],
) -> Iterator[tuple[int, Thing]]:
    """Each flag a trigger uses or that is set."""
    now = U9SaveArchive.from_file(save).processes.data[_FLAGS] if save else None
    uses = _uses(
        files(static, "triggers.flx")[0], trigger_owners(static, runtime, maps)
    )
    numbers = {*uses, *(n for n, value in enumerate(now or b"") if value)}
    for number in sorted(numbers):
        town = _SHRINES.get(number)
        value = now[number] if now is not None and number < len(now) else None
        yield (
            number,
            flag(
                number,
                value,
                uses.of(number),
                f"{town}'s shrine cleansed" if town else "",
            ),
        )


def _diary(text: str) -> Iterable[Thing]:
    pages = [
        Thing(number, " ".join(said.split()), role="text", when=day)
        for number, (day, said) in enumerate(
            re.findall(r"^(Day \d+): (.*?)(?=^Day \d+: |\Z)", text, re.S | re.M)
        )
    ]
    if pages:
        yield Thing(0, "Diary", role="text", contents=tuple(pages))


def _screen(data: bytes, static: Path) -> Optional[PictureSet]:
    if not data:
        return None
    # A texture, but the game leaves whatever was in memory in the bytes that would say how
    # often it's stored smaller, and whether it's compressed. It's neither.
    data = data[:2] + bytes(2) + data[4:6] + bytes(2) + data[8:]

    def drawn(_given: Optional[ColorTable]) -> list[Frame]:
        palette = next(map(U9Palette.from_file, files(static, "ankh.pal")), None)
        return texture_frames(data, palette)

    return joined([Part("", drawn)])


def _state(path: Path, static: Path) -> SaveState:
    save = U9SaveArchive.from_file(path)
    minutes = save.header.time // _TICKS_PER_MINUTE
    # The diary calls the first day, 0 here, day 1.
    day = f"day {save.header.day + 1}, {minutes // 60:02}:{minutes % 60:02}"
    diary = save.diary.data.decode("cp1252", "replace")
    return SaveState(
        words(game_time=day), day, _diary(diary), _screen(save.screenshot.data, static)
    )


def list_story(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    """The game's saves, and its global flags."""
    install = install_of(flavor, config)
    static = child(install.root, "static") if install else None
    if install is None or static is None:
        return []
    found = save_sets(
        flavor,
        config,
        save,
        lambda path: _state(path, static),
        avatar=_AVATAR,
        units="world units",
    )
    triggers = files(static, "triggers.flx")
    if triggers:

        def load() -> Iterator[tuple[int, Thing]]:
            maps = {
                int(info.key.partition(":")[2]): info
                for info in list_maps(flavor, config)
            }
            return _flags(static, child(install.root, "runtime"), maps, save)

        path = save or triggers[0]
        note = f"Save {save.name}" if save else ""
        found.append(flag_set(path, load, note, units="world units"))
    return found
