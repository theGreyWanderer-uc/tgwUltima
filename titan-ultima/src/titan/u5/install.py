"""Finding Ultima V for DOS (install protocol of ``titan._meta``)."""

from __future__ import annotations

__all__ = [
    "U5_RESOURCE_NAMES",
    "discover_installs",
    "install_candidates",
    "install_config",
]

from titan._early_install import EarlyGame

U5_RESOURCE_NAMES = {
    "map": "BRIT.DAT",
    "underworld": "UNDER.DAT",
    "tables": "DATA.OVL",
    "tiles": "TILES.16",
    "tiles_cga": "TILES.4",
    "font": "IBM.CH",
    "new_game": "INIT.GAM",
}
"""Resource name -> file name. All are in the game's folder."""

_GAME = EarlyGame(
    "u5",
    number="5|v",
    folders=("Ultima 5", "Ultima V", "Ultima5"),
    signature=("map", "tables", "tiles"),
    files=U5_RESOURCE_NAMES,
)
install_candidates = _GAME.install_candidates
discover_installs = _GAME.discover_installs
install_config = _GAME.install_config
