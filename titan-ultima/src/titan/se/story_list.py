"""What is in a Savage Empire save, and the game's story flags (``titan._meta.list_placed``
provider).

The game has Ultima VI's engine (:func:`titan.u6.story_list.engine_story`), with sixteen flags
for each of its people. The story's own are the Avatar's. What the program itself does with a
flag is in :mod:`titan.se.flag_notes`.
"""

from __future__ import annotations

__all__ = ["list_story", "read_scripts"]

from pathlib import Path
from typing import Mapping, Optional

from titan._archive_list import install_of
from titan._meta import Flavor, PlacedSetInfo
from titan._placed_list import SaveState, words
from titan.se.actor import TALK_FLAGS, savage_faces
from titan.se.flag_notes import ABOUT_FLAGS, KNOWN_FLAGS
from titan.se.game_profile import SE_PROFILE, resolve_savage_directory
from titan.se.gamestate import SavageGameState
from titan.se.references import read_savage_dialogue, savage_people
from titan.u6.story_list import EngineStory, Script, engine_story


def read_scripts(root: Path) -> tuple[Mapping[int, str], Mapping[int, Script]]:
    """What people are called, and the conversations, by who they are with. Those of a tribe
    have the same one."""
    talks = read_savage_dialogue(root)
    return (
        savage_people(talks),
        {person: talk.instructions for talk in talks for person in talk.people},
    )


def _state(objlist: bytes) -> SaveState:
    game = SavageGameState.parse(objlist)
    day = game.clock.text()
    return SaveState(words(game_time=day, alcohol=game.drinks or None), day)


def list_story(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    """The game's saves, and its flags."""
    install = install_of(flavor, config)
    if install is None:
        return []
    try:
        root = resolve_savage_directory(install.root)
    except ValueError:
        return []
    return engine_story(
        EngineStory(
            root,
            ("TALK.LZC",),
            lambda: read_scripts(root),
            _state,
            TALK_FLAGS,
            KNOWN_FLAGS,
            ABOUT_FLAGS,
            faces=("FACES.LZC",),
            first_face=1,
            shared_faces=savage_faces,
            profile=SE_PROFILE,
        ),
        flavor,
        config,
        save,
    )
