"""The maps a Savage Empire flavor has (``titan._meta.list_maps`` provider).

``MAP`` holds the surface and five underground levels, of which the game uses the first three.
Nothing is on the other two: one is empty, the other has bits of ground side by side.
``map-render`` takes ``--full`` for the surface and ``--dungeon N`` for a level. Each map sets
``full`` either way, so a form hides the area options (its alternatives).
"""

from __future__ import annotations

__all__ = ["MAP_COMMAND", "MAP_OPTIONS", "UNDERGROUND_LEVELS", "list_maps"]

from titan._meta import Flavor, MapInfo, configured_install, flavor_config

MAP_COMMAND = ("se", "map-render")
MAP_OPTIONS = ("resolution", "objects", "actors", "tick")
UNDERGROUND_LEVELS = 3


def list_maps(flavor: Flavor, config: dict) -> list[MapInfo]:
    """The surface and each underground level, when the flavor's install has its map."""
    install = configured_install("se", flavor_config(flavor, config))
    resources = install.resources if install else {}
    if not any(resources.get(key) for key in ("map", "lzmap")):
        return []
    return [MapInfo("surface", "Surface", {"full": "true"})] + [
        MapInfo(
            f"underground:{level}",
            f"Underground level {level}",
            {"full": "false", "dungeon": str(level)},
        )
        for level in range(UNDERGROUND_LEVELS)
    ]
