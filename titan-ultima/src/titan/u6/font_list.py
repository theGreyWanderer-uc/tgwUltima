"""The fonts an Ultima VI install has (a ``titan._meta.list_pictures`` provider): the letters
and the runes of ``U6.CH``, and the font the story is told in, ``U6.SET``.

Martian Dreams and Savage Empire have the same two sorts of fonts and use :func:`letters` and
:func:`story_letters` too.
"""

from __future__ import annotations

__all__ = ["letters", "list_fonts", "story_letters"]

from titan._archive_list import files, install_of
from titan._font_list import font_set, make_font, stencil
from titan._meta import Flavor, PictureSetInfo
from titan.pictures import Font, Frame
from titan.u6.font import (
    FONT_BYTES,
    GLYPH_DIM,
    GLYPHS_PER_FONT,
    U6Font,
    U6StoryFont,
)
from titan.u6.lzw import U6Lzw


def letters(data: bytes) -> Font:
    """The 128 characters of 8x8 pixels in *data*."""
    font = U6Font(data)
    return make_font(
        range(GLYPHS_PER_FONT),
        lambda code, _palette: Frame(stencil(font.glyph_array(code))),
        lambda _code: GLYPH_DIM,
        height=GLYPH_DIM,
        space=GLYPH_DIM,
    )


def story_letters(data: bytes) -> Font:
    """The characters in *data*, each as wide as it needs to be."""
    font = U6StoryFont(data)
    return make_font(
        (code for code, width in enumerate(font.widths) if width),
        lambda code, _palette: Frame(stencil(font.glyph_array(code))),
        lambda code: font.widths[code],
        height=font.height,
        space=font.widths[ord(" ")] or font.height // 2,
    )


def list_fonts(flavor: Flavor, config: dict) -> list[PictureSetInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    found = []
    for path in files(install.root, "U6.CH"):
        for number, (key, title) in enumerate(
            (("normal", "Normal text"), ("runic", "Runes and Gargish"))
        ):
            start = number * FONT_BYTES
            found.append(
                font_set(
                    key,
                    title,
                    path,
                    lambda path=path, start=start: letters(path.read_bytes()[start:]),  # type: ignore[misc]
                )
            )
    found += [
        font_set(
            "story",
            "The story at the start and the end",
            path,
            lambda path=path: story_letters(U6Lzw.decompress_file(path)),  # type: ignore[misc]
        )
        for path in files(install.root, "U6.SET")
    ]
    return found
