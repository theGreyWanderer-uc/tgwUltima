"""What the games' lists of 3D models share.

Each game's ``model_list`` module (a ``titan._meta.list_models`` provider) says which model
sets an install has and how to open them; :func:`model_set` describes one.
"""

from __future__ import annotations

__all__ = ["gathered", "model_set", "shown_mode", "y_up"]

from pathlib import Path
from typing import Callable, Hashable, Iterable, Optional, TypeVar

import numpy as np
from PIL import Image

from titan._draw3d import Mode
from titan._meta import ModelSetInfo
from titan.models import ModelSet

Key = TypeVar("Key", bound=Hashable)


def model_set(
    key: str,
    title: str,
    path: Path,
    load: Callable[[], ModelSet],
    *notes: str,
    noun: str = "model",
) -> ModelSetInfo:
    """The set *key*, which *load* reads from *path*."""
    return ModelSetInfo(
        key,
        title,
        path,
        load,
        noun=noun,
        args={"model_set": key, "numbers": ""},
        notes=(path.name, *filter(None, notes)),
    )


def y_up(points: np.ndarray) -> np.ndarray:
    """*points* of a game whose Z is up and whose models look along -Y, as
    :class:`titan.models.Model` wants them: Y up, looking along Z."""
    return np.stack([points[..., 0], points[..., 2], -points[..., 1]], axis=-1)


def gathered(keys: Iterable[Key]) -> dict[Key, np.ndarray]:
    """Where each of *keys* comes up, in the order they first do: the triangles that share
    a texture."""
    found: dict[Key, list[int]] = {}
    for at, key in enumerate(keys):
        found.setdefault(key, []).append(at)
    return {key: np.array(places) for key, places in found.items()}


def shown_mode(image: Optional[Image.Image]) -> Mode:
    """How to draw a texture by what its transparency is like: none, holes, or glass."""
    if image is None or "A" not in image.getbands():
        return "solid"
    alpha = np.asarray(image.getchannel("A"))
    if alpha.min() > 247:
        return "solid"
    return "blend" if np.mean((alpha > 32) & (alpha < 224)) > 0.5 else "cutout"
