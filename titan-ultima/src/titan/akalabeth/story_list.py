"""What is in the saved game of Akalabeth (``titan._meta.list_placed`` provider). It keeps no
flags: the quest is a number of its own."""

from __future__ import annotations

__all__ = ["list_story"]

from pathlib import Path
from typing import Optional

from titan._archive_list import install_of
from titan._meta import Flavor, PlacedSetInfo
from titan._placed_list import SaveState, save_sets, words
from titan.akalabeth.land import MONSTERS
from titan.akalabeth.maps import WORLD
from titan.akalabeth.saves import OWNED, Player, read_player
from titan.akalabeth.type_list import GOODS
from titan.placed import Thing


def _quest(player: Player) -> str:
    if not player.quest:
        return "none yet"
    wanted = dict(enumerate(MONSTERS, 1)).get(player.quest, f"monster {player.quest}")
    done = ", done" if player.quest_done else ""
    return f"kill the {wanted}{done}"


def _state(path: Path) -> SaveState:
    player = read_player(path)
    quest = _quest(player)
    someone = Thing(
        1,
        player.name or "The player",
        (*player.place, 0),
        role="person",
        note="mage" if player.mage else "fighter",
        details=words(
            map="The world",
            **{name.replace(" ", "_"): n for name, n in player.character.items()},
        ),
        contents=tuple(
            Thing(number, GOODS[number], note=f"{player.owned[name]}")
            for number, name in enumerate(OWNED)
            if player.owned[name]
        ),
        map=WORLD,
    )
    return SaveState(
        words(
            lucky_number=player.lucky,
            level_of_play=player.level_of_play,
            quest=quest,
        ),
        f"lucky number {player.lucky}, quest: {quest}",
        (someone,),
    )


def list_story(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    """The game's saves."""
    if install_of(flavor, config) is None:
        return []
    return save_sets(flavor, config, save, _state, avatar=1, units="squares")
