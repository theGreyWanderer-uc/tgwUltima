"""What is on a Savage Empire install's maps (``titan._meta.list_placed`` provider).

The game has Ultima VI's engine (:func:`titan.u6.placed_list.engine_maps`), its eggs another
object number and other rules: an egg works once, at any time, and how many it brings depends on
what it is. Those rules are from the public project ``u6se-decompiled``; no code or text is from
there.
"""

from __future__ import annotations

__all__ = ["EGG_OBJ_N", "list_placed"]

from pathlib import Path
from typing import Optional

from titan._archive_list import install_of
from titan._meta import Flavor, PlacedSetInfo
from titan.se.game_profile import SE_PROFILE, resolve_savage_directory
from titan.se.map_list import UNDERGROUND_LEVELS
from titan.se.references import read_savage_names
from titan.u6.object import U6Object
from titan.u6.placed_list import CERTAIN, engine_maps

EGG_OBJ_N = 0xE6
_SWARMS = {0x7F: "10 to 20", 0xCB: "10 to 20"}
"""What always comes in a number of its own."""
_MYRMIDEX, _NEST = 0x143, 1
"""They come in swarms on the first underground level."""
_IN_GROUPS = (0x11A, 0x12D, *range(0x136, 0x147))
"""Those that come in the number an egg has: people, for the most part."""


def comes(egg: U6Object, template: U6Object) -> str:
    """How many of something an egg brings; ``""`` for one."""
    kind, count = template.obj_n, template.qty
    if kind in _SWARMS:
        return _SWARMS[kind]
    if kind == _MYRMIDEX and egg.z == _NEST:
        return "5 to 15"
    if kind not in _IN_GROUPS or count < 2:
        return ""
    if kind == _MYRMIDEX or egg.qty > CERTAIN:
        return str(count)
    return f"up to {count}"


def list_placed(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    """The surface and each underground level that the game uses."""
    install = install_of(flavor, config)
    if install is None:
        return []
    try:
        root = resolve_savage_directory(install.root)
    except ValueError:
        return []
    return engine_maps(
        root,
        save,
        lambda: read_savage_names(root),
        ("underground", "Underground level"),
        SE_PROFILE,
        EGG_OBJ_N,
        comes=comes,
        below=UNDERGROUND_LEVELS,
    )
