"""Read SNO files: siege nodes, the terrain pieces Dungeon Siege maps are built from.

A node is a textured mesh in its own coordinates (Y up, metres) plus *doors*:
frames on its edges where another node's door attaches. The collision data after
the mesh isn't read.
"""

from __future__ import annotations

__all__ = ["SnoMesh", "SnoSurface", "parse_sno"]

import struct
from dataclasses import dataclass

import numpy as np

from titan.errors import InvalidDataError

_VERTEX = np.dtype(
    [("position", "<f4", 3), ("normal", "<f4", 3), ("color", "u1", 4), ("uv", "<f4", 2)]
)


@dataclass(frozen=True)
class SnoSurface:
    """The triangles drawn with one texture."""

    texture: str
    """Texture name without extension. ``_xxx_`` stands for the texture set of the
    placed node (``texsetabbr`` in ``nodes.gas``)."""
    faces: np.ndarray
    """``(n, 3)`` indices into the mesh's vertices."""


@dataclass(frozen=True)
class SnoMesh:
    version: tuple[int, int]
    positions: np.ndarray
    normals: np.ndarray
    colors: np.ndarray
    """``(n, 4)`` bytes as stored: blue, green, red, alpha (baked light)."""
    uvs: np.ndarray
    surfaces: tuple[SnoSurface, ...]
    doors: dict[int, np.ndarray]
    """Door id -> 4x4 matrix from the door's frame to the node's."""


def parse_sno(data: bytes, name: str = "SNO") -> SnoMesh:
    """Parse one ``.sno`` file; :class:`~titan.errors.InvalidDataError` if damaged."""
    try:
        return _parse(data, name)
    except (struct.error, ValueError, UnicodeDecodeError) as error:
        if isinstance(error, InvalidDataError):
            raise
        raise InvalidDataError(f"{name}: damaged or truncated SNO") from error


def _parse(data: bytes, name: str) -> SnoMesh:
    if data[:4] != b"SNOD":
        raise InvalidDataError(f"{name}: not an SNO file")
    major, minor, doors, spots, vertices, _triangles, surfaces = struct.unpack_from(
        "<7I", data, 4
    )
    # bounding box (6 floats), centroid offset (3), tile, 3 reserved, then a checksum
    at = 32 + 24 + 12 + 16 + (4 if (major, minor) >= (6, 2) else 0)

    frames: dict[int, np.ndarray] = {}
    for _ in range(doors):
        (door_id,) = struct.unpack_from("<I", data, at)
        values = np.frombuffer(data, "<f4", 12, at + 4).astype(float).reshape(4, 3)
        frame = np.eye(4)
        frame[:3, 3] = values[0]
        frame[:3, :3] = values[1:].T  # the stored axes are the matrix's columns
        frames[door_id] = frame
        (corners,) = struct.unpack_from("<I", data, at + 52)
        at += 56 + corners * 4
    for _ in range(spots):
        at = data.index(b"\0", at + 48) + 1

    table = np.frombuffer(data, _VERTEX, vertices, at)
    at += table.nbytes
    parts = []
    for _ in range(surfaces):
        end = data.index(b"\0", at)
        texture = data[at:end].decode("cp1252")
        first, span, corners = struct.unpack_from("<3I", data, end + 1)
        at = end + 13
        faces = np.frombuffer(data, "<u2", corners, at).reshape(-1, 3).astype(np.int64)
        at += corners * 2
        if faces.size and (faces.max() >= span or first + span > vertices):
            raise InvalidDataError(f"{name}: a triangle names a missing vertex")
        parts.append(SnoSurface(texture, faces + first))
    return SnoMesh(
        (major, minor),
        table["position"].astype(float),
        table["normal"].astype(float),
        table["color"].copy(),
        table["uv"].astype(float),
        tuple(parts),
        frames,
    )
