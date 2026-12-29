"""What moves in the two Ultima Underworld games: their creatures (:mod:`titan._uw_critters`),
effects, which are pictures of ``ANIMO.GR`` that ``OBJECTS.DAT`` puts together, water and
lava, whose colours move, and their cutscenes.

A cutscene is a script, ``CUTS/CSnnn.N00``, and films it shows one after another,
``CSnnn.N01`` and on (:mod:`titan._lpf`); all these numbers are octal. The script says at which
picture of a film a line of text appears, how often a part is shown again, and when the
next film begins. The films are given here as they are.
"""

from __future__ import annotations

__all__ = [
    "CUTSCENE_TITLES",
    "ReadCritters",
    "cutscene_commands",
    "cutscene_file",
    "cutscene_place",
    "list_uw_animations",
]

import math
import re
import struct
from functools import lru_cache, partial
from pathlib import Path
from typing import Callable, Iterator, Mapping, Optional, Sequence

import numpy as np
from PIL import Image

from titan._animation_list import animation_set
from titan._archive_list import child, files, install_of
from titan._lpf import read_film
from titan._meta import AnimationSetInfo, Flavor
from titan._uw_critters import SIDES, Critter
from titan._uw_people import creature_names
from titan._uw_pictures import (
    TEXTURE_SETS,
    ReadPalette,
    object_names,
    texture_names,
)
from titan._uw_sounds import plain_line
from titan._uw_texts import CUTSCENES
from titan.animations import Animation, AnimationSet, Figure, Move
from titan.errors import InvalidDataError
from titan.pictures import Frame
from titan.protocols import Palette
from titan.uw2.gr import UW2GRArchive
from titan.uw2.object_data import UW2AnimationTable
from titan.uw2.strings import GameStrings
from titan.uw2.terrain import TRArchive

ReadCritters = Callable[[Path], dict[int, Critter]]
_STEP = 200
_POSE = 1000
_FLOW = 100
"""How long the colours of water and lava stay."""
_NO_SPEED = "The files don't say how fast"
_FACINGS = tuple(SIDES[(4 - n) % 8] for n in range(8))
"""The sides from the front on."""

_FLOWING = {
    "uw1": ((16, 5), (21, 3), (48, -4), (52, -4), (56, -4), (60, -4)),
    "uw2": ((3, 5), (8, 3), (224, -4), (228, -4), (232, -4), (236, -4)),
}
"""The colours of fire and of water: the first of each group that goes round, and how many;
the water's go down."""

CUTSCENE_TITLES = {
    "uw1": {
        0: "Introduction",
        1: "Ending",
        2: "Tyball dies",
        3: "Arial is free",
        9: "Title",
        10: "Acknowledgements",
        11: "Goblet, IN",
        12: "Goblet, SA",
        13: "Goblet, HN",
        256: "Window to the volcano",
        257: "Gravestones",
        258: "Death, with a silver sapling",
        259: "Death",
        260: "Anvil",
        264: "Piece of a map",
    },
    "uw2": {
        0: "Introduction, the letter",
        1: "Introduction, the blackrock",
        2: "Ending",
        9: "Title",
        10: "Acknowledgements",
        **{number: "The Guardian speaks" for number in (*range(24, 32), 32)},
        259: "Death",
    },
}
"""What each cutscene shows."""

_TEXT, _NEXT, _OPEN, _SAY = 0, 5, 8, 13
_WORDS = {
    0: 2, 1: 0, 2: 2, 3: 1, 4: 2, 6: 0, 7: 1, 8: 2, 9: 1, 10: 1, 11: 1, 12: 1, 13: 3,
    14: 2, 15: 0, 18: 4, 19: 3, 20: 3, 21: 2, 22: 3, 23: 3, 24: 1, 25: 1, 26: 1, 27: 1,
}  # fmt: skip
"""How many words follow each command of a script; the second game's :data:`_NEXT` has none."""


def _commands(data: bytes, second: bool) -> Iterator[tuple[int, tuple[int, ...]]]:
    words = struct.unpack(f"<{len(data) // 2}h", data[: len(data) // 2 * 2])
    at = 0
    while at + 2 <= len(words):
        command = words[at + 1]
        count = (0 if second else 1) if command == _NEXT else _WORDS.get(command)
        if count is None or at + 2 + count > len(words):
            return
        yield command, words[at + 2 : at + 2 + count]
        at += 2 + count


def cutscene_commands(
    script: bytes, second: bool
) -> Iterator[tuple[int, int, tuple[int, ...]]]:
    """Each command of a script and its words, after the number of the film running then.
    *second*: whether it is one of the second game's."""
    film = following = 1
    for command, words in _commands(script, second):
        if command == _OPEN:
            following = words[1] - 1
        elif command == _NEXT:
            film = following = following + 1
        yield film, command, words


def cutscene_place(path: Path) -> Optional[tuple[int, int]]:
    """The cutscene and the film *path* is, by its name; its script is film 0."""
    name = re.fullmatch(r"cs([0-7]{3})\.n([0-7]{2})", path.name, re.IGNORECASE)
    return (int(name[1], 8), int(name[2], 8)) if name else None


def cutscene_file(scene: int, film: int) -> str:
    """What the file of a cutscene's film is called."""
    return f"CS{scene:03o}.N{film:02o}"


def _spoken(script: bytes, lines: list[str], second: bool) -> dict[int, list[str]]:
    """What is said during each film."""
    found: dict[int, list[str]] = {}
    for film, command, words in cutscene_commands(script, second):
        if command in (_TEXT, _SAY) and 0 <= words[1] < len(lines):
            if line := plain_line(lines[words[1]]):
                found.setdefault(film, []).append(line)
    return found


def _open_creatures(
    folder: Path,
    data: Path,
    colors: Path,
    read_palette: ReadPalette,
    read_critters: ReadCritters,
) -> AnimationSet:
    try:
        critters = read_critters(folder)
    except (IndexError, struct.error) as error:
        raise InvalidDataError(
            f"{folder}: the creatures are damaged ({error})"
        ) from error
    names = creature_names(data)
    palette = read_palette(colors, 0)

    def moves(critter: Critter) -> Iterator[Move]:
        names = [name for name, _sides in critter.moves.values()]
        if len(names) > 1 and all("" in sides for _, sides in critter.moves.values()):
            # What lives in the void doesn't move about: it looks like one thing or another.
            for look, number in enumerate(critter.moves, 1):
                yield Move(number, f"look {look}")
            return
        for number, (name, sides) in critter.moves.items():
            if names.count(name) > 1:
                same = [n for n in critter.moves if critter.moves[n][0] == name]
                name = f"{name} {same.index(number) + 1}"
            yield Move(number, name, () if "" in sides else _FACINGS)

    def read(number: int, move: int, side: str) -> Animation:
        critter = critters[number]
        frames = critter.moves[move][1][side]
        details: dict[str, str | int | float | bool] = {
            "frames": ", ".join(map(str, frames))
        }
        if len(set(frames)) == 1:
            return Animation.of_frames(
                [critter.frame(frames[0], palette)], [_POSE], details
            )
        shown = {frame: critter.frame(frame, palette) for frame in set(frames)}
        return Animation.of_frames(
            [shown[frame] for frame in frames], [_STEP] * len(frames), details
        )

    return AnimationSet(
        (
            Figure(number, names.get(number, ""), tuple(moves(critter)))
            for number, critter in critters.items()
        ),
        read,
    )


def _open_effects(
    folder: Path, colors: Path, read_palette: ReadPalette
) -> AnimationSet:
    def path(name: str) -> Optional[Path]:
        return next(iter(files(folder, name)), None)

    table, pictures = files(folder, "OBJECTS.DAT")[0], files(folder, "ANIMO.GR")[0]
    images = {
        image.index: image
        for image in UW2GRArchive.from_file(pictures, path("ALLPALS.DAT")).images
        if image.width * image.height
    }
    strings = path("STRINGS.PAK")
    names = object_names(GameStrings.from_file(strings)) if strings else {}
    palette = read_palette(colors, 0)
    effects = {
        effect.item_id: range(effect.start_frame, effect.end_frame + 1)
        for effect in UW2AnimationTable.from_file(table).records
        if effect.frame_count
    }

    def read(number: int, _move: int, _side: str) -> Animation:
        shown = [images[n].to_image(palette) for n in effects[number]]  # type: ignore[arg-type]
        frames = [Frame(image, (image.width // 2, image.height)) for image in shown]
        numbers = effects[number]
        return Animation.of_frames(
            frames, [_STEP] * len(frames), {"frames": f"{numbers[0]} to {numbers[-1]}"}
        )

    return AnimationSet(
        (
            Figure(number, names.get(number, ""), (Move(0),))
            for number, frames in effects.items()
            if all(frame in images for frame in frames)
        ),
        read,
    )


_Pixels = tuple[int, int, bytes]
"""A picture: width, height and the colour of each pixel."""


def _open_flowing(
    pictures: Mapping[int, _Pixels],
    name: Callable[[int], str],
    ranges: Sequence[tuple[int, int]],
    colors: Palette,
    transparent: bool,
) -> AnimationSet:
    """Those *pictures* that have moving colours: *ranges* has the first of each group, and
    how many there are, negative when they go down."""
    flat = np.frombuffer(colors.to_flat_rgb(), np.uint8).reshape(256, 3)

    def periods(pixels: bytes) -> set[int]:
        used = set(pixels)
        return {
            abs(size)
            for first, size in ranges
            if not used.isdisjoint(range(first, first + abs(size)))
        }

    def read(number: int, _move: int, _side: str) -> Animation:
        width, height, pixels = pictures[number]
        shown = np.frombuffer(pixels, np.uint8).reshape(height, width)
        alpha = np.where(shown, 255, 0) if transparent else np.full(shown.shape, 255)

        def draw(step: int) -> Image.Image:
            now = flat.copy()
            for first, size in ranges:
                group = slice(first, first + abs(size))
                now[group] = np.roll(flat[group], step if size > 0 else -step, axis=0)
            pixels = np.dstack((now[shown], alpha.astype(np.uint8)))
            return Image.fromarray(pixels, "RGBA")

        count = math.lcm(*periods(pixels))
        return Animation([_FLOW] * count, draw, details={"colors": "moving"})

    return AnimationSet(
        (
            Figure(number, name(number), (Move(0),))
            for number, (_width, _height, pixels) in pictures.items()
            if periods(pixels)
        ),
        read,
    )


def _open_textures(
    path: Path,
    strings: Optional[Path],
    used_as: str,
    ranges: Sequence[tuple[int, int]],
    colors: Palette,
) -> AnimationSet:
    textures = TRArchive.from_file(path).textures
    return _open_flowing(
        {t.index: (t.width, t.height, t.pixels) for t in textures},
        texture_names(strings, used_as),
        ranges,
        colors,
        False,
    )


def _open_scenes(folder: Path, data: Path, titles: Mapping[int, str]) -> AnimationSet:
    films: dict[int, dict[int, Path]] = {}
    scripts: dict[int, Path] = {}
    for path in files(folder, "CS*.N*"):
        if place := cutscene_place(path):
            scene, number = place
            if number:
                films.setdefault(scene, {})[number] = path
            else:
                scripts[scene] = path
    texts = {
        number: block
        for path in files(data, "STRINGS.PAK")
        for number, block in GameStrings.from_file(path).blocks.items()
    }

    @lru_cache(maxsize=4)
    def spoken(scene: int) -> dict[int, list[str]]:
        lines = texts.get(CUTSCENES.start + scene, [])
        if scene not in scripts or not lines:
            return {}
        return _spoken(
            scripts[scene].read_bytes(), lines, titles is CUTSCENE_TITLES["uw2"]
        )

    @lru_cache(maxsize=1)
    def read(scene: int, number: int, _side: str) -> Animation:
        film, speed = read_film(films[scene][number].read_bytes())
        details: dict[str, str | int | float | bool] = {
            "file": films[scene][number].name,
            "pictures_per_second": speed,
        }
        if said := spoken(scene).get(number):
            details["says"] = " / ".join(dict.fromkeys(said))
        return Animation([round(1000 / speed)] * len(film), film.image, details=details)

    return AnimationSet(
        (
            Figure(
                scene,
                titles.get(scene, ""),
                tuple(
                    Move(number, f"film {number}" if len(own) > 1 else "")
                    for number in own
                ),
                f"CS{scene:03o}",
            )
            for scene, own in sorted(films.items())
        ),
        read,
    )


def list_uw_animations(
    flavor: Flavor, config: dict, read_palette: ReadPalette, read_critters: ReadCritters
) -> list[AnimationSetInfo]:
    """What an install of either game has. *read_palette* reads one of ``PALS.DAT``."""
    install = install_of(flavor, config)
    colors = install.resources.get("palette") if install else None
    if install is None or colors is None or not colors.is_file():
        return []
    data = colors.parent
    found = []

    def _textures(game: str, path: Path, used_as: str) -> AnimationSet:
        strings = next(iter(files(data, "STRINGS.PAK")), None)
        palette = read_palette(colors, 0)
        return _open_textures(path, strings, used_as, _FLOWING[game], palette)

    creatures, scenes = child(install.root, "CRIT"), child(install.root, "CUTS")
    if creatures and (tables := files(creatures, "ASSOC.ANM", "AS.AN")):
        found.append(
            animation_set(
                "creatures",
                "People & creatures",
                tables[0],
                lambda: _open_creatures(
                    creatures, data, colors, read_palette, read_critters
                ),
                _NO_SPEED,
                noun="creature",
            )
        )
    if files(data, "OBJECTS.DAT") and (pictures := files(data, "ANIMO.GR")):
        found.append(
            animation_set(
                "effects",
                "Effects",
                pictures[0],
                lambda: _open_effects(data, colors, read_palette),
                _NO_SPEED,
                noun="effect",
            )
        )
    for key, title, name, used_as in TEXTURE_SETS[:3]:
        for path in files(data, name):
            found.append(
                animation_set(
                    key,
                    title,
                    path,
                    partial(_textures, flavor.game_id, path, used_as),
                    _NO_SPEED,
                    noun="texture",
                )
            )
    if scenes and (first := files(scenes, "CS*.N01")):
        found.append(
            animation_set(
                "cutscenes",
                "Cutscenes",
                first[0],
                lambda: _open_scenes(scenes, data, CUTSCENE_TITLES[flavor.game_id]),
                noun="cutscene",
            )
        )
    return found
