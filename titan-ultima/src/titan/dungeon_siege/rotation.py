"""Quaternions as Dungeon Siege stores them."""

from __future__ import annotations

__all__ = ["rotation", "rotations"]

from typing import Iterable

import numpy as np


def rotation(quaternion: Iterable[float]) -> np.ndarray:
    """3x3 matrix of an ``(x, y, z, w)`` quaternion, which needn't be unit length."""
    return rotations(np.asarray([tuple(quaternion)], dtype=float))[0]


def rotations(quaternions: np.ndarray) -> np.ndarray:
    """``(n, 3, 3)`` matrices of ``(n, 4)`` quaternions."""
    lengths = np.linalg.norm(quaternions, axis=1, keepdims=True)
    x, y, z, w = (quaternions / np.where(lengths > 0, lengths, 1)).T
    rows = [
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ]
    return np.moveaxis(np.array(rows), -1, 0)
