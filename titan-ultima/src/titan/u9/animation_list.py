"""What moves in an Ultima IX install (``titan._meta.list_animations`` provider): the models of
``sappear.flx`` that clips of ``anim.flx`` fit, and the films in ``Movies``.

The program says which clips are whose, by class (``titan.u9.class_moves``), and ``NPC.FLX`` has the
classes of those who look like a model. For other models it's a guess: a clip moves parts by
their IDs, which are those of the models' limbs, and its source file is named after what it was
made for, so a figure gets the clips that move most of its limbs. All people share one skeleton,
and thus the clips for it.
"""

from __future__ import annotations

__all__ = ["list_animations"]

from functools import lru_cache
from pathlib import Path
from typing import Callable, Iterable, Mapping, Optional, Sequence

from titan._animation_list import animation_set, said
from titan._archive_list import child, files, install_of
from titan._draw3d import Surface
from titan._meta import AnimationSetInfo, Flavor
from titan._palettes import palette_file
from titan._picture_list import listed_names
from titan._video import film_set
from titan.animations import Animation, AnimationSet, Figure, Move
from titan.errors import TitanError
from titan.u9.animation import U9Animation, read_clip_head
from titan.u9.animation_labels import (
    U9AnimationSourceHints,
    parse_animation_source_hints,
)
from titan.u9.animation_model_report import name_matches_actor
from titan.u9.animation_pose import pose_model
from titan.u9.class_moves import clip_families, clip_uses
from titan.u9.flx_archive import U9FlxFile
from titan.u9.model import U9Model, material_texture_ids, stored_limb_ids
from titan.u9.model_list import ModelLooks, living_models
from titan.u9.model_naming import names_for_model
from titan.u9.npc import U9Npc, U9Npcs
from titan.u9.picture_list import Textures, stored_textures
from titan.u9.typename import U9TypeNames
from titan.u9.types_dat import U9TypesDat

_PEOPLE = "humanoid"
"""The family of the clips for everything with the skeleton of a person."""
_ACTORS = {"leggy": "zombie legs", "torsoid": "zombie torso"}
"""What clips were made for whose files have a name of their own for it."""
_MOVED = 0.9
"""How much of a clip's parts a model must have."""
_NAMED, _UNNAMED, _OTHERS = 0.5, 0.6, 0.8
"""How much of a model's limbs a clip must move: when it's named after the model, when it's
named after none, and when it's named after another and none is after this one."""


_FILMS = {
    0: ("column", "A column rises"),
    1: ("uastandinlogotreatment", "Logo"),
    2: ("intro", "Introduction"),
    3: ("ambush", "Blackthorn's ambush"),
    4: ("samhayne", "Samhayne"),
    5: ("raven", "Raven"),
    6: ("armageddon", "Armageddon"),
    7: ("goodendgame", "Ending"),
    8: ("maelstrom", "Into the maelstrom"),
    9: ("moongate", "Lord British opens a moongate"),
    10: ("prison", "Thrown into prison"),
    11: ("pyros", "Pyros"),
    12: ("skarabrae", "The end of Skara Brae"),
}
"""The films in the order of the table in ``u9.exe``: the file, and what to call it. The game
comes without the second."""

_GUESSED = "The program doesn't say which moves it has: these are a guess"


def _fitting(
    clips: Mapping[int, tuple[U9AnimationSourceHints, frozenset[int]]],
    limbs: Mapping[int, frozenset[int]],
    named: Callable[[int, str], bool],
) -> dict[int, list[int]]:
    """The clips that fit each model. *clips* have what they move, *limbs* are the models'."""
    known = frozenset().union(*limbs.values())
    alike: dict[tuple[str, frozenset[int]], list[int]] = {}
    for number, (hints, moved) in clips.items():
        # People have the moves made for the Avatar, like fighting, and the other way around.
        actor = "" if hints.family == _PEOPLE else hints.actor
        actor = _ACTORS.get(actor, actor)
        # Clips also move helpers of the program they were made with.
        alike.setdefault((actor, moved & known), []).append(number)
    groups = []
    for (actor, moved), numbers in alike.items():
        fits = {}
        for model, own in limbs.items():
            shared = len(moved & own)
            if shared and shared >= max(_MOVED * len(moved), _NAMED * len(own)):
                fits[model] = shared / len(own)
        groups.append((numbers, fits, {model for model in fits if named(model, actor)}))
    provided = frozenset().union(*(meant for _, _, meant in groups))
    found: dict[int, list[int]] = {}
    for numbers, fits, meant in groups:
        for model, covered in fits.items():
            if (
                model in meant
                or (not meant and covered >= _UNNAMED)
                or (meant and covered >= _OTHERS and model not in provided)
            ):
                found.setdefault(model, []).extend(numbers)
    return found


def _looks(
    npcs: Iterable[U9Npc], types: Optional[U9TypesDat]
) -> dict[int, list[U9Npc]]:
    """Those of *npcs* who have a class, by the model they look like. An NPC's number is that of
    its type."""
    kinds = {t.type_id: t.default_model_id for t in types or () if t.is_active}
    found: dict[int, list[U9Npc]] = {}
    for npc in npcs:
        if npc.index in kinds and npc.movement_behavior_name:
            found.setdefault(kinds[npc.index], []).append(npc)
    return found


def _by_class(
    clips: Mapping[int, tuple[U9AnimationSourceHints, frozenset[int]]],
    limbs: Mapping[int, frozenset[int]],
    npcs: Mapping[int, list[U9Npc]],
) -> dict[int, list[int]]:
    """The clips that the classes of a model's *npcs* play, but for those that would hardly move
    it: some NPCs nobody meets are of a class their model isn't made for."""
    known = frozenset().union(*limbs.values())
    families = {number: hints.family for number, (hints, _) in clips.items()}
    found = {}
    for model, who in npcs.items():
        meant = frozenset().union(*(clip_families(npc, families) for npc in who))
        own = limbs.get(model, frozenset())
        found[model] = [
            number
            for number, (hints, moved) in clips.items()
            if hints.family in meant
            and len(moved & own) >= max(1, _MOVED * len(moved & known))
        ]
    return found


def _move(number: int, hints: U9AnimationSourceHints, use: str = "") -> Move:
    stem = hints.stem.removeprefix(f"{hints.family}_")
    note = ", ".join(part for part in (hints.category, use) if part)
    return Move(number, said(stem), note=note)


def _open_films(paths: Sequence[Path]) -> AnimationSet:
    """The films by the numbers the program has for them; others after those."""
    numbers = {name: number for number, (name, _title) in _FILMS.items()}
    films, more = [], len(_FILMS)
    for path in paths:
        number = numbers.get(path.stem.casefold())
        if number is None:
            films.append((more, path.stem, path))
            more += 1
        else:
            films.append((number, _FILMS[number][1], path))
    return film_set(sorted(films))


def list_animations(flavor: Flavor, config: dict) -> list[AnimationSetInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    found = _list_models(flavor, config, install.root)
    if films := files(child(install.root, "Movies"), "*.dat"):
        found.append(
            animation_set(
                "cutscenes",
                "Cutscenes",
                films[0],
                lambda: _open_films(films),
                f"And {len(films) - 1} more files" if len(films) > 1 else "",
                noun="cutscene",
                sides=False,
            )
        )
    return found


def _list_models(flavor: Flavor, config: dict, root: Path) -> list[AnimationSetInfo]:
    static = child(root, "static")

    def find(name: str) -> Optional[Path]:
        return next(iter(files(static, name)), None)

    path, appearances = find("anim.flx"), find("sappear.flx")
    if path is None or appearances is None:
        return []
    typenames, types_path = find("TYPENAME.FLX"), find("TYPES.DAT")
    runtime = child(root, "runtime")
    npcs_path = next(iter(files(runtime, "NPC.FLX")), None)
    colors = palette_file(flavor, config)
    textures, info = stored_textures(static)

    def load(alive: bool) -> AnimationSet:
        archive, models = U9FlxFile(path), U9FlxFile(appearances)
        types = U9TypesDat.from_file(types_path) if types_path else None
        type_names = U9TypeNames.from_file(typenames) if typenames else None
        looks = ModelLooks(Textures(textures, info, colors) if textures else None)
        clips = {}
        for number in range(archive.num_entries):
            data = archive.read_entry(number)
            if data:
                source, moved = read_clip_head(data, number)
                clips[number] = parse_animation_source_hints(source), frozenset(moved)
        limbs = {}
        for number in models.heads(1):
            try:
                own = frozenset(stored_limb_ids(models.read_entry(number)))
            except TitanError:
                continue
            if own:
                limbs[number] = own

        @lru_cache(maxsize=None)
        def names(model: int) -> tuple[str, ...]:
            if types is None or type_names is None:
                return ()
            return tuple(names_for_model(model, types, type_names))

        fitting = _fitting(
            clips,
            limbs,
            lambda model, actor: any(
                name_matches_actor(n, actor) for n in names(model)
            ),
        )
        looks_like = _looks(U9Npcs.from_file(npcs_path) if npcs_path else (), types)
        fitting |= _by_class(clips, limbs, looks_like)
        living = living_models(types)
        figures = []
        for model, numbers in sorted(fitting.items()):
            if not numbers:
                continue
            person = any(clips[number][0].family == _PEOPLE for number in numbers)
            if (model in living or person) != alive:
                continue
            # Some models are only a place that sparks fly from.
            if alive or material_texture_ids(models.read_entry(model)):
                uses: dict[int, str] = {}
                for npc in looks_like.get(model, ()):
                    uses = {**clip_uses(npc), **uses}
                own = tuple(
                    _move(number, clips[number][0], uses.get(number, ""))
                    for number in sorted(numbers)
                )
                guessed = alive and model not in looks_like
                note = _GUESSED if guessed else ""
                figures.append(Figure(model, listed_names(names(model)), own, note))

        @lru_cache(maxsize=4)
        def standing(
            number: int,
        ) -> tuple[U9Model, Callable[[U9Model], tuple[Surface, ...]]]:
            model = U9Model.parse(models.read_entry(number), number)
            return model, looks.moving(model)

        def read(index: int, move: int, _facing: str) -> Animation:
            model, surfaces = standing(index)
            clip = U9Animation.parse(archive.read_entry(move), move)
            longest = max((part.frames for part in clip.parts), key=len, default=())
            starts = [frame.time_ms for frame in longest]
            if not starts:
                return Animation(())
            times = [b - a for a, b in zip(starts, starts[1:])]

            @lru_cache(maxsize=1)
            def pose(step: int) -> tuple[Surface, ...]:
                return surfaces(pose_model(model, clip, starts[step]).model)

            return Animation(
                (*times, clip.frame_interval_ms),
                pose=pose,
                details={
                    "clip": move,
                    "source": clip.source_name.replace("\\", "/"),
                    "pictures_per_second": clip.source_fps,
                },
            )

        return AnimationSet(figures, read)

    by_class = "Which moves are whose is in the program, by class"
    fits = "The files don't say which moves are whose: these are the ones that fit"
    return [
        animation_set(
            "creatures",
            "People & creatures",
            path,
            lambda: load(True),
            by_class,
            solid=True,
        ),
        animation_set("things", "Things", path, lambda: load(False), fits, solid=True),
    ]
