"""Move the bones of an ASP model as a PRS file says, and the model with them."""

from __future__ import annotations

__all__ = ["bend", "paired"]

from typing import Callable, Sequence

import numpy as np

from titan.dungeon_siege.asp import AspMesh
from titan.dungeon_siege.prs import PrsMotion


def paired(own: Sequence[str], moved: Sequence[str]) -> dict[int, int]:
    """Which bone of a model, by its place in *own*, each of the bones a motion moves is. They
    have the same names; or none has and there are as many, like the one bone of a door."""
    places = {bone.lower(): number for number, bone in enumerate(moved)}
    found = {
        number: places[bone.lower()]
        for number, bone in enumerate(own)
        if bone.lower() in places
    }
    if not found and len(own) == len(moved):
        return {number: number for number in range(len(own))}
    return found


def bend(
    mesh: AspMesh, motion: PrsMotion, moments: Sequence[float]
) -> Callable[[int], tuple[np.ndarray, np.ndarray]]:
    """*mesh* at each of *moments* of *motion* (0 to 1). What this returns gives the positions
    and normals of the mesh's vertices at the moment with a number.

    A bone that *motion* doesn't mention keeps its place on the one it hangs on.
    """
    if not mesh.skeleton:
        return lambda number: (mesh.positions, mesh.normals)
    times = np.asarray(moments, dtype=float)
    pairs = paired(mesh.bones, [track.bone for track in motion.tracks])
    placed: list[np.ndarray] = []
    for number, bone in enumerate(mesh.skeleton):
        place = np.broadcast_to(bone.rest, (len(times), 4, 4))
        if number in pairs:
            place = motion.tracks[pairs[number]].at(times)
        if bone.parent < number:
            place = placed[bone.parent] @ place
        placed.append(place)
    moved = np.stack(
        [place @ bone.undo for place, bone in zip(placed, mesh.skeleton)], axis=1
    )

    whole = mesh.weights.sum(axis=1, keepdims=True)
    weights = mesh.weights / np.where(whole > 0, whole, 1)

    def at(number: int) -> tuple[np.ndarray, np.ndarray]:
        places = (moved[number][mesh.held_by] * weights[..., None, None]).sum(1)
        turns = places[:, :3, :3]
        positions = np.einsum("nij,nj->ni", turns, mesh.positions) + places[:, :3, 3]
        normals = np.einsum("nij,nj->ni", turns, mesh.normals)
        lengths = np.linalg.norm(normals, axis=1, keepdims=True)
        return positions, normals / np.where(lengths > 0, lengths, 1)

    return at
