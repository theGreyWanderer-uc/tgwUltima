"""Numbered 3D models, the same way for every game.

A game's models come as *model sets*: the things of Ultima IX, the furniture inside
Underworld's program, the creatures of Dungeon Siege. :func:`titan._meta.list_models` says
which sets a flavor has, and opening one gives a :class:`ModelSet`. A :class:`Model` is made of
surfaces with their textures, whatever the game stores; :func:`draw_model` makes a picture of
it from any side without a graphics card.

Example::

    from titan import _meta

    flavor = _meta.list_flavors("u9")[0]
    things = _meta.list_models(flavor)[0].open()
    chest = next(entry for entry in things.entries if "chest" in entry.name)
    draw_model(things.read(chest.index), (640, 640), View(turn=45)).save("chest.png")

    export_models(things, Path("out"), [chest.index])
"""

from __future__ import annotations

__all__ = [
    "Ball",
    "Model",
    "ModelEntry",
    "ModelSet",
    "Surface",
    "View",
    "draw_model",
    "export_models",
]

import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Literal, Mapping, Optional, Union

import numpy as np
from PIL import Image

from titan._draw3d import Ball, Surface, View, ball_around, draw_surfaces
from titan._files import numbered_name
from titan._glb import write_glb
from titan.errors import InvalidDataError, TitanError

Detail = Union[str, int, float, bool]


@dataclass(frozen=True)
class Model:
    """One model, whole. Y is up, and its front looks along Z."""

    surfaces: tuple[Surface, ...]
    details: Mapping[str, Detail] = field(default_factory=dict)
    """The rest that titan knows, by the words the game's formats use."""

    @property
    def triangles(self) -> int:
        return sum(len(surface.positions) for surface in self.surfaces)

    @property
    def size(self) -> tuple[float, float, float]:
        """Its width, height and depth, in the game's own units."""
        points = [s.positions.reshape(-1, 3) for s in self.surfaces if s.positions.size]
        if not points:
            return (0.0, 0.0, 0.0)
        every = np.concatenate(points)
        width, height, depth = every.max(axis=0) - every.min(axis=0)
        return (float(width), float(height), float(depth))

    @property
    def ball(self) -> Ball:
        """What a picture of it has to hold, from whatever side."""
        return ball_around(surface.positions for surface in self.surfaces)


@dataclass(frozen=True)
class ModelEntry:
    """One model of a :class:`ModelSet`; empty slots aren't listed."""

    index: int
    """The game's own number for it."""
    name: str = ""
    note: str = ""
    """In a few words, what is worth knowing of it: that the game never shows it."""


class ModelSet:
    """Models that belong together. No file stays open."""

    def __init__(
        self, entries: Iterable[ModelEntry], read: Callable[[int], Model]
    ) -> None:
        self.entries: tuple[ModelEntry, ...] = tuple(entries)
        self._by_index = {entry.index: entry for entry in self.entries}
        self._read = read

    def __len__(self) -> int:
        return len(self.entries)

    def __contains__(self, index: object) -> bool:
        return index in self._by_index

    def entry(self, index: int) -> ModelEntry:
        """The line of the list numbered *index*; ``IndexError`` when there is none."""
        try:
            return self._by_index[index]
        except KeyError:
            raise IndexError(f"there is no model {index}") from None

    def read(self, index: int) -> Model:
        """Model *index*. ``IndexError`` when there is none, ``InvalidDataError`` for a
        damaged one."""
        self.entry(index)
        try:
            return self._read(index)
        except TitanError:
            raise
        except (IndexError, KeyError, ValueError, struct.error) as error:
            raise InvalidDataError(f"model {index} is damaged ({error})") from error


def draw_model(
    model: Model,
    size: tuple[int, int] = (512, 512),
    view: View = View(),
    *,
    samples: int = 2,
) -> Image.Image:
    """A picture of *model* from *view*, transparent around it. *samples* = 1 is quicker and
    coarser."""
    return draw_surfaces(model.surfaces, size, view, samples=samples)


def export_models(
    models: ModelSet,
    folder: Path,
    indices: Optional[Iterable[int]] = None,
    *,
    kind: Literal["glb", "png"] = "glb",
    size: int = 512,
    view: View = View(),
    report: Optional[Callable[[ModelEntry, InvalidDataError], None]] = None,
) -> list[Path]:
    """Write models *indices* (all of them for ``None``) into *folder*, a file each, called
    after its number and name (``0012_bench.glb``): for 3D programs (``"glb"``), or a picture of
    *size* pixels from *view* (``"png"``).

    A damaged model raises ``InvalidDataError``; with *report*, that gets it and the rest is
    still written. Returns the files written.
    """
    chosen = (
        models.entries
        if indices is None
        else [models.entry(index) for index in dict.fromkeys(indices)]
    )
    digits = max(4, len(str(max((e.index for e in models.entries), default=0))))
    folder.mkdir(parents=True, exist_ok=True)
    written = []
    for entry in chosen:
        try:
            model = models.read(entry.index)
        except InvalidDataError as error:
            if report is None:
                raise
            report(entry, error)
            continue
        path = folder / f"{numbered_name(entry.index, entry.name, digits)}.{kind}"
        if kind == "png":
            draw_model(model, (size, size), view).save(path)
        else:
            write_glb(model.surfaces, path, entry.name or f"model {entry.index}")
        written.append(path)
    return written
