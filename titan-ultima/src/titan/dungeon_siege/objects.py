"""Objects placed on a Dungeon Siege map: trees, props, doors, items on the ground.

A region's ``objects/*.gas`` files name a *template*, the terrain node the object
stands on, and its place there. The template (``world/contentdb/templates``) gives
the model, its textures and size, and can inherit any of them from another.
"""

from __future__ import annotations

__all__ = [
    "SCENERY_FILES",
    "PlacedObject",
    "TemplateSet",
    "is_thing_model",
    "read_objects",
]

import re
from dataclasses import dataclass
from typing import Iterable, Iterator, Optional

import numpy as np

from titan.dungeon_siege.gas import GasSection, parse_gas
from titan.dungeon_siege.rotation import rotation
from titan.dungeon_siege.tank import TankSet

SCENERY_FILES = (
    "non_interactive",
    "interactive",
    "container",
    "inventory",
    "special",
    "generator",
    "actor",
)
"""Object files with things that stand still. ``actor`` is mostly people and monsters, but
Lazarus has its chests there. The other files are triggers, effects and commands, which have
nothing to show."""
_THING_MODEL = re.compile(r"m_(?:[a-z]+_)?i_")


def is_thing_model(model: str) -> bool:
    """Whether the model is of a thing (``m_i_glb_chest-03``, ``m_uvl_i_hatch``), not of a
    person, an animal or a monster (``m_c_gah_fg_pos_1``)."""
    return _THING_MODEL.match(model.lower()) is not None


@dataclass(frozen=True)
class PlacedObject:
    """One object with a model the game shows."""

    guid: int
    template: str
    node: int
    """The terrain node it stands on."""
    model: str
    """ASP name without folder or extension."""
    textures: tuple[tuple[int, str], ...]
    """Textures that replace the model's own, by index."""
    matrix: np.ndarray
    """4x4: from upright model coordinates to the node's."""


class TemplateSet:
    """Every template in the tanks, with inheritance worked out on request."""

    def __init__(self, files: TankSet) -> None:
        self._own: dict[str, dict[str, str]] = {}
        self._full: dict[str, dict[str, str]] = {}
        self._inventories: dict[str, GasSection] = {}
        self._files: dict[str, str] = {}
        for path in files:
            if path.startswith("world/contentdb/templates/") and path.endswith(".gas"):
                for item in parse_gas(files.read(path)).sections(type="template"):
                    self._own[item.name.lower()] = item.flatten()
                    self._files[item.name.lower()] = path
                    inventory = item.section("inventory")
                    if inventory is not None:
                        self._inventories[item.name.lower()] = inventory

    def __contains__(self, name: str) -> bool:
        return name.lower() in self._own

    def __iter__(self) -> Iterator[str]:
        """Every template's name, in lower case."""
        return iter(self._own)

    def get(self, name: str) -> dict[str, str]:
        """The template's values by path (``"aspect:model"``), inherited ones
        included; empty when there is no such template."""
        name = name.lower()
        if name not in self._full:
            values: dict[str, str] = {}
            for part in reversed(self._chain(name)):
                values.update(self._own[part])
            self._full[name] = values
        return self._full[name]

    def own(self, name: str) -> dict[str, str]:
        """The values the template gives itself, without those it inherits."""
        return self._own.get(name.lower(), {})

    def file(self, name: str) -> str:
        """The file in the tanks that has the template."""
        return self._files[name.lower()]

    def inventory(self, name: str, part: str) -> Optional[GasSection]:
        """The ``[inventory] { [part] }`` of the template, or of the nearest one it is made
        from that has one. Several things may go by one key there (``il_main``), of
        which :meth:`get` only has the last."""
        for template in self._chain(name.lower()):
            section = self._inventories.get(template)
            found = section.section(part) if section else None
            if found is not None:
                return found
        return None

    def _chain(self, name: str) -> list[str]:
        """The template and those it is made from, itself first."""
        chain: list[str] = []
        while name in self._own and name not in chain:
            chain.append(name)
            name = self._own[name].get("specializes", "").lower()
        return chain


def read_objects(
    files: TankSet,
    folder: str,
    templates: TemplateSet,
    kinds: Iterable[str] = SCENERY_FILES,
) -> list[PlacedObject]:
    """The objects the game shows from the region whose files are in *folder*."""
    found = []
    for kind in kinds:
        path = f"{folder.rstrip('/')}/objects/{kind}.gas"
        if path not in files:
            continue
        for item in parse_gas(files.read(path)).children:
            values = {**templates.get(item.type), **item.flatten()}
            placed = _placed(item.name, item.type.lower(), values)
            if placed is not None and (kind != "actor" or is_thing_model(placed.model)):
                found.append(placed)
    return found


def _placed(name: str, template: str, values: dict[str, str]) -> Optional[PlacedObject]:
    model = values.get("aspect:model", "").lower()
    if (
        model in ("", "<none>")
        or values.get("aspect:force_no_render", "").lower() == "true"
        or values.get("aspect:is_visible", "").lower() == "false"
    ):
        return None
    try:
        x, y, z, node = values["placement:position"].split(",")
        matrix = np.eye(4)
        turn = [
            float(v) for v in values.get("placement:orientation", "0,0,0,1").split(",")
        ]
        size = float(values.get("aspect:scale_base") or 1)
        size *= float(values.get("aspect:scale_multiplier") or 1)
        matrix[:3, :3] = rotation(turn) * size
        matrix[:3, 3] = float(x), float(y), float(z)
        guid, on = int(name, 0), int(node, 0)
    except (KeyError, ValueError):
        return None  # no place, or one the game couldn't read either
    textures = []
    for key, value in values.items():
        start, _, index = key.rpartition(":")
        if start == "aspect:textures" and index.isdigit() and value:
            textures.append((int(index), value.lower()))
    return PlacedObject(guid, template, on, model, tuple(sorted(textures)), matrix)
