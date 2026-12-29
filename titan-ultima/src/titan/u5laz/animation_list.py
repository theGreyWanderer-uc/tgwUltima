"""What moves in an Ultima V: Lazarus install (``titan._meta.list_animations`` provider): the
models of the 3D models page (``model_list``) with the animations Dungeon Siege gives them.

A template says what a thing does: its *chores*, like ``chore_walk``, each with the names of
some PRS files. For people and creatures there is a file for each *stance*, by what they hold.
"""

from __future__ import annotations

__all__ = ["list_animations"]

import re
from dataclasses import dataclass
from functools import lru_cache, partial
from typing import Iterator, Mapping

from titan._animation_list import animation_set, said
from titan._draw3d import Surface
from titan._meta import AnimationSetInfo, Flavor
from titan.animations import Animation, AnimationSet, Figure, Move
from titan.dungeon_siege.asp import AspMesh, bone_names, parse_asp
from titan.dungeon_siege.prs import moved_bones, parse_prs
from titan.dungeon_siege.skin import bend, paired
from titan.u5laz.model_list import FOLDERS, SiegeModels, siege_tanks

_STANCES = (
    "",
    "one-handed weapon",
    "one-handed weapon and shield",
    "two-handed weapon",
    "two-handed sword",
    "staff",
    "bow",
    "crossbow",
    "shield",
)
_CHORES = "body:chore_dictionary:"
_WORDS = {"rl": "run"}
"""Files of ``chore_walk`` for something else."""
_NO_STANCE = ("", "ignore")
_STEP = 50
"""Milliseconds a picture is shown. The files have moments, not pictures."""


@dataclass(frozen=True)
class _Act:
    """A PRS file, and when a thing uses it."""

    file: str
    name: str


def _name(chore: str, key: str, code: str, stance: str = "") -> str:
    """``chore_attack``, ``"at-03"``, ``"6"`` -> ``"attack 3, bow"``."""
    if chore == "chore_misc":
        return said(key)
    kind, number = re.fullmatch(r"(.*?)[-_]?0*(\d*)", code, re.DOTALL).groups()
    word = _WORDS.get(kind, said(chore.removeprefix("chore_")))
    place = int(stance) if stance.isdigit() else 0
    holding = _STANCES[place] if place < len(_STANCES) else f"stance {stance}"
    counted = f"{word} {number}" if number and stance else word
    return f"{counted}, {holding}" if holding else counted


def _acts(values: Mapping[str, str], files: Mapping[str, str]) -> Iterator[_Act]:
    """What a template says its things do, of the PRS *files* there are."""
    prefix = values.get(f"{_CHORES}chore_prefix", "").strip().lower()
    for entry, file in values.items():
        if not entry.startswith(_CHORES) or ":anim_files:" not in entry:
            continue
        chore, _, key = entry.removeprefix(_CHORES).split(":", 2)
        code = file.strip().lower()
        stances = values.get(f"{_CHORES}{chore}:chore_stances", "").strip().lower()
        if stances in _NO_STANCE:
            for path in (code, f"{prefix}_{code}"):
                if path in files:
                    yield _Act(path, _name(chore, key, code))
            continue
        for stance in map(str.strip, stances.split(",")):
            path = f"{prefix}{stance}_{code}"
            if path in files:
                yield _Act(path, _name(chore, key, code, stance))


def list_animations(flavor: Flavor, config: dict) -> list[AnimationSetInfo]:
    tanks = siege_tanks(flavor, config)
    if "objects" not in tanks:
        return []

    def load(folders: tuple[str, ...]) -> AnimationSet:
        models = SiegeModels(tanks)
        files = {
            path.rsplit("/", 1)[-1][:-4].lower(): path
            for path in models.files
            if path.endswith(".prs")
        }
        paths = models.paths(folders)
        figures, acts = [], {}

        @lru_cache(maxsize=None)
        def moved(file: str) -> tuple[str, ...]:
            return moved_bones(models.files.read(files[file]), file)

        for number, path in enumerate(paths):
            found: dict[str, _Act] = {}
            for template in models.users.get(_stem(path), ()):
                for act in _acts(models.templates.get(template), files):
                    found.setdefault(act.file, act)
            if found:
                own_bones = bone_names(models.files.read(path), path)
                for file in list(found):
                    if len(paired(own_bones, moved(file))) < len(moved(file)) / 2:
                        del found[file]  # an altar has a template made for people
            if not found:
                continue
            own = acts[number] = tuple(found.values())
            moves = (Move(n, act.name, note=act.file) for n, act in enumerate(own))
            figures.append(
                Figure(number, models.called(path), tuple(moves), models.note(path))
            )

        @lru_cache(maxsize=4)
        def standing(number: int) -> tuple[AspMesh, dict[int, str]]:
            path = paths[number]
            mesh = parse_asp(models.files.read(path), _stem(path))
            return mesh, models.textures(path, mesh)

        def read(index: int, move: int, _facing: str) -> Animation:
            mesh, instead = standing(index)
            act = acts[index][move]
            motion = parse_prs(models.files.read(files[act.file]), act.file)
            length = max(1, round(motion.seconds * 1000 / _STEP))
            shape = bend(mesh, motion, [step / length for step in range(length)])

            @lru_cache(maxsize=1)
            def pose(step: int) -> tuple[Surface, ...]:
                return models.looks.surfaces(mesh, instead, *shape(step))

            return Animation(
                [_STEP] * length,
                pose=pose,
                details={
                    "seconds": round(motion.seconds, 3),
                    "marks": ", ".join(
                        f"{word} at {moment * motion.seconds:.2f} s"
                        for moment, word in motion.marks
                        if word
                    )
                    or "none",
                    "bones": len(motion.tracks),
                    "file": files[act.file],
                },
            )

        return AnimationSet(figures, read)

    return [
        animation_set(
            key, title, tanks["objects"], partial(load, FOLDERS[key]), solid=True
        )
        for key, title in (("creatures", "People & creatures"), ("things", "Things"))
    ]


def _stem(path: str) -> str:
    return path.rsplit("/", 1)[-1][:-4]
