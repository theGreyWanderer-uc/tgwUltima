"""Finding Akalabeth for DOS (install protocol of ``titan._meta``).

This is the version of 1997 that Origin put into the Ultima Collection and GOG sells. The
original, for the Apple II, isn't read.
"""

from __future__ import annotations

__all__ = [
    "AKALABETH_RESOURCE_NAMES",
    "discover_installs",
    "install_candidates",
    "install_config",
]

from titan._early_install import EarlyGame

AKALABETH_RESOURCE_NAMES = {
    "program": "AK.EXE",
    "texts": "AK.DAT",
    "music_menu": "INTRO.MID",
    "music_world": "OVER.MID",
    "music_shop": "SHOP.MID",
    "music_castle": "LORDBRIT.MID",
    "music_dungeon": "DUNGEON.MID",
}
"""Resource name -> file name. All are in the game's folder."""

_GAME = EarlyGame(
    "akalabeth",
    number="0",
    folders=("Akalabeth - World of Doom", "Akalabeth"),
    signature=("program", "texts"),
    files=AKALABETH_RESOURCE_NAMES,
    called=r"akalabeth",
)
install_candidates = _GAME.install_candidates
discover_installs = _GAME.discover_installs
install_config = _GAME.install_config
