"""What is on a Martian Dreams install's maps (``titan._meta.list_placed`` provider).

The game has Ultima VI's engine (:func:`titan.u6.placed_list.engine_maps`), its eggs another
object number.
"""

from __future__ import annotations

__all__ = ["EGG_OBJ_N", "hatches", "list_placed"]

from pathlib import Path
from typing import Optional

from titan._archive_list import install_of
from titan._meta import Flavor, PlacedSetInfo
from titan.md.game_profile import MD_PROFILE, resolve_martian_directory
from titan.md.references import read_martian_names
from titan.u6.placed_list import engine_maps

EGG_OBJ_N = 466
"""The game names it "something you shouldn't", as in "you see ...". Its records are those of
Ultima VI's eggs: a chance in percent (up to 101), and what it brings inside."""


def hatches(quality: int) -> bool:
    """Whether an egg of this *quality* ever brings anything. Those of 100 and more seem meant
    to wait for something in the story, but the program finds no time of day for them."""
    return quality < 30


def list_placed(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    """The surface and each underground level."""
    install = install_of(flavor, config)
    if install is None:
        return []
    try:
        root = resolve_martian_directory(install.root)
    except ValueError:
        return []
    return engine_maps(
        root,
        save,
        lambda: read_martian_names(root),
        ("underground", "Underground level"),
        MD_PROFILE,
        EGG_OBJ_N,
        hatches=hatches,
    )
