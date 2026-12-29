"""Finding Ultima II for DOS (install protocol of ``titan._meta``)."""

from __future__ import annotations

__all__ = [
    "U2_RESOURCE_NAMES",
    "discover_installs",
    "install_candidates",
    "install_config",
]

from titan._early_install import EarlyGame

U2_RESOURCE_NAMES = {
    "program": "ULTIMAII.EXE",
    "map": "MAPX20",
    "monsters": "MONSTERS",
    "player": "PLAYER",
}
"""Resource name -> file name. All are in the game's folder."""

_GAME = EarlyGame(
    "u2",
    number="2|ii",
    folders=("Ultima 2", "Ultima II", "Ultima2"),
    signature=("program", "map", "monsters"),
    files=U2_RESOURCE_NAMES,
)
install_candidates = _GAME.install_candidates
discover_installs = _GAME.discover_installs
install_config = _GAME.install_config
