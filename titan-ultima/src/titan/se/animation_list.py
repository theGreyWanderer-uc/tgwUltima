"""What moves in a Savage Empire install (``titan._meta.list_animations`` provider): it has
Ultima VI's engine (:mod:`titan.u6.animation_list`).

How each creature moves is from the public project ``u6se-decompiled``; no code or text is from
there.
"""

from __future__ import annotations

__all__ = ["CREATURES", "list_animations"]

from functools import partial

from titan._archive_list import install_of
from titan._meta import AnimationSetInfo, Flavor
from titan.se.game_profile import SE_PROFILE, resolve_savage_directory
from titan.se.palette import build_savage_palette
from titan.se.references import read_savage_names
from titan.u6.animation_list import PEOPLE, WALK, Gait, Part, engine_animations
from titan.u6.palette import U6Palette

_THREE = (0, 1, 2, 1)


def _long(other: int) -> tuple[Gait, ...]:
    """A creature of two objects, of which *other* is always the one to the south or east."""
    return (Gait("walk", (0, 1), 2, (Part(), Part(object=other, along=1))),)


CREATURES: dict[int, tuple[Gait, ...]] = {
    **dict.fromkeys((0x12D, *range(0x136, 0x147)), PEOPLE),
    **dict.fromkeys(
        (
            *(0x11B, 0x128, 0x12B, 0x12E, 0x134, 0x135, 0x147),
            *range(0x14A, 0x152),
        ),
        WALK,
    ),
    0x11C: _long(0x11D),
    0x129: _long(0x12A),
    0x12F: _long(0x130),
    0x131: _long(0x132),
    0x120: (Gait("fly", _THREE, 3),),
    **dict.fromkeys((0x12C, 0x133), (Gait("swim", (0, 1), 2),)),
    0x121: (Gait("walk", _THREE, 3, (Part(), Part(object=0x122, along=1))),),
    0x126: (
        Gait(
            "walk",
            _THREE,
            3,
            (Part(object=0x125, along=-1), Part(), Part(object=0x127, along=1)),
        ),
    ),
    # Its neck and, two squares off, its tail; they move by themselves.
    0x11F: (Gait("eat", (0, 1)), Gait("dive", (3, 4, 5, 6))),
    0x11E: (Gait("dive", (1, 3, 5, 7), 0, (Part(-1, right=-2), Part())),),
    0x123: (Gait("move", (0, 1, 2, 3)),),
    0x124: (Gait("move", (0, 1)),),
    0x148: (Gait("move", (1, 2, 3, 4), 0, (Part(still=True), Part())),),
    0x149: (Gait("dance", (0, 1, 2, 3)), Gait("dance another way", (4, 5, 6, 7))),
}
"""Object number -> how it moves."""


def list_animations(flavor: Flavor, config: dict) -> list[AnimationSetInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    try:
        root = resolve_savage_directory(install.root)
    except ValueError:
        return []  # without its palette there is nothing to draw with
    return engine_animations(
        root,
        lambda: read_savage_names(root),
        # Its first tick is the first with moved colours.
        lambda: partial(
            _colors, U6Palette.from_file(root / SE_PROFILE.palette_filename)
        ),
        CREATURES,
        SE_PROFILE,
    )


def _colors(palette: U6Palette, ticks: int) -> U6Palette:
    return build_savage_palette(palette, ticks + 1)
