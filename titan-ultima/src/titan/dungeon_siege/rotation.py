"""Quaternions as Dungeon Siege stores them."""

from __future__ import annotations

__all__ = ["rotation"]

from typing import Iterable

import numpy as np


def rotation(quaternion: Iterable[float]) -> np.ndarray:
    """3x3 matrix of an ``(x, y, z, w)`` quaternion, which needn't be unit length."""
    q = np.asarray(tuple(quaternion), dtype=float)
    x, y, z, w = q / (np.linalg.norm(q) or 1.0)
    return np.array(
        [
            [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
        ]
    )
