"""The 3D models an Ultima IX flavor has (``titan._meta.list_models`` provider): all of
``sappear.flx``, by the numbers the game gives them. ``TYPES.DAT`` says what looks like each,
and which of that is alive."""

from __future__ import annotations

__all__ = ["ModelLooks", "list_models", "living_models"]

import struct
from functools import lru_cache, partial
from pathlib import Path
from typing import Callable, Iterable, Mapping, Optional

import numpy as np
from PIL import Image

from titan._archive_list import child, files, install_of
from titan._draw3d import Mode
from titan._meta import Flavor, ModelSetInfo
from titan._model_list import gathered, model_set, shown_mode, y_up
from titan._palettes import palette_file
from titan._picture_list import listed_names
from titan.errors import TitanError
from titan.models import Model, ModelEntry, ModelSet, Surface
from titan.u9.flx_archive import U9FlxFile
from titan.u9.mesh_export import model_limb_world_matrices
from titan.u9.model import INDEXED_HEADER_SIZE, U9Material, U9Model, material_alpha
from titan.u9.model_naming import names_for_model
from titan.u9.picture_list import Textures, stored_textures
from titan.u9.typename import U9TypeNames
from titan.u9.types_dat import U9TypesDat

_UNUSED = "The game can't read it"
_TOP = 0
"""The most detailed of a model's versions."""
_CORNERS = (0, 2, 1)
"""The order of a triangle's corners that turns its front to the viewer."""


def _look(
    material: Optional[U9Material],
) -> tuple[int, int, Optional[Mode], float]:
    """The texture of a triangle, its frame, and how it's drawn: as the texture's own holes
    say, for ``None``."""
    if material is None:
        return -1, 0, None, 1.0
    alpha = material_alpha(material) / 255
    mode: Optional[Mode] = None
    if material.is_additive:
        mode = "add"
    elif alpha < 1 or material.is_sorted:
        mode = "blend"
    return material.texture_id, material.cur_frame, mode, alpha


class ModelLooks:
    """The textures of 3D models: makes surfaces of a model, posed or not."""

    def __init__(self, textures: Optional[Textures]) -> None:
        @lru_cache(maxsize=256)
        def image(number: int, frame: int) -> Optional[Image.Image]:
            if textures is None:
                return None
            try:
                frames = textures.draw(number)
            except (TitanError, IndexError, struct.error):
                return None
            return frames[frame % len(frames)].image if frames else None

        self._image = image

    def surfaces(self, model: U9Model) -> tuple[Surface, ...]:
        """*model* as it stands, a surface for each of its textures."""
        return self.moving(model)(model)

    def moving(self, model: U9Model) -> Callable[[U9Model], tuple[Surface, ...]]:
        """Gives the surfaces of *model* with its limbs moved: for the same model, of which
        only the limbs' places differ."""
        triangles = [
            (at, lod, triangle, material)
            for at, limb in enumerate(model.limbs)
            for lod in limb.lods[_TOP : _TOP + 1]
            if lod is not None
            for triangle in lod.triangles
            for material in (
                lod.materials[triangle.material_index] if lod.materials else None,
            )
            if material is None or not material.is_invisible
        ]
        parts = []
        for look, places in gathered(_look(t[3]) for t in triangles).items():
            chosen = [triangles[place] for place in places]
            texture, frame, mode, alpha = look
            image = self._image(texture, frame) if texture >= 0 else None
            corners = [
                (lod, [t.corners[c] for c in _CORNERS]) for _, lod, t, _ in chosen
            ]
            parts.append(
                (
                    np.array([at for at, *_ in chosen]),
                    np.array(
                        [
                            [lod.vertices[c.vertex_index] for c in t]
                            for lod, t in corners
                        ]
                    ),
                    np.array([[c.normal for c in t] for _, t in corners]),
                    partial(
                        Surface,
                        uvs=np.array([[c.uv for c in t] for _, t in corners]),
                        image=image,
                        mode=mode or shown_mode(image),
                        alpha=alpha,
                    ),
                )
            )

        def surfaces(posed: U9Model) -> tuple[Surface, ...]:
            worlds = model_limb_world_matrices(posed)
            places = np.array([worlds[at] for at in range(len(posed.limbs))])
            places = places.reshape(-1, 4, 4)
            turns, moves = places[:, :3, :3], places[:, :3, 3]
            upright = _normal_turns(turns)
            found = []
            for limbs, points, normals, surface in parts:
                points = np.einsum("nij,nkj->nki", turns[limbs], points)
                normals = np.einsum("nij,nkj->nki", upright[limbs], normals)
                lengths = np.linalg.norm(normals, axis=-1, keepdims=True)
                found.append(
                    surface(
                        y_up(points + moves[limbs][:, None]),
                        normals=y_up(normals / np.where(lengths, lengths, 1)),
                    )
                )
            return tuple(found)

        return surfaces


def _normal_turns(turns: np.ndarray) -> np.ndarray:
    """What *turns*, ``(n, 3, 3)``, do to the normals of a surface, but for their length."""
    x, y, z = turns[:, 0], turns[:, 1], turns[:, 2]
    beside = np.stack([np.cross(y, z), np.cross(z, x), np.cross(x, y)], axis=1)
    flipped = np.einsum("ni,ni->n", x, beside[:, 0]) < 0
    return np.where(flipped[:, None, None], -beside, beside)


def living_models(types: Optional[U9TypesDat]) -> set[int]:
    """The models of people and creatures, whose types come first."""
    if types is None:
        return set()
    return {
        record.default_model_id
        for record in types
        if record.is_active and record.type_id < types.header.npc_type_count
    }


def list_models(flavor: Flavor, config: dict) -> list[ModelSetInfo]:
    install = install_of(flavor, config)
    static = child(install.root, "static") if install else None

    def find(name: str) -> Optional[Path]:
        return next(iter(files(static, name)), None)

    path = find("sappear.flx")
    if path is None:
        return []
    typenames, types_path = find("TYPENAME.FLX"), find("TYPES.DAT")
    colors = palette_file(flavor, config)
    textures, info = stored_textures(static)

    def load(
        wanted: Callable[[Mapping[int, bytes], set[int]], Iterable[int]],
    ) -> ModelSet:
        archive = U9FlxFile(path)
        types = U9TypesDat.from_file(types_path) if types_path else None
        names = U9TypeNames.from_file(typenames) if typenames else None
        looks = ModelLooks(Textures(textures, info, colors) if textures else None)
        heads = {n: head for n, head in archive.heads(4).items() if len(head) == 4}

        def orphaned(number: int) -> bool:
            return struct.unpack("<I", heads[number])[0] == INDEXED_HEADER_SIZE

        def read(number: int) -> Model:
            data = archive.read_entry(number)
            parse = U9Model.parse_forensic if orphaned(number) else U9Model.parse
            model = parse(data, number)
            surfaces = looks.surfaces(model)
            used = {
                material.texture_id
                for limb in model.limbs
                for material in (limb.lods[_TOP].materials if limb.lods[_TOP] else ())
                if not material.is_invisible
            }
            return Model(
                surfaces,
                {
                    "triangles": sum(len(s.positions) for s in surfaces),
                    "parts": len(model.limbs),
                    "textures": ", ".join(map(str, sorted(used))) or "none",
                },
            )

        entries = [
            ModelEntry(
                number,
                listed_names(names_for_model(number, types, names))
                if types and names
                else "",
                _UNUSED if orphaned(number) else "",
            )
            for number in sorted(wanted(heads, living_models(types)))
        ]
        return ModelSet(entries, read)

    return [
        model_set(
            "creatures",
            "People & creatures",
            path,
            lambda: load(lambda heads, living: living & heads.keys()),
        ),
        model_set(
            "things",
            "Things",
            path,
            lambda: load(lambda heads, living: heads.keys() - living),
        ),
    ]
