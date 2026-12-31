"""Who is in a Savage Empire install, and what they do all day (``titan._meta.list_placed``
provider).

The game has Ultima VI's engine (:func:`titan.u6.people_list.engine_people`). Those without a
name of their own on the map have one in their tribe's conversation, or are called after it.
"""

from __future__ import annotations

__all__ = ["list_people"]

from pathlib import Path
from typing import Optional

from titan._archive_list import files, install_of
from titan._meta import Flavor, PlacedSetInfo
from titan.se.actor import parse_savage_actors, savage_faces
from titan.se.game_profile import SE_PROFILE, resolve_savage_directory
from titan.se.gamestate import SavageGameState
from titan.se.map_list import list_maps
from titan.se.monster_list import SE_MONSTERS
from titan.se.references import (
    SAVAGE_ACTIVITIES,
    read_savage_dialogue,
    read_savage_names,
    savage_people,
)
from titan.u6.people_list import EnginePeople, engine_people


def _party(objlist: bytes) -> dict[int, str]:
    members = SavageGameState.parse(objlist).party
    return {member.actor_id: member.name.strip() for member in members}


def list_people(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    """The game's people, their schedules, and its monsters."""
    install = install_of(flavor, config)
    if install is None:
        return []
    try:
        root = resolve_savage_directory(install.root)
    except ValueError:
        return []

    def names() -> dict[int, str]:
        talk = files(root, "TALK.LZC")
        return savage_people(read_savage_dialogue(root)) if talk else {}

    return engine_people(
        EnginePeople(
            root,
            list_maps(flavor, config),
            lambda: read_savage_names(root),
            parse_savage_actors,
            _party,
            names,
            ("FACES.LZC",),
            1,
            SAVAGE_ACTIVITIES,
            SE_MONSTERS,
            ("dead", "asleep", "poisoned", "paralyzed", "protected", "away"),
            SE_PROFILE,
            savage_faces,
            magic=False,
        ),
        save,
    )
