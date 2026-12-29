"""The pictures an Ultima I install has (``titan._meta.list_pictures`` provider)."""

from __future__ import annotations

__all__ = ["list_pictures"]

from pathlib import Path

from titan._archive_list import install_of
from titan._dos_pixels import EGA, Sheet, bits, cga_screen, packed4, rows_of
from titan._early_install import file_in
from titan._early_palettes import TITLE
from titan._early_pictures import CARDS, drawn_part, figure_pictures, sheet_pictures
from titan._meta import Flavor, PictureSetInfo
from titan._picture_list import joined, picture_set
from titan.pictures import ColorTable, PictureSet
from titan.u1.tiles import (
    FIRST_MONSTER,
    LAST_FIGHT,
    MONSTERS,
    TOWN_TILES,
    WORLD_TILES,
    read_tiles,
)

_VEHICLES = range(10, 19)
_TOWNSPEOPLE = (*range(17, 23), 50)
_SHIPS = ("Space Shuttle", "Second ship, 5000 fuel", "Third ship, 5000 shield")
_FACINGS = ("left", "right", "up", "down")
_SHIP, _FIGHTER, _SHIP_ROWS = 608, 456, 19
"""Bytes of each picture, which the files have twice: the other is a pixel to the right."""


def _files(root: Path, *names: str) -> dict[str, Path]:
    return {name: path for name in names if (path := file_in(root, name))}


def _sprites(path: Path, size: int) -> Sheet:
    data = path.read_bytes()
    line = size // 2 // _SHIP_ROWS
    rows = [
        rows_of(data, line, _SHIP_ROWS, at)
        for at in range(0, len(data) - size + 1, size)
    ]
    return Sheet(tuple(packed4(part) for part in rows), ColorTable(EGA))


def _ships(path: Path) -> PictureSet:
    sheet = _sprites(path, _SHIP)
    sides = len(_FACINGS)
    return figure_pictures(
        sheet,
        {
            ship: (name, range(ship * sides, (ship + 1) * sides))
            for ship, name in enumerate(_SHIPS)
        },
    )


def _fighter(path: Path) -> PictureSet:
    sheet = _sprites(path, _FIGHTER)
    return figure_pictures(
        sheet, {0: ("Enemy ship, nearer and nearer", range(len(sheet)))}
    )


def list_pictures(flavor: Flavor, config: dict) -> list[PictureSetInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    root = install.root
    found = []
    monsters = {
        FIRST_MONSTER + 2 * n: (
            name,
            (FIRST_MONSTER + 2 * n, FIRST_MONSTER + 2 * n + 1),
        )
        for n, name in enumerate(MONSTERS)
    }
    for path in _files(root, "EGATILES.BIN").values():
        for key, title, figures in (
            ("creatures", "Monsters", monsters),
            (
                "vehicles",
                "The player and vehicles",
                {n: (WORLD_TILES[n], (n,)) for n in _VEHICLES},
            ),
        ):
            found.append(
                picture_set(
                    key,
                    title,
                    path,
                    lambda figures=figures: figure_pictures(read_tiles(root), figures),  # type: ignore[misc]
                    palette="ega",
                )
            )
    for path in _files(root, "EGATOWN.BIN").values():
        people = {n: (TOWN_TILES[n], (n,)) for n in _TOWNSPEOPLE}
        found.append(
            picture_set(
                "people",
                "People in towns and castles",
                path,
                lambda: figure_pictures(read_tiles(root, "TOWN"), people),
                palette="ega",
            )
        )
    for name, key, title, load in (
        ("T1KSPACE.BIN", "ships", "Space ships", _ships),
        ("T1KFIGHT.BIN", "fighters", "Fights in space", _fighter),
    ):
        for path in _files(root, name).values():
            found.append(
                picture_set(
                    key,
                    title,
                    path,
                    lambda path=path, load=load: load(path),  # type: ignore[misc]
                    palette="ega",
                )
            )
    for graphics, card in CARDS.items():
        for kind, key, title, names in (
            ("TILES", "all", "The land", WORLD_TILES),
            ("TOWN", "town", "Towns and castles", TOWN_TILES),
            (LAST_FIGHT, "last-fight", "The last fight", {}),
        ):
            for path in _files(root, f"{graphics.upper()}{kind}.BIN").values():
                found.append(
                    picture_set(
                        key + card.key,
                        title + card.title,
                        path,
                        lambda kind=kind, graphics=graphics, names=names: (  # type: ignore[misc]
                            sheet_pictures(read_tiles(root, kind, graphics), names)
                        ),
                        palette=card.palette,
                        subject="tiles",
                        noun="tile",
                    )
                )
    for name, key, title, palette in (
        ("CASTLE.16", "title", "Title", "title"),
        ("CASTLE.4", "title-cga", "Title (CGA)", "cga"),
    ):
        for path in _files(root, name).values():
            colors = ColorTable(TITLE) if palette == "title" else CARDS["cga"].colors
            part = drawn_part(
                "The castle",
                lambda path=path, few=palette == "cga": _castle(path, few),  # type: ignore[misc]
                colors,
            )
            found.append(
                picture_set(
                    key,
                    title,
                    path,
                    lambda part=part: joined([part]),  # type: ignore[misc]
                    palette=palette,
                    subject="scenes",
                )
            )
    for path in _files(root, "NIF.BIN").values():
        part = drawn_part(
            "The last words",
            lambda path=path: bits(rows_of(path.read_bytes(), 40, 168)) * 15,  # type: ignore[misc]
            CARDS["ega"].colors,
        )
        found.append(
            picture_set(
                "ending",
                "Ending",
                path,
                lambda part=part: joined([part]),  # type: ignore[misc]
                palette="ega",
                subject="scenes",
            )
        )
    return found


def _castle(path: Path, few: bool):
    data = path.read_bytes()
    return cga_screen(data) if few else packed4(rows_of(data, 160, 200))
