"""What moves in a Martian Dreams install (``titan._meta.list_animations`` provider): it has
Ultima VI's engine (:mod:`titan.u6.animation_list`)."""

from __future__ import annotations

__all__ = ["CREATURES", "list_animations"]

from functools import partial

from titan._archive_list import install_of
from titan._meta import AnimationSetInfo, Flavor
from titan.md.game_profile import MD_PROFILE, resolve_martian_directory
from titan.md.palette import build_martian_palette
from titan.md.power_state import is_martian_power_tile
from titan.md.references import read_martian_names
from titan.u6.animation_list import PEOPLE, WALK, Gait, engine_animations
from titan.u6.palette import U6Palette

_TWO = (Gait("move", (0, 1)),)
CREATURES: dict[int, tuple[Gait, ...]] = {
    **dict.fromkeys(range(342, 359), PEOPLE),
    **dict.fromkeys(
        (
            *(359, 360, 361, 363, 364, 365, 366, 367, 368, 369, 372, 374, 375, 376),
            *(379, 380, 384, 385, 387, 398),
        ),
        WALK,
    ),
    **dict.fromkeys((362, 373, 378, 386, 388, 391), _TWO),
    377: (Gait("move", (0, 1, 2, 3)),),
}
"""Object number -> how it moves."""
_STILL = frozenset(
    tile
    for tile in MD_PROFILE.inactive_animation_tiles
    if not is_martian_power_tile(tile)  # these move when the power is on
)
"""Water that is or isn't there, and a watch that shows the hour."""


def list_animations(flavor: Flavor, config: dict) -> list[AnimationSetInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    try:
        root = resolve_martian_directory(install.root)
    except ValueError:
        return []  # without its palette there is nothing to draw with
    return engine_animations(
        root,
        lambda: read_martian_names(root),
        # Its first tick is the first with moved colours.
        lambda: partial(_colors, U6Palette.from_file(root / "MDPAL")),
        CREATURES,
        MD_PROFILE,
        _STILL,
    )


def _colors(palette: U6Palette, ticks: int) -> U6Palette:
    return build_martian_palette(palette, ticks + 1)
