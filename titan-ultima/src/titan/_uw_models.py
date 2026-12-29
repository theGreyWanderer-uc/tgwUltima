"""The 3D models of both Ultima Underworld games: the furniture, doors and boulders inside
the program itself (:mod:`titan.uw2.exe_models`).

Their numbers are places in the program's table. A model's textures are pictures of
``TMOBJ.GR``, of which an object picks one of a few: the first is shown, and for doors, of
which each level has its own, the first of ``DOORS.GR``. What shows the level's walls (door
frames, secret doors) is shown without a texture, and squares of nothing else are left out.
"""

from __future__ import annotations

__all__ = ["list_uw_models"]

from functools import lru_cache
from pathlib import Path
from typing import Callable, Mapping, Optional

import numpy as np
from PIL import Image

from titan._archive_list import files, install_of
from titan._meta import Flavor, ModelSetInfo
from titan._model_list import gathered, model_set, y_up
from titan._uw_pictures import object_names
from titan.models import Model, ModelEntry, ModelSet, Surface
from titan.protocols import Palette
from titan.uw2.exe_models import (
    ITEM_MODEL_INDEX,
    MODEL_COUNT,
    ModelTriangle,
    UW2ModelArchive,
    shaded_palette_index,
)
from titan.uw2.gr import UW2GRArchive
from titan.uw2.instances import (
    BRIDGE_ITEM,
    DOOR_FIRST,
    LEVER_ITEM,
    SWITCH_ITEM,
    WRITING_ITEM,
)
from titan.uw2.strings import GameStrings

_ITEMS: Mapping[int, int] = {
    **{model: item for item, model in reversed(ITEM_MODEL_INDEX.items())},
    0x02: BRIDGE_ITEM,
    0x0E: DOOR_FIRST,
    0x10: LEVER_ITEM,
    0x11: SWITCH_ITEM,
    0x12: WRITING_ITEM,
}
"""Model -> the first object that looks like it, whose name it gets."""
_NAMES = {0x01: "door frame", 0x0F: "secret door", 0x18: "table"}
_DOOR = 0x0E
_LEVEL_WALLS = (0x14, 0x16)
"""Squares that show a wall's texture."""
_CEILING = 1.0
"""How high up to draw what reaches to the ceiling, which is at another height everywhere."""


def _model(
    archive: UW2ModelArchive,
    index: int,
    colors: Palette,
    texture: Callable[[str, int], Optional[Image.Image]],
) -> Model:
    model = archive.model(index)
    choice = archive.textures(index)
    image = None
    if index == _DOOR:
        image = texture("DOORS.GR", 0)
    elif choice:
        image = texture("TMOBJ.GR", choice[0])
    palette = colors.colors

    def shades(triangle: ModelTriangle) -> list[tuple[int, int, int]]:
        steps = triangle.corner_shades or (triangle.shade,) * 3
        color = triangle.palette_index
        return [palette[shaded_palette_index(palette, color, step)] for step in steps]

    surfaces = []
    painted = [t.textured and image is not None for t in model.triangles]
    for with_image, places in gathered(painted).items():
        triangles = [model.triangles[place] for place in places]
        corners = np.array(
            [
                [(v.x, v.y, _CEILING if v.roof else v.z) for v in t.vertices]
                for t in triangles
            ]
        )
        uvs = np.array([[(v.u, v.v) for v in t.vertices] for t in triangles])
        surfaces.append(
            Surface(
                y_up(corners),
                uvs if with_image else None,
                image=image if with_image else None,
                colors=None if with_image else np.array(list(map(shades, triangles))),
                mode="cutout" if with_image else "solid",
                smooth=False,
            )
        )
    details: dict[str, str | int | float] = {"triangles": len(model.triangles)}
    if choice:
        last = f" to {choice[-1]}" if len(choice) > 1 else ""
        details["textures"] = f"TMOBJ.GR {choice[0]}{last}"
    elif any(t.textured for t in model.triangles):
        details["textures"] = "from the level"
    return Model(tuple(surfaces), details)


def list_uw_models(
    flavor: Flavor, config: dict, read_palette: Callable[[Path, int], Palette]
) -> list[ModelSetInfo]:
    """The models of an install of either game."""
    install = install_of(flavor, config)
    colors = install.resources.get("palette") if install else None
    if install is None or colors is None or not colors.is_file():
        return []
    data = colors.parent
    program = next(iter(files(data.parent, "UW2.EXE", "UW.EXE")), None)
    if program is None:
        return []

    def load() -> ModelSet:
        archive = UW2ModelArchive.from_file(program)
        palette = read_palette(colors, 0)
        allpals, strings = (
            next(iter(files(data, name)), None)
            for name in ("ALLPALS.DAT", "STRINGS.PAK")
        )
        names = object_names(GameStrings.from_file(strings)) if strings else {}

        @lru_cache(maxsize=None)
        def pictures(name: str) -> Optional[UW2GRArchive]:
            found = next(iter(files(data, name)), None)
            return UW2GRArchive.from_file(found, allpals) if found else None

        def texture(name: str, number: int) -> Optional[Image.Image]:
            images = pictures(name)
            return images.image(number).to_image(palette) if images else None  # type: ignore[arg-type]

        entries = [
            ModelEntry(n, _NAMES.get(n) or names.get(_ITEMS.get(n, -1), "").strip())
            for n in range(MODEL_COUNT)
            if n not in _LEVEL_WALLS and archive.model(n).triangles
        ]
        return ModelSet(entries, lambda n: _model(archive, n, palette, texture))

    return [model_set("things", "Furniture, doors and boulders", program, load)]
