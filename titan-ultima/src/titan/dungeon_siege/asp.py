"""Read ASP files: the models of everything placed on the terrain.

An ASP is a run of tagged chunks and one or more sub-meshes. Each sub-mesh has its
vertices (``BVTX``), *corners* that give a vertex a normal and texture position (``BCRN``, or
``WCRN`` alone in version 4 files), and triangles between corners (``BTRI``), split among the
model's textures (``BSMM``). ``BONH`` says which bone hangs on which, ``RPOS`` has their rest pose, and
``WCRN`` how much each corner follows up to four of them (``skin`` bends a model).

A model that bends has its vertices upright already. A rigid one has them relative to
its first bone (as a rule Z up, as in 3D Studio Max), whose rest pose stands it up.
"""

from __future__ import annotations

__all__ = ["AspBone", "AspMesh", "AspSurface", "bone_names", "parse_asp"]

import re
import struct
from dataclasses import dataclass, field

import numpy as np

from titan.dungeon_siege.rotation import rotation
from titan.errors import InvalidDataError

_TAG = re.compile(
    rb"(?:BMSH|BONH|BSUB|BSMM|BVTX|BCRN|WCRN|BVMP|BTRI|STCH|RPOS|BVWL|BEND)"
    rb"[\x00-\x09][\x00-\x09]\0\0"
)
_CORNER = np.dtype(
    [
        ("vertex", "<u4"),
        ("normal", "<f4", 3),
        ("color", "u1", 4),
        ("unused", "<u4"),
        ("uv", "<f4", 2),
    ]
)
_SKINNED = np.dtype(
    [
        ("position", "<f4", 3),
        ("weights", "<f4", 4),
        ("bones", "u1", 4),
        ("normal", "<f4", 3),
        ("color", "u1", 4),
        ("uv", "<f4", 2),
    ]
)


@dataclass(frozen=True)
class AspSurface:
    """The triangles drawn with one texture."""

    texture: int
    """Index into :attr:`AspMesh.textures`."""
    faces: np.ndarray
    """``(n, 3)`` indices into the mesh's vertices."""


@dataclass(frozen=True)
class AspBone:
    """A bone in the rest pose; the ones before it are those it can hang on."""

    name: str
    parent: int
    """The bone it hangs on; the first bone has itself."""
    rest: np.ndarray
    """4x4: its turn and place, relative to its parent."""
    undo: np.ndarray
    """4x4: takes a corner out of the rest pose, to where the bone starts."""


@dataclass(frozen=True)
class AspMesh:
    version: tuple[int, int]
    textures: tuple[str, ...]
    """Texture names without extension; a template can replace them by index."""
    bones: tuple[str, ...]
    positions: np.ndarray
    """Upright (Y up), in the rest pose."""
    normals: np.ndarray
    uvs: np.ndarray
    """V counts up from the texture's bottom, as in an SNO (the file counts down)."""
    surfaces: tuple[AspSurface, ...]
    skeleton: tuple[AspBone, ...] = ()
    """The :attr:`bones` with their rest pose; none when the file has no such pose."""
    held_by: np.ndarray = field(default_factory=lambda: np.zeros((0, 4), np.int64))
    """``(n, 4)``: the bones each vertex follows."""
    weights: np.ndarray = field(default_factory=lambda: np.zeros((0, 4)))
    """``(n, 4)``: how much it follows each."""


def parse_asp(data: bytes, name: str = "ASP") -> AspMesh:
    """Parse one ``.asp`` file; :class:`~titan.errors.InvalidDataError` if damaged."""
    try:
        return _parse(data, name)
    except (struct.error, ValueError, IndexError) as error:
        if isinstance(error, InvalidDataError):
            raise
        raise InvalidDataError(f"{name}: damaged or truncated ASP") from error


def _names(data: bytes, name: str) -> tuple[list[str], int, int, int]:
    """The names in a file, how many of them are textures' and then bones', and where they
    end."""
    if data[:4] != b"BMSH":
        raise InvalidDataError(f"{name}: not an ASP file")
    text_size, bone_count, texture_count = struct.unpack_from("<3I", data, 8)
    at = 8 + 24 + text_size
    if at > len(data):
        raise InvalidDataError(f"{name}: damaged or truncated ASP")
    names = [
        part.decode("cp1252")
        for part in data[8 + 24 : at].split(b"\0")
        if part  # names are padded to four bytes with zeros
    ]
    return names, texture_count, bone_count, at


def bone_names(data: bytes, name: str = "ASP") -> tuple[str, ...]:
    """The bones of the model in *data*, without reading the rest of it."""
    try:
        names, textures, bones, _ = _names(data, name)
    except struct.error as error:
        raise InvalidDataError(f"{name}: damaged or truncated ASP") from error
    return tuple(names[textures : textures + bones])


def _parse(data: bytes, name: str) -> AspMesh:
    names, texture_count, bone_count, at = _names(data, name)

    vertices = np.zeros((0, 3))
    corners: list[tuple[np.ndarray, np.ndarray, np.ndarray]] = []
    followed: list[tuple[np.ndarray, np.ndarray]] = []
    parents = (0,) * bone_count
    poses = np.zeros((0, 2, 7))
    surfaces = []
    corner_base = corner_count = 0
    bent: set[int] = set()  # bones past the first that move some vertex
    root = np.eye(4)
    plain = False  # the sub-mesh has a BCRN, which its WCRN only repeats
    parts: list[tuple[int, int]] = []
    # Chunks have no size, so one that isn't read is skipped by finding the next tag.
    while match := _TAG.search(data, at):
        tag, at = match[0][:4], match.end()
        version = (match[0][4], match[0][5])
        if tag == b"BEND":
            break
        if tag == b"BSMM":  # (texture, triangles) for each part of the next BTRI
            (count,) = struct.unpack_from("<I", data, at)
            parts = list(struct.iter_unpack("<2I", data[at + 4 : at + 4 + count * 8]))
            at += 4 + count * 8
        elif tag == b"BVTX":
            (count,) = struct.unpack_from("<I", data, at)
            vertices = np.frombuffer(data, "<f4", count * 3, at + 4).reshape(-1, 3)
            plain = False
            at += 4 + count * 12
        elif tag == b"BCRN" or tag == b"WCRN":
            (count,) = struct.unpack_from("<I", data, at)
            kind = _CORNER if tag == b"BCRN" else _SKINNED
            table = np.frombuffer(data, kind, count, at + 4)
            at += 4 + table.nbytes
            if tag == b"WCRN":
                first = 0 if version[0] >= 4 else 1  # older files count from 1
                used = table["weights"] > 0
                bent.update((table["bones"][used] - first).tolist())
                held = np.where(used, table["bones"].astype(np.int64) - first, 0)
            if tag == b"BCRN":
                plain = True
                points = vertices[table["vertex"]]
            elif plain:
                if len(table) == len(followed[-1][0]):
                    followed[-1] = held, table["weights"]
                continue
            else:
                points = table["position"]
            corners.append((points, table["normal"], table["uv"]))
            if tag == b"WCRN":
                followed.append((held, table["weights"]))
            else:  # it follows the first bone, unless a WCRN says otherwise
                first_only = np.zeros((count, 4))
                first_only[:, 0] = 1
                followed.append((np.zeros((count, 4), np.int64), first_only))
            corner_base, corner_count = corner_count, corner_count + count
        elif tag == b"BTRI":
            (count,) = struct.unpack_from("<I", data, at)
            at += 4
            parts = parts or [(0, count)]
            # Each part's corners count from its own start.
            words = 0 if version < (2, 2) else 1 if version == (2, 2) else 2
            header = struct.unpack_from(f"<{len(parts) * words}I", data, at)
            starts = header[::words] if words else (0,) * len(parts)
            at += len(parts) * words * 4
            faces = np.frombuffer(data, "<u4", count * 3, at).reshape(-1, 3)
            at += faces.nbytes
            if sum(size for _, size in parts) != count:
                raise InvalidDataError(f"{name}: triangle counts disagree")
            first = 0
            for (texture, size), start in zip(parts, starts):
                part = faces[first : first + size].astype(np.int64)
                first += size
                if size:
                    surfaces.append(AspSurface(texture, part + start + corner_base))
            parts = []

        elif tag == b"BONH":  # (bone, parent, where its name is)
            table = np.frombuffer(data, "<u4", bone_count * 3, at).reshape(-1, 3)
            parents = tuple(table[:, 1].tolist())
            at += table.nbytes
        elif tag == b"RPOS" and bone_count:
            # Two poses for each bone. The second is the rest, relative to its parent; the
            # first undoes it, with all the bones it hangs on.
            poses = np.frombuffer(data, "<f4", bone_count * 14, at + 4)
            poses = poses.reshape(-1, 2, 7).astype(float)
            root = _place(poses[0, 1])

    if not surfaces:
        raise InvalidDataError(f"{name}: the model has no triangles")
    positions, normals, uvs = (
        np.concatenate(parts).astype(float) for parts in zip(*corners)
    )
    if max(int(surface.faces.max()) for surface in surfaces) >= len(positions):
        raise InvalidDataError(f"{name}: a triangle names a missing corner")
    bones = tuple(names[texture_count : texture_count + bone_count])
    if _is_rigid(bones, bent):
        positions = positions @ root[:3, :3].T + root[:3, 3]
        normals = normals @ root[:3, :3].T
    uvs[:, 1] = 1 - uvs[:, 1]
    held_by, weights = (np.concatenate(parts) for parts in zip(*followed))
    if held_by.size and held_by.max() >= max(bone_count, 1):
        raise InvalidDataError(f"{name}: a corner follows a missing bone")
    return AspMesh(
        (data[4], data[5]),
        tuple(names[:texture_count]),
        bones,
        positions,
        normals,
        uvs,
        tuple(surfaces),
        tuple(
            AspBone(bone, parent, _place(rest), _place(undo))
            for bone, parent, (undo, rest) in zip(bones, parents, poses)
        ),
        held_by,
        weights.astype(float),
    )


def _place(pose: np.ndarray) -> np.ndarray:
    """The 4x4 matrix of a quaternion and a position."""
    place = np.eye(4)
    place[:3, :3] = rotation(pose[:4])
    place[:3, 3] = pose[4:]
    return place


def _is_rigid(bones: tuple[str, ...], bent: set[int]) -> bool:
    """The whole model hangs on its first bone, and any others are only places to
    attach something (``AP_light``) or to hold an item by (``GRIP``)."""
    if not bones or bent - {0}:
        return False
    return bones[0].upper() == "GRIP" or all(
        bone.upper().startswith("AP_") for bone in bones[1:]
    )
