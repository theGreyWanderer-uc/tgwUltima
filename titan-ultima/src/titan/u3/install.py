"""Finding Ultima III for DOS (install protocol of ``titan._meta``)."""

from __future__ import annotations

__all__ = [
    "U3_RESOURCE_NAMES",
    "discover_installs",
    "install_candidates",
    "install_config",
]

from titan._early_install import EarlyGame

U3_RESOURCE_NAMES = {
    "map": "SOSARIA.ULT",
    "program": "EXODUS.BIN",
    "tiles": "SHAPES.ULT",
    "font": "CHARSET.ULT",
    "party": "PARTY.ULT",
    "roster": "ROSTER.ULT",
}
"""Resource name -> file name. All are in the game's folder."""

_GAME = EarlyGame(
    "u3",
    number="3|iii",
    folders=("Ultima 3", "Ultima III", "Ultima3"),
    signature=("map", "program", "tiles"),
    files=U3_RESOURCE_NAMES,
)
install_candidates = _GAME.install_candidates
discover_installs = _GAME.discover_installs
install_config = _GAME.install_config
