"""The pictures an Ultima III install has (``titan._meta.list_pictures`` provider)."""

from __future__ import annotations

__all__ = ["list_pictures"]

from pathlib import Path

from titan._archive_list import install_of
from titan._dos_pixels import cga_screen, packed2, rows_of
from titan._early_install import file_in
from titan._early_pictures import (
    CARDS,
    drawn_part,
    figure_pictures,
    framed_part,
    sheet_pictures,
)
from titan._meta import Flavor, PictureSetInfo
from titan._picture_list import Part, joined, more_files, picture_set
from titan.pictures import PictureSet
from titan.u3.tiles import CREATURES, SECOND_FRAMES, TILE_NAMES, read_tiles

_SCREENS = {"EXOD.IBM": "Title", "BLANK.IBM": "The frame of the title"}
_ANIMATED = "ANIMATE.DAT"
_POSES, _PLACES, _LINE, _ROWS = 4, 4, 23, 16


def _fight(path: Path) -> Part:
    """The party and the dragon below the title. The file has each picture four times, a
    pixel farther right each time."""
    data = path.read_bytes()
    size = _LINE * _ROWS
    frames = [
        packed2(rows_of(data, _LINE, _ROWS, pose * _PLACES * size))
        for pose in range(_POSES)
    ]
    return framed_part(
        "The party and the dragon",
        [(pixels, None) for pixels in frames],
        CARDS["cga"].colors,
    )


def _creatures(root: Path) -> PictureSet:
    return figure_pictures(
        read_tiles(root),
        {
            tile: (
                TILE_NAMES[tile],
                (tile, SECOND_FRAMES[tile]) if tile in SECOND_FRAMES else (tile,),
            )
            for tile in CREATURES
        },
    )


def list_pictures(flavor: Flavor, config: dict) -> list[PictureSetInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    root = install.root
    found = []
    if shapes := file_in(root, "SHAPES.ULT"):
        names = {
            **TILE_NAMES,
            **{
                second: f"{TILE_NAMES[first]}, second picture"
                for first, second in SECOND_FRAMES.items()
            },
        }
        found += [
            picture_set(
                "creatures",
                "People and monsters",
                shapes,
                lambda: _creatures(root),
                palette="cga",
            ),
            picture_set(
                "all",
                "All tiles",
                shapes,
                lambda: sheet_pictures(read_tiles(root), names),
                palette="cga",
                subject="tiles",
                noun="tile",
            ),
        ]
    screens = [
        (name, path) for file, name in _SCREENS.items() if (path := file_in(root, file))
    ]
    fight = file_in(root, _ANIMATED)
    if screens or fight:

        def introduction() -> PictureSet:
            parts = [
                drawn_part(
                    name,
                    lambda path=path: cga_screen(path.read_bytes()),  # type: ignore[misc]
                    CARDS["cga"].colors,
                )
                for name, path in screens
            ]
            return joined([*parts, _fight(fight)] if fight else parts)

        paths = [path for _name, path in screens] + ([fight] if fight else [])
        found.append(
            picture_set(
                "introduction",
                "Title",
                paths[0],
                introduction,
                more_files(len(paths) - 1),
                palette="cga",
                subject="scenes",
            )
        )
    return found
