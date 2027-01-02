"""What is in a Martian Dreams save, and the game's story flags (``titan._meta.list_placed``
provider).

The game has Ultima VI's engine (:func:`titan.u6.story_list.engine_story`): eight flags for
each of its people and things that talk. The state of the machines at Olympus and of the canals
is in some of them too. What the program itself does with a flag is in
:mod:`titan.md.flag_notes`.
"""

from __future__ import annotations

__all__ = ["list_story", "read_scripts"]

from pathlib import Path
from typing import Mapping, Optional

from titan._archive_list import install_of
from titan._meta import Flavor, PlacedSetInfo
from titan._placed_list import SaveState, words
from titan.md.actor import MD_ACTOR_LAYOUT, martian_faces
from titan.md.flag_notes import ABOUT_FLAGS, KNOWN_FLAGS
from titan.md.game_profile import MD_PROFILE, resolve_martian_directory
from titan.md.gamestate import MartianGameState
from titan.md.references import read_martian_dialogue
from titan.u6.story_list import EngineStory, Script, engine_story


def read_scripts(root: Path) -> tuple[Mapping[int, str], Mapping[int, Script]]:
    """What people are called, and the conversations, by who they are with."""
    talk = read_martian_dialogue(root)
    return (
        {one.item: one.display_name for one in talk},
        {one.item: one.instructions for one in talk},
    )


def _state(objlist: bytes) -> SaveState:
    game = MartianGameState.parse(objlist)
    clock = game.clock
    day = f"{clock.year}-{clock.month:02}-{clock.day:02}, {clock.hour:02}:{clock.minute:02}"
    return SaveState(
        words(
            game_time=day,
            avatar="female" if game.gender == 1 else "male",
            dreaming=game.in_dream_mode,
            power_on=game.power_active,
            street_lights_on=game.street_lights_active,
            cistern_full=game.cistern_filled,
            canal_valves_open=game.canal_valves_open,
            canals_full=game.canals_filled,
        ),
        day,
    )


def list_story(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    """The game's saves, and its flags."""
    install = install_of(flavor, config)
    if install is None:
        return []
    try:
        root = resolve_martian_directory(install.root)
    except ValueError:
        return []
    return engine_story(
        EngineStory(
            root,
            ("TALK.LZC",),
            lambda: read_scripts(root),
            _state,
            (MD_ACTOR_LAYOUT.talk_flags,),
            KNOWN_FLAGS,
            ABOUT_FLAGS,
            faces=("MDFACES.LZC",),
            shared_faces=martian_faces,
            profile=MD_PROFILE,
        ),
        flavor,
        config,
        save,
    )
