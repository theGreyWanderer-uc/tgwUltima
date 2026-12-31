"""A copy of a save of a game with Ultima VI's engine in which some story flags are set or cleared.

Each game has one save, the folder ``SAVEGAME``, and its flags are in that folder's ``OBJLIST``.
A copy is a whole folder of its own beside it (``SAVEGAME.001``) with nothing else changed: the
game loads it once it has the name ``SAVEGAME``.
"""

from __future__ import annotations

__all__ = [
    "KNOWS_GARGISH",
    "ON_QUEST",
    "flag_writer",
    "switch_game_flag",
    "switch_talk_flag",
]

from pathlib import Path
from typing import Callable, Mapping, Sequence

from titan._dos_saves import copy_save, next_folder
from titan._files import game_file
from titan.placed import FlagWriter
from titan.u6.actor import OFFSET_TALK_FLAGS
from titan.u6.flags import set_gargish_flag, set_quest_flag, set_talk_flag
from titan.u6.object import SAVE_FILES

_BITS = 8
ON_QUEST, KNOWS_GARGISH = 0x1A, 0x15
"""The numbers conversations have for the game's own two flags."""


def switch_talk_flag(
    objlist: bytearray,
    number: int,
    on: bool,
    *,
    tables: Sequence[int] = (OFFSET_TALK_FLAGS,),
) -> None:
    """Set or clear a person's flag: *number* is their own, times how many flags each has, and
    the flag's. *tables* are where people's flags are in the game's ``OBJLIST``: each table has
    eight for everyone."""
    person, flag = divmod(number, _BITS * len(tables))
    table, bit = divmod(flag, _BITS)
    set_talk_flag(objlist, person, bit, on, table=tables[table])


def switch_game_flag(objlist: bytearray, number: int, on: bool) -> None:
    """The same for one of Ultima VI's own flags, by the number conversations have for it."""
    if number == ON_QUEST:
        set_quest_flag(objlist, int(on))
    elif number == KNOWS_GARGISH:
        set_gargish_flag(objlist, on)
    else:
        raise ValueError(f"the game has no flag {number}")


def flag_writer(
    save: Path, switch: Callable[[bytearray, int, bool], None]
) -> FlagWriter:
    """What writes copies of *save* for a front end. *switch* sets or clears one flag in an
    ``OBJLIST``."""

    def write(values: Mapping[int, bool], title: str) -> Path:
        if title:
            raise ValueError("saves of this game have no titles")
        files = {name: game_file(save, name).read_bytes() for name in SAVE_FILES}
        objlist = bytearray(files["OBJLIST"])
        for number, on in values.items():
            switch(objlist, number, on)
        target = next_folder(save)
        copy_save({**files, "OBJLIST": bytes(objlist)}, target)
        return target

    return FlagWriter(
        save,
        lambda: "",
        lambda: next_folder(save),
        write,
        0,
        "The game only loads the folder SAVEGAME. To play this save, give that folder another "
        "name, then call this one SAVEGAME.",
        "Changed saves haven't been tried in the game yet. "
        "The old save stays as it is, so nothing is lost.",
    )
