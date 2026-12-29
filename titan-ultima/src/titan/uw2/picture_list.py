"""The pictures an Ultima Underworld II install has (``titan._meta.list_pictures`` provider):
those both games have (:mod:`titan._uw_pictures`), and the backgrounds of its cutscenes.

Those are too large for the screen, which moves over them, and are in pieces of a screen
each: ``CUTS/LBACKnnn.BYT``, plain pixels. A cutscene's script (:mod:`titan._uw_animations`)
puts them together and shows them in the colours of the film that is running.
"""

from __future__ import annotations

__all__ = ["list_pictures"]

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import numpy as np
from PIL import Image

from titan._archive_list import child, files, install_of
from titan._lpf import read_film
from titan._meta import OWN_PALETTE, Flavor, PictureSetInfo
from titan._picture_list import Part, joined, more_files, picture_set
from titan._uw_animations import (
    CUTSCENE_TITLES,
    cutscene_commands,
    cutscene_file,
    cutscene_place,
)
from titan._uw_pictures import SCREEN_SIZE, list_uw_pictures
from titan.errors import InvalidDataError
from titan.pictures import ColorTable, Frame, PictureSet
from titan.uw2.palette import UW2Palette

_SIZE, _PIECE = 20, 22
"""The commands of a script that say how large the picture is and what is in it: a piece's
left edge, its top edge counted from the bottom row up, and its number."""


@dataclass
class _Background:
    scene: int
    film: int
    size: tuple[int, int]
    pieces: list[tuple[int, int, int]] = field(default_factory=list)


def _backgrounds(folder: Path) -> list[_Background]:
    """What the scripts put together."""
    found = []
    for path in files(folder, "CS*.N00"):
        place = cutscene_place(path)
        if place is None:
            continue
        current: Optional[_Background] = None
        for film, command, words in cutscene_commands(path.read_bytes(), True):
            if command == _SIZE:
                width, height, _unknown = words
                # One that fits the screen is the end of a background.
                larger = width > SCREEN_SIZE[0] or height > SCREEN_SIZE[1]
                current = _Background(place[0], film, (width, height))
                if larger:
                    found.append(current)
            elif command == _PIECE and current:
                x, y, number = words
                current.pieces.append((x, current.size[1] - 1 - y, number))
    return [background for background in found if background.pieces]


def _piece(number: int) -> str:
    return f"LBACK{number:03d}.BYT"


def _open_backgrounds(folder: Path) -> PictureSet:
    def file(name: str) -> bytes:
        for path in files(folder, name):
            return path.read_bytes()
        raise InvalidDataError(f"{folder}: there is no {name}")

    backgrounds = _backgrounds(folder)
    pieces = {}
    for number in {n for background in backgrounds for _x, _y, n in background.pieces}:
        data = file(_piece(number))
        if len(data) < SCREEN_SIZE[0] * SCREEN_SIZE[1]:
            raise InvalidDataError(f"{_piece(number)} is cut off")
        pieces[number] = Image.frombytes("L", SCREEN_SIZE, data)

    def part(background: _Background) -> Part:
        width, height = background.size
        across, down = SCREEN_SIZE

        def draw(given: Optional[ColorTable]) -> list[Frame]:
            if not 0 < width * height <= across * down * len(background.pieces):
                raise InvalidDataError(f"no picture has {width}x{height} pixels here")
            pixels = Image.new("L", background.size)
            for x, y, number in background.pieces:
                pixels.paste(pieces[number], (x, y))
            film, _speed = read_film(
                file(cutscene_file(background.scene, background.film))
            )
            image = Image.fromarray(np.asarray(pixels), mode="P")
            image.putpalette(given.to_flat_rgb() if given else film.palette(0))
            return [Frame(image.convert("RGBA"))]

        title = CUTSCENE_TITLES["uw2"].get(background.scene, "")
        names = [_piece(number) for _x, _y, number in background.pieces]
        return Part(title, draw, note=", ".join(names))

    return joined(map(part, backgrounds))


def list_pictures(flavor: Flavor, config: dict) -> list[PictureSetInfo]:
    found = list_uw_pictures(flavor, config, UW2Palette.from_file)
    install = install_of(flavor, config)
    cuts = child(install.root, "CUTS") if install else None
    pieces = files(cuts, "LBACK*.BYT")
    if cuts and pieces:
        found.append(
            picture_set(
                "cutscenes",
                "Backgrounds of the cutscenes",
                pieces[0],
                lambda: _open_backgrounds(cuts),
                more_files(len(pieces) - 1),
                palette=OWN_PALETTE,
                subject="scenes",
            )
        )
    return found
