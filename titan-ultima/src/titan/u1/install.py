"""Finding Ultima I for DOS (install protocol of ``titan._meta``)."""

from __future__ import annotations

__all__ = [
    "U1_RESOURCE_NAMES",
    "discover_installs",
    "install_candidates",
    "install_config",
]

from titan._early_install import EarlyGame

U1_RESOURCE_NAMES = {
    "map": "MAP.BIN",
    "towns": "TCD.BIN",
    "program": "OUT.EXE",
    "tiles": "EGATILES.BIN",
    "tiles_cga": "CGATILES.BIN",
    "town_tiles": "EGATOWN.BIN",
    "town_tiles_cga": "CGATOWN.BIN",
}
"""Resource name -> file name. All are in the game's folder."""

_GAME = EarlyGame(
    "u1",
    number="1|i",
    folders=("Ultima 1", "Ultima I", "Ultima1"),
    signature=("map", "towns", "program"),
    files=U1_RESOURCE_NAMES,
)
install_candidates = _GAME.install_candidates
discover_installs = _GAME.discover_installs
install_config = _GAME.install_config
