"""The 3D models an Ultima V: Lazarus install has (``titan._meta.list_models`` provider): the
ones in the tanks of Dungeon Siege and of Lazarus, sorted by the folder they are in.

A model has a name and no number, so a set numbers its own from 0, by name. What the game calls
a thing comes from the templates that look like it, Lazarus's before Dungeon Siege's. A piece of ground can wear several sets of
textures, of which the first by name is shown.
"""

from __future__ import annotations

__all__ = ["SiegeLooks", "SiegeModels", "list_models", "siege_tanks"]

import re
from functools import lru_cache, partial
from pathlib import Path
from typing import Iterable, Mapping, Optional

import numpy as np
from PIL import Image

from titan._archive_list import install_of
from titan._meta import Flavor, ModelSetInfo
from titan._model_list import model_set, shown_mode
from titan._picture_list import listed_names
from titan.dungeon_siege.asp import AspMesh, parse_asp
from titan.dungeon_siege.objects import TemplateSet
from titan.dungeon_siege.scene_glb import TextureLibrary
from titan.dungeon_siege.sno import SnoMesh, parse_sno
from titan.dungeon_siege.tank import TankSet
from titan.models import Model, ModelEntry, ModelSet, Surface
from titan.u5laz.lazarus import own_tanks

_MESHES = "art/meshes/"
_GROUND = "art/terrain/"
_MOD_FOLDERS = ("uvl", "u6p")
"""Folders of the mod's makers, which repeat the game's below them."""
FOLDERS = {
    "creatures": ("characters",),
    "weapons": ("weapons", "armor"),
    "things": ("items", "sfx", "gui", ""),
}
"""The folders whose models are in a set."""
_TITLES = {
    "creatures": "People & creatures",
    "weapons": "Weapons and armour",
    "things": "Things",
}
_WORN = re.compile(r"_(hlmt|gntl|boot)_")
"""Models of armour on the heads, hands and feet of those who wear it, which lie among the
characters."""
_UNNAMED = ("[", "need_name")
"""How names start that nobody was to see."""
_TANKS = (
    "logic",
    "objects",
    "terrain",
    "britannia_art",
    "britannia_logic",
    "lazarus_art",
    "lazarus_logic",
)
_ANY_SET = "_xxx_"
"""In the name of a texture, what a piece of ground's set of textures goes in place of."""


def _stem(path: str) -> str:
    return path.rsplit("/", 1)[-1][:-4]


def _folder(path: str) -> str:
    """The folder below :data:`_MESHES` a model is in, without the mod makers' own."""
    parts = path.removeprefix(_MESHES).split("/")[:-1]
    if parts and parts[0] in _MOD_FOLDERS:
        del parts[0]
    if parts[:1] == ["characters"] and _WORN.search(_stem(path)):
        return "armor"
    return parts[0] if parts else ""


class SiegeLooks:
    """The textures of models: makes surfaces of a mesh, posed or not."""

    def __init__(self, files: TankSet) -> None:
        self._library = TextureLibrary(files)
        self._ground: dict[str, list[str]] = {}
        self._drawn = lru_cache(maxsize=256)(self._read)

    def _read(self, name: str) -> Optional[Image.Image]:
        return self._library.image(name.lower())

    def __contains__(self, name: str) -> bool:
        return name.lower() in self._library

    def surfaces(
        self,
        mesh: AspMesh,
        instead: Mapping[int, str] = {},
        positions: Optional[np.ndarray] = None,
        normals: Optional[np.ndarray] = None,
    ) -> tuple[Surface, ...]:
        """*mesh*, a surface for each of its textures. A texture of *instead* goes in place
        of the mesh's own, and *positions* and *normals* where it is posed."""
        positions = mesh.positions if positions is None else positions
        normals = mesh.normals if normals is None else normals
        found = []
        for surface in mesh.surfaces:
            own = mesh.textures[surface.texture : surface.texture + 1]
            name = instead.get(surface.texture) or "".join(own)
            image = self._drawn(name)
            found.append(
                Surface(
                    positions[surface.faces],
                    _from_top(mesh.uvs[surface.faces]),
                    normals[surface.faces],
                    image=image,
                    mode=shown_mode(image),
                )
            )
        return tuple(found)

    def ground_textures(self, name: str) -> list[str]:
        """The textures *name* of a piece of ground can stand for."""
        name = name.lower()
        if _ANY_SET not in name:
            return [name]
        if name not in self._ground:
            before, after = map(re.escape, name.split(_ANY_SET, 1))
            fits = re.compile(f"{before}_[a-z0-9]+_{after}").fullmatch
            self._ground[name] = sorted(filter(fits, self._library))
        return self._ground[name]

    def ground(self, mesh: SnoMesh) -> tuple[Surface, ...]:
        """A piece of ground, a surface for each of its textures."""
        found = []
        for surface in mesh.surfaces:
            names = self.ground_textures(surface.texture)
            image = self._drawn(names[0]) if names else None
            holes = image is not None and self._library.uses_alpha(names[0])
            if image is not None and not holes:
                image = image.convert("RGB")  # its alpha means nothing
            found.append(
                Surface(
                    mesh.positions[surface.faces],
                    _from_top(mesh.uvs[surface.faces]),
                    mesh.normals[surface.faces],
                    image=image,
                    mode="cutout" if holes else "solid",
                )
            )
        return tuple(found)


def _from_top(uvs: np.ndarray) -> np.ndarray:
    """Texture positions as :class:`Surface` counts them; the game's count from the bottom."""
    return np.stack([uvs[..., 0], 1 - uvs[..., 1]], axis=-1)


class SiegeModels:
    """The models in an install's tanks, with what the game calls the things that look like
    them. No tank stays open."""

    def __init__(self, tanks: Mapping[str, Path]) -> None:
        with TankSet(tanks.values()) as files:
            self.files = files
            self.templates = TemplateSet(files)
            self.looks = SiegeLooks(files)
        self._own = own_tanks(tanks)
        self.users: dict[str, list[str]] = {}
        """Model -> the templates that look like it, Lazarus's first."""
        for template in sorted(
            self.templates, key=lambda name: not self.is_own(self.templates.file(name))
        ):
            model = self.templates.get(template).get("aspect:model", "").lower()
            self.users.setdefault(model, []).append(template)

    def paths(self, folders: Iterable[str]) -> list[str]:
        """The models in some *folders*, by name."""
        return sorted(
            (
                path
                for path in self.files
                if path.startswith(_MESHES)
                and path.endswith(".asp")
                and _folder(path) in folders
            ),
            key=lambda path: (_stem(path), path),
        )

    def called(self, path: str) -> str:
        """``"Dog (m_c_na_dg_pos_1)"``, or only the model's own name."""
        names = (
            self.templates.get(template).get("common:screen_name", "").strip()
            for template in self.users.get(_stem(path), ())
        )
        screen = listed_names(name for name in names if not name.startswith(_UNNAMED))
        return f"{screen} ({_stem(path)})" if screen else _stem(path)

    def is_own(self, path: str) -> bool:
        """Whether the file at *path* is Lazarus's, and not Dungeon Siege's."""
        tank = self.files.owner(path)
        return tank is not None and tank.path in self._own

    def note(self, path: str) -> str:
        return "From Lazarus" if self.is_own(path) else ""

    def textures(self, path: str, mesh: AspMesh) -> dict[int, str]:
        """What goes in place of textures the model names but no tank has: those of the
        first template that looks like it."""
        missing = [n for n, name in enumerate(mesh.textures) if name not in self.looks]
        for template in self.users.get(_stem(path), ()) if missing else ():
            values = self.templates.get(template)
            found = {n: values.get(f"aspect:textures:{n}", "") for n in missing}
            if any(found.values()):
                return found
        return {}

    def read(self, path: str) -> Model:
        mesh = parse_asp(self.files.read(path), _stem(path))
        surfaces = self.looks.surfaces(mesh, self.textures(path, mesh))
        details = {
            "triangles": sum(len(surface.positions) for surface in surfaces),
            "bones": len(mesh.bones),
            "textures": ", ".join(mesh.textures) or "none",
            "file": path,
        }
        return Model(surfaces, details)

    def ground(self, path: str) -> Model:
        mesh = parse_sno(self.files.read(path), _stem(path))
        surfaces = self.looks.ground(mesh)
        textures = dict.fromkeys(surface.texture.lower() for surface in mesh.surfaces)
        details = {
            "triangles": sum(len(surface.positions) for surface in surfaces),
            "doors": len(mesh.doors),
            "textures": ", ".join(textures) or "none",
            "file": path,
        }
        return Model(surfaces, details)


def siege_tanks(flavor: Flavor, config: dict) -> dict[str, Path]:
    """The tanks an install has, the game's before the mod's."""
    install = install_of(flavor, config)
    return {
        name: install.resources[name]
        for name in _TANKS
        if install and name in install.resources and install.resources[name].is_file()
    }


def list_models(flavor: Flavor, config: dict) -> list[ModelSetInfo]:
    tanks = siege_tanks(flavor, config)

    def things(folders: tuple[str, ...]) -> ModelSet:
        models = SiegeModels(tanks)
        paths = models.paths(folders)
        return ModelSet(
            (
                ModelEntry(n, models.called(p), models.note(p))
                for n, p in enumerate(paths)
            ),
            lambda number: models.read(paths[number]),
        )

    def ground() -> ModelSet:
        models = SiegeModels(tanks)
        paths = sorted(
            (p for p in models.files if p.startswith(_GROUND) and p.endswith(".sno")),
            key=lambda path: (_stem(path), path),
        )
        return ModelSet(
            (
                ModelEntry(n, _stem(path), models.note(path))
                for n, path in enumerate(paths)
            ),
            lambda number: models.ground(paths[number]),
        )

    found = []
    if "objects" in tanks:
        note = "And Lazarus's own" if own_tanks(tanks) else ""
        found = [
            model_set(
                key, _TITLES[key], tanks["objects"], partial(things, folders), note
            )
            for key, folders in FOLDERS.items()
        ]
    if "terrain" in tanks:
        found.append(
            model_set(
                "ground", "Pieces of ground", tanks["terrain"], ground, noun="piece"
            )
        )
    return found
