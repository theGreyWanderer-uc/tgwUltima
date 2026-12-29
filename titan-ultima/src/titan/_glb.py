"""Write surfaces as a GLB file, which Blender, Windows and most 3D programs open.

One file holds everything: the triangles, their colours and their textures. Whole maps have
writers of their own (``u9/region_glb.py``, ``dungeon_siege/scene_glb.py``).
"""

from __future__ import annotations

__all__ = ["write_glb"]

import io
import json
import struct
from pathlib import Path
from typing import Any, Sequence

import numpy as np
from PIL import Image

from titan._draw3d import Surface

_FLOAT, _U32 = 5126, 5125
_ARRAY, _INDICES = 34962, 34963
_REPEAT, _NEAREST, _LINEAR = 10497, 9728, 9729


class _Glb:
    """The parts of a file while it's put together."""

    def __init__(self, name: str) -> None:
        self.data = bytearray()
        self.json: dict[str, Any] = {
            "asset": {"version": "2.0", "generator": "titan"},
            "scene": 0,
            "scenes": [{"nodes": [0]}],
            "nodes": [{"name": name, "mesh": 0}],
            "meshes": [{"name": name, "primitives": []}],
        }
        self._images: dict[int, int] = {}

    def add(self, kind: str, entry: dict[str, Any]) -> int:
        self.json.setdefault(kind, []).append(entry)
        return len(self.json[kind]) - 1

    def view(self, data: bytes, target: int = 0) -> int:
        self.data += bytes(-len(self.data) % 4)
        entry = {"buffer": 0, "byteOffset": len(self.data), "byteLength": len(data)}
        self.data += data
        return self.add("bufferViews", {**entry, "target": target} if target else entry)

    def numbers(self, values: np.ndarray, target: int = _ARRAY) -> int:
        whole = target == _INDICES
        values = np.asarray(values, "<u4" if whole else "<f4")
        width = 1 if values.ndim == 1 else values.shape[1]
        entry: dict[str, Any] = {
            "bufferView": self.view(values.tobytes(), target),
            "componentType": _U32 if whole else _FLOAT,
            "count": len(values),
            "type": {1: "SCALAR", 2: "VEC2", 3: "VEC3", 4: "VEC4"}[width],
        }
        if width == 3:
            entry["min"] = [float(v) for v in values.min(axis=0)]
            entry["max"] = [float(v) for v in values.max(axis=0)]
        return self.add("accessors", entry)

    def texture(self, image: Image.Image, smooth: bool) -> int:
        if id(image) not in self._images:
            stream = io.BytesIO()
            image.save(stream, "PNG")
            view = self.view(stream.getvalue())
            source = self.add("images", {"bufferView": view, "mimeType": "image/png"})
            how = _LINEAR if smooth else _NEAREST
            sampler = {"magFilter": how, "wrapS": _REPEAT, "wrapT": _REPEAT}
            entry = {"source": source, "sampler": self.add("samplers", sampler)}
            self._images[id(image)] = self.add("textures", entry)
        return self._images[id(image)]

    def material(self, surface: Surface) -> int:
        look: dict[str, Any] = {"metallicFactor": 0.0, "roughnessFactor": 1.0}
        if surface.image is not None:
            texture = self.texture(surface.image, surface.smooth)
            look["baseColorTexture"] = {"index": texture}
        entry: dict[str, Any] = {"pbrMetallicRoughness": look, "doubleSided": True}
        if surface.mode == "cutout":
            entry["alphaMode"] = "MASK"
        elif surface.mode != "solid":
            entry["alphaMode"] = "BLEND"
            look["baseColorFactor"] = [1.0, 1.0, 1.0, surface.alpha]
        if surface.mode == "add":
            entry["emissiveFactor"] = [1.0, 1.0, 1.0]
            if "baseColorTexture" in look:
                entry["emissiveTexture"] = look["baseColorTexture"]
        return self.add("materials", entry)

    def surface(self, surface: Surface) -> None:
        points = surface.positions
        normals = surface.normals
        if normals is None:
            flat = np.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0])
            normals = np.repeat(flat[:, None, :], 3, axis=1)
        length = np.sqrt((normals**2).sum(axis=2, keepdims=True))
        normals = np.where(
            length > 0, normals / np.where(length > 0, length, 1), (0, 1, 0)
        )
        columns = {"POSITION": points, "NORMAL": normals}
        if surface.uvs is not None and surface.image is not None:
            columns["TEXCOORD_0"] = surface.uvs
        if surface.colors is not None:  # the file wants them linear
            columns["COLOR_0"] = (surface.colors / 255) ** 2.2
        widths = [part.shape[2] for part in columns.values()]
        rows = np.concatenate(
            [part.reshape(-1, part.shape[2]) for part in columns.values()], axis=1
        ).astype(np.float32)
        rows, faces = np.unique(rows, axis=0, return_inverse=True)
        parts = np.split(rows, np.cumsum(widths)[:-1], axis=1)
        self.json["meshes"][0]["primitives"].append(
            {
                "attributes": {n: self.numbers(p) for n, p in zip(columns, parts)},
                "indices": self.numbers(faces.reshape(-1), _INDICES),
                "material": self.material(surface),
            }
        )

    def write(self, path: Path) -> None:
        self.data += bytes(-len(self.data) % 4)
        self.json["buffers"] = [{"byteLength": len(self.data)}]
        text = json.dumps(self.json, separators=(",", ":")).encode()
        text += b" " * (-len(text) % 4)
        size = 12 + 8 + len(text) + 8 + len(self.data)
        with path.open("wb") as stream:
            stream.write(struct.pack("<4s2I", b"glTF", 2, size))
            stream.write(struct.pack("<I4s", len(text), b"JSON") + text)
            stream.write(struct.pack("<I4s", len(self.data), b"BIN\0") + self.data)


def write_glb(surfaces: Sequence[Surface], path: Path, name: str = "model") -> None:
    """Write *surfaces* to *path*, as one object called *name*."""
    glb = _Glb(name)
    for surface in surfaces:
        if len(surface.positions):
            glb.surface(surface)
    glb.write(path)
