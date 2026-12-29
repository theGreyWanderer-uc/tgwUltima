"""Finding Ultima IV for DOS (install protocol of ``titan._meta``)."""

from __future__ import annotations

__all__ = [
    "U4_RESOURCE_NAMES",
    "discover_installs",
    "install_candidates",
    "install_config",
]

from titan._early_install import EarlyGame

U4_RESOURCE_NAMES = {
    "map": "WORLD.MAP",
    "program": "AVATAR.EXE",
    "tiles": "SHAPES.EGA",
    "tiles_cga": "SHAPES.CGA",
    "font": "CHARSET.EGA",
}
"""Resource name -> file name. All are in the game's folder."""

_GAME = EarlyGame(
    "u4",
    number="4|iv",
    folders=(
        "Ultima 4 - Quest of the Avatar",
        "Ultima 4",
        "Ultima IV",
        "Ultima4",
    ),
    signature=("map", "program", "tiles"),
    files=U4_RESOURCE_NAMES,
)
install_candidates = _GAME.install_candidates
discover_installs = _GAME.discover_installs
install_config = _GAME.install_config
