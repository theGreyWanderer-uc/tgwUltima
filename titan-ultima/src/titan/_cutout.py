"""Textures with holes (leaves, fences, sails): keep hidden colours out of the edges."""

from __future__ import annotations

__all__ = ["clear_magenta_fringe", "fill_hidden_colour"]

import numpy as np
from PIL import Image

_REACH = 16
"""Pixels that get their neighbour's colour; further in, the average will do."""


def clear_magenta_fringe(image: Image.Image) -> Image.Image:
    """*image* with leftover key colour around its holes made transparent.

    U9's artists painted see-through areas magenta. Only exact magenta became a hole,
    so pixels a shade off were left as a purple outline: the snow on U9's pines, its
    sails and window panes. A texture with more of that colour away from its holes is
    left alone, as it is really pink (the rose window).
    """
    rgba = image.convert("RGBA")
    pixels = np.array(rgba)
    steps = pixels[..., :3] >> 3  # the game stores 32 steps per colour
    hole = pixels[..., 3] == 0
    magenta = (
        ~hole & (steps[..., 0] >= 29) & (steps[..., 1] <= 2) & (steps[..., 2] >= 29)
    )
    if not hole.any() or not magenta.any():
        return rgba
    cleared = hole
    while True:  # a fringe can be more than one pixel wide
        grown = cleared.copy()
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                grown |= np.roll(cleared, (dy, dx), (0, 1)) & magenta
        if np.array_equal(grown, cleared):
            break
        cleared = grown
    fringe = cleared & ~hole
    if 4 * np.count_nonzero(magenta & ~cleared) > np.count_nonzero(fringe):
        return rgba
    pixels[fringe, 3] = 0
    return Image.fromarray(pixels)


def fill_hidden_colour(image: Image.Image) -> Image.Image:
    """*image* with the colour under its holes taken from the nearest visible pixels.

    Transparent pixels still have a colour, often the blue or black the artist keyed
    out, and it shows at the edges once the texture is smoothed or shrunk. Alpha and
    visible pixels stay as they are.
    """
    rgba = image.convert("RGBA")
    pixels = np.array(rgba)
    known = pixels[..., 3] >= 128
    if known.all() or not known.any():
        return rgba
    colour = pixels[..., :3].astype(np.float32)
    average = colour[known].mean(axis=0)
    for _ in range(_REACH):
        if known.all():
            break
        total = np.zeros_like(colour)
        count = np.zeros(known.shape, np.float32)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):  # wrapping round, as a repeated texture does
                near = np.roll(known, (dy, dx), (0, 1))
                total += np.roll(colour, (dy, dx), (0, 1)) * near[..., None]
                count += near
        reached = ~known & (count > 0)
        colour[reached] = total[reached] / count[reached][:, None]
        known = known | reached
    colour[~known] = average
    pixels[..., :3] = np.rint(colour)
    return Image.fromarray(pixels)
