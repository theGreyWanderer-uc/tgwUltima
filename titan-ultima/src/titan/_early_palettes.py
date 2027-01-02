"""The palettes of Akalabeth and Ultima I to V (what each ``palette_list`` module gives
``titan._meta.list_palettes``).

The games have none of their own: they draw in the 16 colours an EGA starts with or in the four
of CGA, and Akalabeth, which came to DOS much later, in the 256 of a VGA. Ultima I alone changes
the 16 for its title picture.
"""

from __future__ import annotations

__all__ = ["TITLE", "early_palettes", "list_early_palettes"]

from titan._archive_list import install_of
from titan._dos_pixels import CGA, CGA_BRIGHT, EGA, RGB, VGA
from titan._meta import Flavor, PaletteInfo

TITLE: tuple[RGB, ...] = (
    EGA[0], EGA[8], EGA[7], EGA[15], EGA[15], EGA[2], EGA[10], EGA[6],
    EGA[12], EGA[7], EGA[13], EGA[11], EGA[1], EGA[9], EGA[7], EGA[15],
)  # fmt: skip
"""Which colour each of the 16 is while Ultima I shows its castle."""

_CGA = {
    "cga": ("CGA, four colours", CGA),
    "cga-bright": ("CGA, the bright four colours", CGA_BRIGHT),
}
_EGA = {"ega": ("EGA and Tandy, 16 colours", EGA)}
_GAMES = {
    "akalabeth": {"vga": ("VGA, 256 colours", VGA)},
    "u1": {**_EGA, "title": ("Title picture", TITLE), **_CGA},
    "u2": _CGA,
    "u3": _CGA,
    "u4": {**_EGA, **_CGA},
    "u5": {**_EGA, **_CGA},
}
_NOTES = {
    "vga": "The colours the card starts with; the game doesn't change them",
    "ega": "The colours the card starts with; the game doesn't change them",
    "title": "What the program makes of the 16 colours for its title picture",
    "cga": "What the game sets",
    "cga-bright": "What most CGA games use; the game itself sets the darker four",
}


def early_palettes(game_id: str) -> dict[str, tuple[str, tuple[RGB, ...]]]:
    """Key -> title and colours of *game_id*'s palettes, the one it is mostly seen in first."""
    return dict(_GAMES[game_id])


def list_early_palettes(flavor: Flavor, config: dict) -> list[PaletteInfo]:
    if install_of(flavor, config) is None:
        return []
    return [
        PaletteInfo(key, title, colors, {"palette_name": key}, (_NOTES[key],))
        for key, (title, colors) in early_palettes(flavor.game_id).items()
    ]
