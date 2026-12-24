"""Colours hidden under the holes of a texture (``titan._cutout``)."""

from __future__ import annotations

import numpy as np
from PIL import Image

from titan._cutout import clear_magenta_fringe, fill_hidden_colour


def test_holes_take_the_colour_of_what_is_near() -> None:
    image = Image.new("RGBA", (100, 4), (0, 0, 255, 0))
    image.paste((200, 0, 0, 255), (0, 0, 10, 4))
    image.paste((0, 200, 0, 255), (50, 0, 60, 4))
    filled = np.asarray(fill_hidden_colour(image))
    assert filled[0, 12].tolist() == [200, 0, 0, 0]
    assert filled[0, 48].tolist() == [0, 200, 0, 0]
    assert filled[0, 99].tolist() == [200, 0, 0, 0]  # the texture repeats
    assert filled[0, 30].tolist() == [100, 100, 0, 0]  # out of reach: the average
    assert np.array_equal(filled[..., 3], np.asarray(image)[..., 3])


def test_nothing_to_fill_or_to_fill_it_with() -> None:
    for alpha in (0, 255):
        image = Image.new("RGBA", (4, 4), (1, 2, 3, alpha))
        assert fill_hidden_colour(image).tobytes() == image.tobytes()


def _snow(*spots: tuple[int, int]) -> Image.Image:
    image = Image.new("RGBA", (12, 4), (220, 220, 230, 255))
    image.paste((24, 40, 24, 0), (0, 0, 4, 4))
    for spot in spots:
        image.putpixel(spot, (246, 8, 246, 255))  # 30, 1, 30 of 31
    return image


def test_leftover_magenta_round_a_hole_becomes_part_of_it() -> None:
    cleared = clear_magenta_fringe(_snow((4, 1), (5, 1), (4, 2)))
    alpha = np.asarray(cleared)[..., 3]
    assert (alpha[1, 4], alpha[1, 5], alpha[2, 4]) == (0, 0, 0)
    assert np.count_nonzero(alpha == 0) == 16 + 3


def test_pink_art_stays() -> None:
    window = _snow((4, 1), (8, 1))  # as much away from the hole as beside it
    assert clear_magenta_fringe(window).tobytes() == window.tobytes()
    whole = Image.new("RGBA", (4, 4), (255, 0, 255, 255))  # no hole at all
    assert clear_magenta_fringe(whole).tobytes() == whole.tobytes()
    purple = _snow()
    purple.putpixel((4, 1), (120, 40, 130, 255))
    assert clear_magenta_fringe(purple).tobytes() == purple.tobytes()
