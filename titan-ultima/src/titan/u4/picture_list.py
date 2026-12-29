"""The pictures an Ultima IV install has (``titan._meta.list_pictures`` provider)."""

from __future__ import annotations

__all__ = ["list_pictures"]


from titan._archive_list import install_of
from titan._early_install import file_in
from titan._early_pictures import CARDS, drawn_part, figure_pictures, sheet_pictures
from titan._meta import Flavor, PictureSetInfo
from titan._picture_list import joined, more_files, picture_set
from titan.u4.screens import read_screen
from titan.u4.tiles import FRAMES, TILE_NAMES, read_tiles

_INTRODUCTION = {
    "TITLE": "Title",
    "ANIMATE": "What moves on the title",
    "TREE": "The tree by the brook",
    "PORTAL": "The circle of stones",
    "OUTSIDE": "The fair from the hill",
    "INSIDE": "At the fair",
    "WAGON": "The gypsy's wagon",
    "GYPSY": "The gypsy",
    "ABACUS": "The abacus",
    "HONCOM": "Cards: Honesty and Compassion",
    "VALJUS": "Cards: Valor and Justice",
    "SACHONOR": "Cards: Sacrifice and Honor",
    "SPIRHUM": "Cards: Spirituality and Humility",
}
_ENDING = {
    "HONESTY": "The sign of Honesty",
    "COMPASSN": "The sign of Compassion",
    "VALOR": "The sign of Valor",
    "JUSTICE": "The sign of Justice",
    "SACRIFIC": "The sign of Sacrifice",
    "HONOR": "The sign of Honor",
    "SPIRIT": "The sign of Spirituality",
    "HUMILITY": "The sign of Humility",
    "TRUTH": "The sign of Truth",
    "LOVE": "The sign of Love",
    "COURAGE": "The sign of Courage",
    "KEY7": "The key of three parts",
    **{f"RUNE_{n}": f"Vision, rune {n + 1}" for n in range(5)},
    "RUNE_5": "Vision, infinity",
    "STONCRCL": "The circle of stones",
}
_SETS = (
    ("introduction", "Introduction", "scenes", _INTRODUCTION),
    ("ending", "Visions and the ending", "scenes", _ENDING),
    ("windows", "The frame of the screen", "gumps", {"START": "The frame"}),
)


def list_pictures(flavor: Flavor, config: dict) -> list[PictureSetInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    root = install.root
    found = []
    if shapes := file_in(root, "SHAPES.EGA"):
        figures = {
            first: (name, range(first, first + count))
            for first, (name, count) in FRAMES.items()
        }
        found.append(
            picture_set(
                "creatures",
                "People, monsters and ships",
                shapes,
                lambda: figure_pictures(read_tiles(root), figures),
                palette="ega",
            )
        )
    for graphics, card in CARDS.items():
        if path := file_in(root, f"SHAPES.{graphics.upper()}"):
            found.append(
                picture_set(
                    "all" + card.key,
                    "All tiles" + card.title,
                    path,
                    lambda graphics=graphics: sheet_pictures(  # type: ignore[misc]
                        read_tiles(root, graphics), TILE_NAMES
                    ),
                    palette=card.palette,
                    subject="tiles",
                    noun="tile",
                )
            )
        ending = ".PIC" if graphics == "cga" else ".EGA"
        for key, title, subject, files in _SETS:
            screens = [
                (name, path)
                for file, name in files.items()
                if (path := file_in(root, file + ending))
            ]
            if not screens:
                continue
            found.append(
                picture_set(
                    key + card.key,
                    title + card.title,
                    screens[0][1],
                    lambda screens=screens, colors=card.colors: joined(  # type: ignore[misc]
                        drawn_part(name, lambda path=path: read_screen(path), colors)  # type: ignore[misc]
                        for name, path in screens
                    ),
                    more_files(len(screens) - 1),
                    palette=card.palette,
                    subject=subject,
                    noun="screen" if subject == "gumps" else "",
                )
            )
    return found
