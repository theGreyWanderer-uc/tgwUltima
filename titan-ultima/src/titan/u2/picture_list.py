"""The pictures an Ultima II install has (``titan._meta.list_pictures`` provider)."""

from __future__ import annotations

__all__ = ["list_pictures"]

from pathlib import Path

from titan._archive_list import install_of
from titan._dos_pixels import cga_screen
from titan._early_install import file_in
from titan._early_pictures import (
    CARDS,
    drawn_part,
    figure_pictures,
    framed_part,
    sheet_pictures,
)
from titan._meta import Flavor, PictureSetInfo
from titan._picture_list import joined, more_files, picture_set
from titan.pictures import PictureSet
from titan.u2.pictures import DUNGEON_MONSTERS, FAR, PAGE, SCREENS, read_monster
from titan.u2.program import CREATURES, TILE_NAMES, read_tiles


def _monsters(path: Path) -> PictureSet:
    data, colors = path.read_bytes(), CARDS["cga"].colors
    parts = [
        framed_part(name, [read_monster(data, page * PAGE)], colors)
        for page, name in DUNGEON_MONSTERS.items()
    ]
    far = [read_monster(data, start) for start in FAR]
    return joined(
        [*parts, framed_part("Any monster, farther and farther away", far, colors)]
    )


def list_pictures(flavor: Flavor, config: dict) -> list[PictureSetInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    root = install.root
    found = []
    if program := file_in(root, "ULTIMAII.EXE"):
        figures = {tile: (TILE_NAMES[tile], (tile,)) for tile in CREATURES}
        found += [
            picture_set(
                "creatures",
                "People and monsters",
                program,
                lambda: figure_pictures(read_tiles(root), figures),
                palette="cga",
            ),
            picture_set(
                "all",
                "All tiles",
                program,
                lambda: sheet_pictures(read_tiles(root), TILE_NAMES),
                palette="cga",
                subject="tiles",
                noun="tile",
            ),
        ]
    if monsters := file_in(root, "MONSTERS"):
        found.append(
            picture_set(
                "dungeon-monsters",
                "Monsters in dungeons",
                monsters,
                lambda: _monsters(monsters),
                palette="cga",
            )
        )
    screens = [
        (name, path) for file, name in SCREENS.items() if (path := file_in(root, file))
    ]
    if screens:
        found.append(
            picture_set(
                "introduction",
                "Title and demonstration",
                screens[0][1],
                lambda: joined(
                    drawn_part(
                        name,
                        lambda path=path: cga_screen(path.read_bytes()),  # type: ignore[misc]
                        CARDS["cga"].colors,
                    )
                    for name, path in screens
                ),
                more_files(len(screens) - 1),
                palette="cga",
                subject="scenes",
            )
        )
    return found
