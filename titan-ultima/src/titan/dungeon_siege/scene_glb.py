"""Export placed Dungeon Siege terrain and objects as a textured GLB.

The scene keeps :mod:`titan.dungeon_siege.world`'s axes (Y up, north -Z, metres),
which are also GLB's. Everything is merged into one mesh per texture: a region has
thousands of small pieces but only a few dozen textures.
"""

from __future__ import annotations

__all__ = [
    "GlbExport",
    "TextureLibrary",
    "export_scene_glb",
    "texture_uses_alpha",
]

import io
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Iterator, Optional

import numpy as np
from PIL import Image

from titan._cutout import fill_hidden_colour
from titan.dungeon_siege.asp import AspMesh
from titan.dungeon_siege.gas import parse_gas
from titan.dungeon_siege.objects import PlacedObject
from titan.dungeon_siege.raw import decode_raw
from titan.dungeon_siege.sno import SnoMesh
from titan.dungeon_siege.tank import TankSet
from titan.dungeon_siege.world import SiegeMap, TerrainNode, WorldLayout
from titan.errors import InvalidDataError, UnsupportedError


def texture_uses_alpha(description: bytes, name: str) -> bool:
    """Whether *description*, the GAS file beside texture *name*, turns its alpha on."""
    return any(
        item.name.lower() == name
        and "true" in (item.get("hasalpha").lower(), item.get("alphatest").lower())
        for item in parse_gas(description).sections(type="tsd")
    )


class TextureLibrary:
    """Textures by name, wherever under ``art`` they are stored."""

    def __init__(self, files: TankSet) -> None:
        self._files = files
        self._paths: dict[str, str] = {}
        for suffix in (".psd", ".raw"):  # a RAW wins over the PSD it was made from
            for path in files:
                if path.startswith("art/") and path.endswith(suffix):
                    self._paths[path.rsplit("/", 1)[-1][:-4]] = path

    def __contains__(self, name: str) -> bool:
        return name in self._paths

    def __iter__(self) -> Iterator[str]:
        """Every texture's name, in lower case."""
        return iter(self._paths)

    def image(self, name: str) -> Optional[Image.Image]:
        """The texture *name* as RGBA, or ``None`` when no tank has it."""
        path = self._paths.get(name)
        if path is None:
            return None
        data = self._files.read(path)
        if path.endswith(".raw"):
            return decode_raw(data, path)
        return Image.open(io.BytesIO(data)).convert("RGBA")

    def uses_alpha(self, name: str) -> bool:
        """Whether the GAS file beside terrain texture *name* turns its alpha on.

        Without that the game draws terrain solid, and the alpha can be anything:
        many beach and cliff textures have half of it, or all, empty. Object
        textures don't follow this; trees have real holes and no such setting.
        """
        path = self._paths.get(name, "")[:-4] + ".gas"
        return path in self._files and texture_uses_alpha(self._files.read(path), name)


@dataclass(frozen=True)
class GlbExport:
    """What :func:`export_scene_glb` wrote."""

    path: Path
    nodes: int
    triangles: int
    materials: int
    bounds: tuple[tuple[float, float, float], tuple[float, float, float]]
    """Lowest and highest corner, in metres."""
    missing_textures: tuple[str, ...]
    parts: int = 1
    """Separate groups of regions (see :func:`~titan.dungeon_siege.world.spread_groups`)."""
    objects: int = 0
    skipped_objects: int = 0
    """Objects left out because their terrain node or model is missing."""
    frame: Optional[tuple[tuple[float, float, float], tuple[float, float, float]]] = (
        None
    )
    """The part a picture should show, like :attr:`bounds`, when that isn't all."""


@dataclass
class _Buffers:
    positions: list[np.ndarray] = field(default_factory=list)
    normals: list[np.ndarray] = field(default_factory=list)
    uvs: list[np.ndarray] = field(default_factory=list)
    faces: list[np.ndarray] = field(default_factory=list)
    count: int = 0

    def add(
        self,
        positions: np.ndarray,
        normals: np.ndarray,
        uvs: np.ndarray,
        faces: np.ndarray,
    ) -> None:
        self.positions.append(positions)
        self.normals.append(normals)
        self.uvs.append(uvs)
        self.faces.append(faces + self.count)
        self.count += len(positions)


def _place(
    buffers: dict[str, _Buffers],
    mesh: SnoMesh | AspMesh,
    matrices: np.ndarray,
    parts: Iterable[tuple[str, np.ndarray]],
) -> None:
    """Add one copy of *mesh* for each matrix. *parts* are its textures and faces."""
    turns = matrices[:, :3, :3]
    sizes = np.cbrt(np.abs(np.linalg.det(turns)))  # normals stay one unit long
    straight = turns / np.where(sizes > 0, sizes, 1)[:, None, None]
    for texture, triangles in parts:
        if not len(triangles):
            continue
        used, faces = np.unique(triangles, return_inverse=True)
        points = np.einsum("nij,vj->nvi", turns, mesh.positions[used])
        points += matrices[:, None, :3, 3]
        normals = np.einsum("nij,vj->nvi", straight, mesh.normals[used])
        starts = np.arange(len(matrices))[:, None, None] * len(used)
        buffers[texture].add(
            points.reshape(-1, 3).astype(np.float32),
            normals.reshape(-1, 3).astype(np.float32),
            np.tile(mesh.uvs[used], (len(matrices), 1)).astype(np.float32),
            (faces.reshape(1, -1, 3) + starts).reshape(-1, 3),
        )


def _collect_terrain(
    buffers: dict[str, _Buffers],
    siege_map: SiegeMap,
    layout: WorldLayout,
    nodes: Iterable[TerrainNode],
) -> None:
    alike: dict[tuple[str, str], list[np.ndarray]] = defaultdict(list)
    for node in nodes:
        alike[node.mesh, node.texture_set].append(layout.transforms[node.guid])
    for (name, texture_set), placed in alike.items():
        mesh = siege_map.mesh(name)
        assert mesh is not None  # a placed node has its mesh
        parts = (
            (part.texture.lower().replace("_xxx_", f"_{texture_set}_"), part.faces)
            for part in mesh.surfaces
        )
        _place(buffers, mesh, np.array(placed), parts)


def _collect_objects(
    buffers: dict[str, _Buffers],
    siege_map: SiegeMap,
    layout: WorldLayout,
    objects: Iterable[PlacedObject],
) -> tuple[int, int]:
    """How many objects were added, and how many have no node or model."""
    added = skipped = 0
    alike: dict[tuple, list[np.ndarray]] = defaultdict(list)
    for item in objects:
        if item.node not in layout.transforms or siege_map.model(item.model) is None:
            skipped += 1
            continue
        place = layout.transforms[item.node] @ item.matrix
        alike[item.model, item.textures].append(place)
        added += 1
    for (name, replaced), placed in alike.items():
        model = siege_map.model(name)
        assert model is not None
        names = {**dict(enumerate(model.textures)), **dict(replaced)}
        parts = ((names.get(p.texture, "").lower(), p.faces) for p in model.surfaces)
        _place(buffers, model, np.array(placed), parts)
    return added, skipped


def _alpha_mode(image: Image.Image) -> Optional[str]:
    """How to draw a texture's alpha; ``None`` when nothing of it would show."""
    alpha = np.asarray(image.getchannel("A"))
    if alpha.max() < 8:
        return None
    if alpha.min() > 247:
        return "OPAQUE"
    partial = np.mean((alpha > 32) & (alpha < 224))
    return "BLEND" if partial > 0.5 else "MASK"


def export_scene_glb(
    siege_map: SiegeMap,
    layout: WorldLayout,
    nodes: Iterable[TerrainNode],
    output: str | Path,
    objects: Iterable[PlacedObject] = (),
    textures: Optional[TextureLibrary] = None,
) -> GlbExport:
    """Write *nodes* and *objects* as one GLB, placed as *layout* has them."""
    try:
        import trimesh
    except ImportError as error:
        raise UnsupportedError(
            'trimesh is required for GLB export: pip install "titan-ultima[glb]"'
        ) from error
    textures = textures or TextureLibrary(siege_map.files)
    nodes = [node for node in nodes if node.guid in layout.transforms]
    buffers: dict[str, _Buffers] = defaultdict(_Buffers)
    _collect_terrain(buffers, siege_map, layout, nodes)
    terrain = set(buffers)
    added, skipped = _collect_objects(buffers, siege_map, layout, objects)
    scene = trimesh.Scene(base_frame="terrain")
    missing, low, high, triangles = [], [], [], 0
    for name, part in sorted(buffers.items()):
        image = textures.image(name)
        if image is None:
            missing.append(name)
            image = Image.new("RGBA", (2, 2), (255, 0, 255, 255))
        solid = name in terrain and not textures.uses_alpha(name)
        mode = "OPAQUE" if solid else _alpha_mode(image)
        if mode is None:
            continue
        if mode == "MASK":
            image = fill_hidden_colour(image)
        positions = np.concatenate(part.positions)
        faces = np.concatenate(part.faces)
        mesh = trimesh.Trimesh(
            vertices=positions,
            faces=faces,
            vertex_normals=np.concatenate(part.normals),
            process=False,
            validate=False,
        )
        material = trimesh.visual.material.PBRMaterial(
            name=name,
            baseColorTexture=image if mode != "OPAQUE" else image.convert("RGB"),
            metallicFactor=0.0,
            roughnessFactor=1.0,
            alphaMode=mode,
            alphaCutoff=0.5 if mode == "MASK" else None,
            doubleSided=mode != "OPAQUE",  # leaves are single sheets
        )
        mesh.visual = trimesh.visual.texture.TextureVisuals(
            uv=np.concatenate(part.uvs), material=material
        )
        scene.add_geometry(mesh, geom_name=name, node_name=name)
        triangles += len(faces)
        low.append(positions.min(axis=0))
        high.append(positions.max(axis=0))
    if not low:
        raise InvalidDataError("there is no visible terrain to export")
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(scene.export(file_type="glb"))
    return GlbExport(
        output,
        len(nodes),
        triangles,
        len(scene.geometry),
        (
            tuple(float(v) for v in np.min(low, axis=0)),
            tuple(float(v) for v in np.max(high, axis=0)),
        ),
        tuple(missing),
        len({layout.group_of[node.guid] for node in nodes}),
        added,
        skipped,
    )
