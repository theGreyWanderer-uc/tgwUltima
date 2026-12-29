"""The pictures an Ultima V install has (``titan._meta.list_pictures`` provider).

In its dungeons the game draws half of a monster or a thing and then the same mirrored; here
both halves are put together.
"""

from __future__ import annotations

__all__ = ["list_pictures"]

from pathlib import Path
from typing import Callable, Mapping, Optional, Sequence

import numpy as np

from titan._archive_list import install_of
from titan._early_install import file_in
from titan._early_pictures import (
    CARDS,
    figure_pictures,
    framed_part,
    sheet_pictures,
)
from titan._font_list import stencil
from titan._meta import Flavor, PictureSetInfo
from titan._picture_list import Part, joined, more_files, part_name, picture_set
from titan.pictures import ColorTable, Frame, PictureSet
from titan.u5.pictures import Stored, read_pictures, read_stencils
from titan.u5.tiles import FIRST_FIGURE, FRAMES, TILES, read_tiles, tile_names

_MONSTERS = ("Rat", "Bat", "Spider", "Ghost", "Slime", "Gremlin", "Gazer", "Reaper")
"""Whose the files ``MON0`` to ``MON7`` are, as they look."""
_THINGS = ("Ladder", "Fountain", "Opening in the ground", "Chest", "Open chest")
_DISTANCES = 4
_WALLS = {"DNG1": "Cave", "DNG2": "Mine", "DNG3": "Brick"}
_SETS: tuple[tuple[str, str, str, Mapping[str, tuple[str, ...]]], ...] = (
    (
        "introduction",
        "Introduction",
        "scenes",
        {
            "STORY1": ("The window", "The light above the bed", "The amulet"),
            "STORY2": ("The amulet in the hand", "The Ankh in its case",
                       "The circle of stones", "The blue door"),
            "STORY3": ("The Avatar", "The clearing"),
            "STORY4": ("Shamino comes", "The Shadowlords"),
            "STORY5": ("The dark arrow", "The light of the amulet"),
            "STORY6": ("Shamino is helped along", "Iolo's hut", "Iolo", "Iolo's hands",
                       "Iolo", "Iolo's hands", "Iolo", "Iolo's hands"),
        },
    ),
    (
        "creation",
        "Creating a character",
        "scenes",
        {
            "CREATE": ("The gypsy", "The brazier", "Honesty", "Compassion", "Valor",
                       "Justice", "Sacrifice", "Honor", "Spirituality", "Humility",
                       "The Codex"),
        },
    ),
    (
        "ending",
        "Ending",
        "scenes",
        {
            "END1": ("The circle of stones", "Home", "In bed"),
            "END2": ("Lord British's throne", "Lord British and Blackthorn",
                     "The blue door"),
            "ENDSC": ("The scroll",),
        },
    ),
    (
        "title",
        "Title and headings",
        "gumps",
        {
            "ULTIMA": ("Ultima V", *(f"Warriors of Destiny, {n}" for n in range(1, 5))),
            "STARTSC": ("The scroll, left end", "Who made the game",
                        "The scroll, right end"),
            "TEXT": ("The", "Summoning", "Arrival", "Story", "Homecoming", "Dream"),
        },
    ),
)  # fmt: skip
"""Key, title, subject, and the files with what their pictures show."""
_STENCILS = {"TITLE.BIT": "Origin", "BRITISH.BIT": "Lord British", "WD.BIT": "Subtitle"}


def _whole(half: Stored) -> tuple[np.ndarray, Optional[np.ndarray]]:
    """*half* and beside it the same mirrored."""

    def both(pixels: np.ndarray) -> np.ndarray:
        return np.concatenate([pixels, pixels[:, ::-1]], axis=1)

    return both(half.pixels), None if half.clear is None else both(half.clear)


def _monsters(paths: Mapping[str, Path], colors: ColorTable) -> PictureSet:
    return joined(
        framed_part(
            name, [_whole(half) for half in read_pictures(path).values()], colors
        )
        for name, path in paths.items()
    )


def _things(path: Path, colors: ColorTable) -> PictureSet:
    halves = list(read_pictures(path).values())
    return joined(
        framed_part(
            name,
            [_whole(half) for half in halves[n * _DISTANCES : (n + 1) * _DISTANCES]],
            colors,
        )
        for n, name in enumerate(_THINGS)
        if n * _DISTANCES < len(halves)
    )


def _all_of(
    files: Sequence[tuple[Path, Sequence[str]]], colors: ColorTable
) -> PictureSet:
    """Every picture of *files*, with the names they are given or that of their file."""
    parts: list[Part] = []
    for path, names in files:
        pictures = read_pictures(path)
        for place, (number, one) in enumerate(pictures.items()):
            name = names[place] if place < len(names) else ""
            parts.append(
                framed_part(
                    name or part_name(path, number, len(pictures)),
                    [(one.pixels, one.clear)],
                    colors,
                )
            )
    return joined(parts)


def _stencils(files: Sequence[tuple[Path, str]]) -> PictureSet:
    parts = []
    for path, title in files:
        inks = read_stencils(path)
        parts += [
            Part(
                title if len(inks) == 1 else f"{title}, {number}",
                lambda _given, ink=ink: [Frame(stencil(ink))],  # type: ignore[misc]
            )
            for number, ink in enumerate(inks, 1)
        ]
    return joined(parts)


def _creatures(root: Path) -> PictureSet:
    names = tile_names(root)
    return figure_pictures(
        read_tiles(root),
        {
            first: (names[first], range(first, first + FRAMES))
            for first in range(FIRST_FIGURE, TILES, FRAMES)
            if len({names.get(first + n) for n in range(FRAMES)}) == 1
            and first in names
        },
    )


def list_pictures(flavor: Flavor, config: dict) -> list[PictureSetInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    root = install.root
    found = []

    def add(
        key: str,
        title: str,
        paths: Sequence[Path],
        load: Callable[[], PictureSet],
        *notes: str,
        **options: str,
    ) -> None:
        if paths:
            more = more_files(len(paths) - 1)
            found.append(
                picture_set(key, title, paths[0], load, more, *notes, **options)
            )

    if (tiles := file_in(root, "TILES.16")) and file_in(root, "LOOK2.DAT"):
        add(
            "creatures",
            "People and monsters",
            [tiles],
            lambda: _creatures(root),
            palette="ega",
        )
    for graphics, card in CARDS.items():
        ending = ".4" if graphics == "cga" else ".16"

        def there(names: Mapping[str, object], ending: str = ending) -> dict[str, Path]:
            return {name: p for name in names if (p := file_in(root, name + ending))}

        monsters = {
            name: path
            for n, name in enumerate(_MONSTERS)
            if (path := file_in(root, f"MON{n}{ending}"))
        }
        add(
            "dungeon-monsters" + card.key,
            "Monsters in dungeons" + card.title,
            list(monsters.values()),
            lambda monsters=monsters, colors=card.colors: _monsters(monsters, colors),  # type: ignore[misc]
            "The game draws the left half and mirrors it",
            palette=card.palette,
        )
        for path in there({"ITEMS": 0}).values():
            add(
                "dungeon-things" + card.key,
                "Things in dungeons" + card.title,
                [path],
                lambda path=path, colors=card.colors: _things(path, colors),  # type: ignore[misc]
                "The game draws the left half and mirrors it",
                palette=card.palette,
            )
        for path in there({"TILES": 0}).values():
            add(
                "all" + card.key,
                "All tiles" + card.title,
                [path],
                lambda graphics=graphics: sheet_pictures(  # type: ignore[misc]
                    read_tiles(root, graphics), tile_names(root)
                ),
                palette=card.palette,
                subject="tiles",
                noun="tile",
            )
        walls = there(_WALLS)
        add(
            "dungeon-walls" + card.key,
            "Dungeon walls" + card.title,
            list(walls.values()),
            lambda walls=walls, colors=card.colors: _all_of(  # type: ignore[misc]
                [
                    (path, [f"{_WALLS[name]}, {n}" for n in range(1, 29)])
                    for name, path in walls.items()
                ],
                colors,
            ),
            "The left half of what is seen at each distance",
            palette=card.palette,
            subject="tiles",
        )
        for key, title, subject, files in _SETS:
            paths = there(files)
            add(
                key + card.key,
                title + card.title,
                list(paths.values()),
                lambda files=files, paths=paths, colors=card.colors: _all_of(  # type: ignore[misc]
                    [(path, files[name]) for name, path in paths.items()], colors
                ),
                palette=card.palette,
                subject=subject,
                noun="picture",
            )
    stencils = [
        (path, title)
        for name, title in _STENCILS.items()
        if (path := file_in(root, name))
    ]
    add(
        "logos",
        "Logos and signatures",
        [path for path, _title in stencils],
        lambda: _stencils(stencils),
        "Stored without colours",
        subject="gumps",
        noun="picture",
    )
    return found
