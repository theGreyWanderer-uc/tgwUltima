"""The fonts an Ultima Online client has (a ``titan._meta.list_pictures`` provider): the ten
of ``fonts.mul``, in colour, and one in each ``unifont*.mul``, for all languages."""

from __future__ import annotations

__all__ = ["list_fonts"]

from pathlib import Path

from titan._archive_list import files, install_of
from titan._font_list import font_set, make_font, stencil
from titan._meta import Flavor, PictureSetInfo
from titan.errors import InvalidDataError
from titan.pictures import Font, Frame
from titan.uo.font import UOAsciiFonts, UOUnicodeFont

_TITLES = (
    "Big, outlined",
    "Small, shaded",
    "Big, shaded",
    "Outlined",
    "Narrow, blue",
    "Handwriting",
    "Blackletter, blue",
    "Blackletter, light",
    "Runes",
    "Small, plain",
)
"""What the fonts of ``fonts.mul`` look like, by number."""
_UNICODE = (
    "uncial",
    "uncial, narrow and bold",
    "uncial, narrow",
    "bold",
    "bold, big",
    "plain",
    "plain, big",
    "Gargish, small",
    "Gargish",
    "Gargish, big",
    "runes, small",
    "runes",
    "runes, big",
)
"""What the letters A to Z look like in ``unifont.mul``, ``unifont1.mul`` and so on."""


def _open(path: Path, number: int) -> Font:
    fonts = UOAsciiFonts.from_file(path).fonts
    if number >= len(fonts):
        raise InvalidDataError(f"{path}: there is no font {number}")
    glyphs = {g.char_code: g for g in fonts[number].glyphs if g.image}
    images = {code: glyph.image for code, glyph in glyphs.items() if glyph.image}
    height = max((glyph.height for glyph in glyphs.values()), default=1)
    space = fonts[number].glyphs[0].width or 8
    return make_font(
        glyphs,
        # They all end at the bottom of the line.
        lambda code, _palette: Frame(images[code], (0, glyphs[code].height)),
        lambda code: glyphs[code].width,
        height=height,
        space=space,
        encoding="latin-1",
    )


def _open_unicode(path: Path) -> Font:
    font = UOUnicodeFont.from_file(path)
    metrics = {code: font.metrics(code) for code in font.codes}

    def advance(code: int) -> int:
        x, _, width, _ = metrics[code]
        return x + width + 1

    return make_font(
        (code for code, (_, _, width, height) in metrics.items() if width and height),
        lambda code, _palette: Frame(
            stencil(font.glyph_array(code)), (-metrics[code][0], -metrics[code][1])
        ),
        advance,
        height=max((y + height for _, y, _, height in metrics.values()), default=1),
        space=8,
        encoding="latin-1",
    )


def list_fonts(flavor: Flavor, config: dict) -> list[PictureSetInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    found = [
        font_set(
            f"ascii-{number}",
            title,
            path,
            lambda path=path, number=number: _open(path, number),  # type: ignore[misc]
            f"Number {number}",
        )
        for path in files(install.root, "fonts.mul")
        for number, title in enumerate(_TITLES)
    ]
    numbered = {}
    for path in files(install.root, "unifont*.mul"):
        number = path.stem[len("unifont") :] or "0"
        if number.isdecimal():
            numbered[int(number)] = path
    found += [
        font_set(
            f"unicode-{number}",
            f"Unicode, {_UNICODE[number] if number < len(_UNICODE) else number}",
            path,
            lambda path=path: _open_unicode(path),  # type: ignore[misc]
        )
        for number, path in sorted(numbered.items())
    ]
    return found
