"""What the games' lists of animations share.

Each game's ``animation_list`` module (a ``titan._meta.list_animations`` provider) says which
animation sets an install has and how to open them; :func:`animation_set` describes one.
"""

from __future__ import annotations

__all__ = ["FACING_VIEWER", "animation_set", "said"]

from pathlib import Path
from typing import Callable

from titan._meta import AnimationSetInfo
from titan.animations import COMPASS, AnimationSet

FACING_VIEWER = (*COMPASS[-1:], *COMPASS[:-1])
"""The sides of a figure on a map that is seen from its south-east corner."""


def animation_set(
    key: str,
    title: str,
    path: Path,
    load: Callable[[], AnimationSet],
    *notes: str,
    noun: str = "figure",
    solid: bool = False,
    sides: bool = True,
) -> AnimationSetInfo:
    """The set *key*, which *load* reads from *path*. *sides*: the game's commands can choose
    the side a figure is seen from; those of games with 3D models turn them instead."""
    args = {"animation_set": key, "numbers": "", "moves": "", "facing": ""}
    return AnimationSetInfo(
        key,
        title,
        path,
        load,
        noun=noun,
        solid=solid,
        args={k: v for k, v in args.items() if k != "facing" or (sides and not solid)},
        notes=(path.name, *filter(None, notes)),
    )


def said(name: str) -> str:
    """A move's name as the game's formats have it, in words: ``walk_unarmed``."""
    return name.replace("_", " ").strip()
