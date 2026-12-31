"""Who is in a Martian Dreams install, and what they do all day (``titan._meta.list_placed``
provider).

The game has Ultima VI's engine (:func:`titan.u6.people_list.engine_people`), with one file of
conversations and one of portraits, and actors laid out a little differently.
"""

from __future__ import annotations

__all__ = ["list_people"]

from pathlib import Path
from typing import Optional

from titan._archive_list import files, install_of
from titan._meta import Flavor, PlacedSetInfo
from titan.md.actor import martian_faces, parse_martian_actors
from titan.md.game_profile import MD_PROFILE, resolve_martian_directory
from titan.md.gamestate import MartianGameState
from titan.md.map_list import list_maps
from titan.md.monster_list import MD_MONSTERS
from titan.md.references import MARTIAN_ACTIVITIES, read_martian_names
from titan.u6.people_list import EnginePeople, engine_people
from titan.u6.picture_list import speaker_names


def _party(objlist: bytes) -> dict[int, str]:
    members = MartianGameState.parse(objlist).party
    return {member.actor_id: member.name.strip() for member in members}


def list_people(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    """The game's people, their schedules, and its monsters."""
    install = install_of(flavor, config)
    if install is None:
        return []
    try:
        root = resolve_martian_directory(install.root)
    except ValueError:
        return []
    return engine_people(
        EnginePeople(
            root,
            list_maps(flavor, config),
            lambda: read_martian_names(root),
            parse_martian_actors,
            _party,
            lambda: speaker_names(files(root, "TALK.LZC")),
            ("MDFACES.LZC",),
            0,
            MARTIAN_ACTIVITIES,
            MD_MONSTERS,
            ("dead", "asleep", "poisoned", "paralyzed", "cold", "hypoxic", "frenzied"),
            MD_PROFILE,
            martian_faces,
            magic=False,
        ),
        save,
    )
