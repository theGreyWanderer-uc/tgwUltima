"""Ultima V: Lazarus maps: Britannia's overworld, the Underworld and the dungeons.

Lazarus is one Dungeon Siege map of 94 regions. The 61 ``ow-*`` regions tile the
overworld, which repeats every 2460 m east-west and 2420 m north-south; the seven
``uw-*`` are the Underworld: six caves whose terrain never connects, so there is
no true distance between them and they are drawn side by side. Everything else (dungeons, castles' cellars, shrines)
is drawn region by region.
"""

from __future__ import annotations

__all__ = [
    "LAYERS",
    "LazarusMap",
    "RegionInfo",
    "VIEWS",
    "region_names",
    "render_map",
]

import math
import tempfile
from collections import defaultdict
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Optional

import numpy as np

from titan._meta import Installation
from titan.dungeon_siege.objects import PlacedObject, TemplateSet
from titan.dungeon_siege.scene_glb import GlbExport, export_scene_glb
from titan.dungeon_siege.tank import TankSet
from titan.dungeon_siege.world import (
    SiegeMap,
    TerrainNode,
    WorldLayout,
    repeat_edges,
    solve_layout,
    spread_groups,
)
from titan.errors import InstallNotFoundError, InvalidDataError
from titan.u5laz.lazarus import own_tanks

LAYERS = {"overworld": "ow-", "underworld": "uw-"}
"""Layer -> how its regions' names start."""
VIEWS = ("top", "south")

_CORNER = "ow-50"
"""The northwest region when the repeating overworld is laid flat."""
_MARKER = "b_u6p_objects_purplealpha"
"""Texture of the spots to click for sailing, docking and climbing: not scenery."""
_GANGPLANK = "t_u6p_u6pwtr_plank_ship"
"""Terrain pieces (``..._ship2shore``, ``..._ship2dock``) where a ship can land. The map
has one at every landing place, but they aren't seen in play."""
_MIST = "m_i_glb_mist-"
"""Drifting mist: sheets that would hide the ground on a map."""
_REPEATED_SEA = 48.0
"""Metres of the sea beyond the cut drawn again in the south view, which looks under
the water there. The overworld's northern 50 m is open sea, so no island is sliced."""
_SHOWN_SEA = 40.0
"""How many of those metres the picture shows: the rest hides where they end."""
_TANKS = (
    "logic",
    "objects",
    "terrain",
    "britannia_art",
    "britannia_logic",
    "lazarus_art",
    "lazarus_logic",
    "map",
)
LAYER_PIXELS_PER_METRE = 6.0
"""Full size of a whole layer: the overworld is about 14,800 pixels wide."""
REGION_PIXELS_PER_METRE = 16.0
"""Full size of one or more regions."""
_MAX_EDGE = 16_384
_SMOOTH_EDGE = 4096
"""Largest picture that gets the best anti-aliasing (it needs a lot of video memory)."""


@dataclass(frozen=True)
class RegionInfo:
    """One region, for lists."""

    name: str
    title: str
    """Its designers' description (``"Britanny Bay"``), or ``""``."""
    layer: str
    """``"overworld"``, ``"underworld"`` or ``""``."""


def region_names(region: str) -> list[str]:
    """The names in ``"uw-4,uw-5"``, each once."""
    names = (name.strip().lower() for name in region.split(","))
    return list(dict.fromkeys(name for name in names if name))


class LazarusMap:
    """The Lazarus map in an install. Use as a context manager."""

    def __init__(self, install: Installation) -> None:
        missing = [key for key in _TANKS if key not in install.resources]
        if missing:
            raise InstallNotFoundError(
                f"Ultima V: Lazarus is incomplete, missing {', '.join(missing)}; "
                "`titan u5laz lazarus-check` lists what it needs"
            )
        self.files = TankSet(install.resources[key] for key in _TANKS)
        self._own = own_tanks(install.resources)
        try:
            self.map = SiegeMap(self.files, "lazarus")
        except InvalidDataError:
            self.files.close()
            raise

    def __enter__(self) -> LazarusMap:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.files.close()

    def is_own(self, path: str) -> bool:
        """Whether the file at *path* is Lazarus's, and not Dungeon Siege's."""
        tank = self.files.owner(path)
        return tank is not None and tank.path in self._own

    def regions(self) -> list[RegionInfo]:
        """Every region, in number order."""

        def order(name: str) -> tuple:
            head, _, number = name.rpartition("-")
            return (head, int(number)) if number.isdigit() else (name, 0)

        found = []
        for name in sorted(self.map.region_names(), key=order):
            title = self.map.description(name)
            layer = next((k for k, v in LAYERS.items() if name.startswith(v)), "")
            found.append(
                RegionInfo(name, "" if title.lower() == "none" else title, layer)
            )
        return found

    def export_glb(
        self,
        output: str | Path,
        *,
        region: str = "",
        layer: str = "overworld",
        objects: bool = True,
        repeat_sea: bool = False,
    ) -> GlbExport:
        """Write one region, or a whole layer, as a textured GLB: the terrain and,
        with *objects*, what stands on it (not people or monsters). *region* can
        name several, separated by commas (``"uw-4,uw-5"``).

        *repeat_sea* continues a layer that repeats a little past its north and south
        edges, and sets the result's ``frame`` to the layer and the sea south of it.
        """
        names = self.map.region_names()
        if region:
            wanted = region_names(region)
            for name in wanted:
                if name not in names:
                    raise ValueError(f"no region {name!r}; `titan u5laz region-list`")
        else:
            wanted = [name for name in names if name.startswith(LAYERS[layer])]
        regions = [self.map.region(name) for name in wanted]
        layout = solve_layout(self.map, regions, corner=_CORNER)
        nodes = [node for item in regions for node in item.nodes.values()]
        nodes = [node for node in nodes if not node.mesh.startswith(_GANGPLANK)]
        layout = spread_groups(self.map, layout, nodes)
        placed: list[PlacedObject] = []
        if objects:
            templates = TemplateSet(self.files)
            for name in wanted:
                placed += self.map.objects(name, templates)
            placed = [
                item
                for item in placed
                if (0, _MARKER) not in item.textures
                and not item.model.startswith(_MIST)
            ]
        if not repeat_sea or region:
            return export_scene_glb(self.map, layout, nodes, output, placed)

        shown, copies, source = repeat_edges(self.map, layout, nodes, _REPEATED_SEA)
        again: dict[int, list[int]] = defaultdict(list)
        for guid, node in source.items():
            again[node].append(guid)
        extra = [
            replace(item, node=guid) for item in placed for guid in again[item.node]
        ]
        scene = export_scene_glb(
            self.map, shown, [*nodes, *copies], output, [*placed, *extra]
        )
        if not copies:
            return scene
        return replace(
            scene,
            nodes=scene.nodes - len(copies),
            objects=scene.objects - len(extra),
            frame=self._frame(layout, nodes),
        )

    def _frame(self, layout: WorldLayout, nodes: list[TerrainNode]) -> tuple:
        """The layer's rectangle at sea level, and the repeated sea south of it."""
        low, high = [], []
        for node in nodes:
            mesh = self.map.mesh(node.mesh)
            if mesh is None or not len(mesh.positions):
                continue
            matrix = layout.transforms[node.guid]
            points = mesh.positions @ matrix[:3, :3].T + matrix[:3, 3]
            low.append(points.min(axis=0))
            high.append(points.max(axis=0))
        lows, highs = np.array(low), np.array(high)
        (west, _, north), (east, _, south) = lows.min(axis=0), highs.max(axis=0)
        # Nothing there is higher than the water.
        level = float(highs[lows[:, 2] < north + _SHOWN_SEA, 1].max())
        return (
            (float(west), level, float(north)),
            (float(east), level, float(south) + _SHOWN_SEA),
        )


def _picture_size(scene: GlbExport, view: str, scale: float) -> tuple[int, int]:
    """Pixels for *scale* pixels per metre, reduced if the renderer can't go that big."""
    from titan._render_glb import SOUTH_HIGH_CAMERA_OFFSET

    (x0, y0, z0), (x1, y1, z1) = scene.frame or scene.bounds
    wide, high = x1 - x0, z1 - z0
    if view == "south":
        _, up, back = SOUTH_HIGH_CAMERA_OFFSET
        high = (high * up + (y1 - y0) * back) / math.hypot(up, back)
    scale = min(scale, _MAX_EDGE / max(wide, high, 1.0))
    return max(1, round(wide * scale)), max(1, round(high * scale))


def render_map(
    lazarus: LazarusMap,
    output: str | Path,
    *,
    region: str = "",
    layer: str = "overworld",
    view: str = "top",
    factor: float = 1.0,
    objects: bool = True,
    glb: Optional[str | Path] = None,
) -> tuple[GlbExport, int, int]:
    """Draw *region* (one or more) or a whole layer to a PNG; returns the scene and picture size.

    *factor* scales the full size. The scene is also kept at *glb* when given; for the
    south view of a layer that repeats, it has the repeated sea too.
    """
    from titan._render_glb import render_glb

    # A virus scanner can still be reading the scene when it's time to delete it.
    with tempfile.TemporaryDirectory(
        prefix="titan-u5-", ignore_cleanup_errors=True
    ) as folder:
        scene = lazarus.export_glb(
            glb or Path(folder) / "scene.glb",
            region=region,
            layer=layer,
            objects=objects,
            repeat_sea=view == "south",
        )
        low, high = scene.frame or scene.bounds
        full = REGION_PIXELS_PER_METRE if region else LAYER_PIXELS_PER_METRE
        width, height = _picture_size(scene, view, full * factor)
        smooth = max(width, height) <= _SMOOTH_EDGE
        render_glb(
            scene.path,
            output,
            width=width,
            height=height,
            fit_margin=1.0,
            view="top" if view == "top" else "south-high",
            anti_aliasing="ssaa" if smooth else "fxaa",
            ambient_strength=0.5,
            headlight_intensity=2.0,
            background="#0c1118",
            background_top="#0c1118",
            solid_cutouts=True,
            frame=(low[0], high[0], low[1], high[1], low[2], high[2]),
        )
    return scene, width, height
