"""The films in Ultima VII's introductions and endings: ``titan._flic`` and the files that hold
them, ``titan.u7.scene_parts``."""

from __future__ import annotations

import hashlib
import logging
import struct
from pathlib import Path

import numpy as np
import pytest

from tests.moving_fixtures import (
    flic,
    flic_change,
    flic_colors,
    flic_pixels,
    u7_scenes,
)
from titan._config import load_config
from titan._film import Film
from titan._flic import mended, read_film
from titan.errors import InvalidDataError
from titan.u7.scene_parts import FILM, RECORDING, read_scene_parts
from titan.u7.shape_archive import find_archive

RED, GREEN, BLUE = (255, 0, 0), (0, 255, 0), (0, 0, 255)
COLORS = flic_colors(0, (63, 0, 0), (0, 63, 0))
ODD = flic_pixels(*[bytes(3)] * 3)  # 15 bytes
EVEN = flic_pixels(*[bytes(3)] * 2)
FIRST_PICTURE = 128


def _pixels_block(data: bytes) -> tuple[int, int]:
    """Where the first picture's second block is, and the length it says it has."""
    at = FIRST_PICTURE + 16
    at += struct.unpack_from("<I", data, at)[0]
    return at, struct.unpack_from("<I", data, at)[0]


def _shown(film: Film) -> list[list[list[tuple[int, ...]]]]:
    pictures = [np.asarray(film.image(n).convert("RGB")) for n in range(len(film))]
    return [[[tuple(map(int, c)) for c in row] for row in p] for p in pictures]


# -- the length that counts a byte too many ----------------------------------------------


def test_only_the_wrong_length_is_put_right(caplog: pytest.LogCaptureFixture) -> None:
    data = flic([COLORS, ODD], [flic_change(0, 0, b"\1")])
    before = bytes(data)
    with caplog.at_level(logging.DEBUG, "titan._flic"):
        good = mended(data)
    at, length = _pixels_block(data)
    assert data == before  # what was given stays as it is
    assert _pixels_block(good) == (at, length - 1)
    assert good[:at] + data[at : at + 4] + good[at + 4 :] == data
    assert [record.getMessage() for record in caplog.records] == [
        f"FLIC film: the first picture's pixels say they take {length} bytes; "
        f"read as {length - 1}"
    ]
    caplog.clear()
    assert mended(good) is good and not caplog.records  # and not a second time


@pytest.mark.parametrize("kind", [0xAF11, 0xAF12])
@pytest.mark.parametrize("pixels", [ODD, EVEN])
def test_a_proper_film_stays_as_it_is(
    kind: int, pixels: tuple[int, bytes], caplog: pytest.LogCaptureFixture
) -> None:
    size = 3, 3 if pixels is ODD else 2
    data = flic([COLORS, pixels], [], size=size, kind=kind, first_is_whole=True)
    with caplog.at_level(logging.DEBUG, "titan._flic"):
        assert mended(data) is data
        film, _time = read_film(data)
        assert _shown(film) == [[[RED] * 3] * size[1]] * 2
    assert not caplog.records


@pytest.mark.parametrize("more", [1, 2, 100])
def test_any_other_wrong_length_is_left_to_pillow(more: int) -> None:
    data = bytearray(flic([COLORS, ODD], [flic_change(0, 0, b"\1")]))
    at, length = _pixels_block(bytes(data))
    struct.pack_into("<I", data, at, length + more)
    assert mended(bytes(data)) == data
    film, _time = read_film(bytes(data))
    try:
        first, _second = _shown(film)
    except InvalidDataError as error:
        assert str(error) == "picture 0 of the film is damaged"
    else:  # newer Pillow reads past a length that is a little too long
        assert more < 100 and first == [[RED] * 3] * 3


# -- pictures, colours and time ----------------------------------------------------------


def test_each_picture_changes_the_one_before() -> None:
    film, _time = read_film(
        flic(
            [COLORS, ODD],
            [flic_change(0, 1, b"\1")],
            [],
            [flic_change(2, 0, b"\1\1"), flic_change(0, 1, b"\0")],
        )
    )
    r, g = RED, GREEN
    second = [[r, g, r], [r, r, r], [r, r, r]]
    last = [[r, r, r], [r, r, r], [g, g, r]]
    assert _shown(film) == [[[r] * 3] * 3, second, second, last]


def test_colours_change_with_the_picture_that_sets_them() -> None:
    film, _time = read_film(
        flic(
            [COLORS, ODD],
            [flic_colors(0, (0, 0, 63))],
            [flic_colors(1, (128, 128, 128), kind=4), flic_change(0, 0, b"\1")],
        )
    )
    corners = [picture[0][:2] for picture in _shown(film)]
    assert corners == [[RED, RED], [BLUE, BLUE], [(128, 128, 128), BLUE]]


@pytest.mark.parametrize(
    ("kind", "speed", "time"), [(0xAF11, 7, 100), (0xAF11, 5, 71), (0xAF12, 40, 40)]
)
def test_speed_counts_seventieths_or_thousandths(
    kind: int, speed: int, time: int
) -> None:
    data = flic([COLORS, ODD], speed=speed, kind=kind)
    assert read_film(data)[1] == time


# -- damage ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("at", "value", "said"),
    [
        (4, 0x1234, "not a FLIC film"),
        (6, 0, "not a FLIC film"),
        (8, 0, "not a FLIC film"),
        (10, 0, "not a FLIC film"),
        (6, 9, "the film has 3 pictures of 9"),
        (FIRST_PICTURE + 4, 0xF100, "doesn't start with a picture"),
    ],
)
def test_a_wrong_header_is_refused(at: int, value: int, said: str) -> None:
    data = bytearray(flic([COLORS, ODD], []))
    struct.pack_into("<H", data, at, value)
    with pytest.raises(InvalidDataError, match=said):
        read_film(bytes(data))


def test_a_film_that_is_cut_off_is_refused() -> None:
    data = flic([COLORS, ODD], [])
    for length in (0, 10, 130, len(data) - 1):
        with pytest.raises(InvalidDataError):
            read_film(data[:length])


# -- the files they are in ---------------------------------------------------------------


def test_a_part_has_a_name_and_its_place_among_all_parts() -> None:
    one, two = flic([COLORS, ODD]), flic([COLORS, EVEN], size=(3, 2))
    data = u7_scenes(
        (b"FLIC", b"castle", one),
        (b"VOCF", b"thndr", b"odd"),
        (b"FLIC", b"sanctum1", two),
    )
    films = {0: ("castle", one), 2: ("sanctum1", two)}
    assert read_scene_parts(data, FILM) == films
    assert read_scene_parts(data, RECORDING) == {1: ("thndr", b"odd")}
    with pytest.raises(InvalidDataError, match="part 2 of the scenes is cut off"):
        read_scene_parts(data[:-1], FILM)
    with pytest.raises(InvalidDataError, match="not a file of scenes"):
        read_scene_parts(b"NONE" + data[4:], FILM)


REAL = {
    "flic1": ("198a0a214107418d", 204, 100, True, "8c2b365dbbc8dfcd"),
    "flic2": ("170ff7948b90d375", 51, 100, False, "e574b32ab249222a"),
    "flic3": ("8704f170d6380c8b", 8, 100, False, "9e19a186c7910da9"),
    "lblogo": ("ef6939bdd65fc7c3", 1, 71, False, "7d5d5ed926b07296"),
    "castle": ("4e34527cc89d03aa", 3, 71, False, "cf4361d027b11fa0"),
    "sanctum1": ("18ecce324f3d453d", 81, 128, True, "dd6cad74bc206ad7"),
    "sanctum2": ("7c389f52e2bafdad", 61, 71, True, "a158a6b83107a3a6"),
    "sanctum3": ("ae4ca1540e39ab24", 40, 85, False, "2ee5a6d5ec74e4ed"),
    "ship1": ("27659898388d8ab3", 61, 128, True, "724fcdfd116749a4"),
    "ship2": ("8298a3863727f46c", 61, 114, False, "6092970858befe87"),
    "pil1": ("c3571c1fa1b602d5", 61, 71, True, "a7a60b2e650ea7fd"),
    "u72_logo": ("bea415a2622bcdc0", 1, 71, True, "1bacafe02fd7d720"),
    "avfloat": ("98a51bed95c93dca", 61, 71, False, "c6e46d24f85e758d"),
    "snake1": ("82d8adaac65c37f3", 156, 114, True, "2a0fb81ec94f2996"),
    "snake2": ("f5688554db723a6c", 4, 142, False, "43755ff3eacec544"),
    "avfar": ("1a312ad3c579effd", 61, 71, True, "ca60883454db8cef"),
    "avgrab": ("8e1d804f15a3f444", 121, 71, False, "fef6f0ec753c0f3b"),
}
"""Each film of the games: its SHA-256, pictures, milliseconds a picture, whether its length is
put right, and the SHA-256 of all its pictures in RGB, which are the ones ffmpeg gives."""


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:16]


@pytest.mark.parametrize(
    ("game_id", "file", "count"),
    [("u7bg", "ENDGAME.DAT", 3), ("u7si", "INTRO.DAT", 14)],
)
def test_the_games_films(game_id: str, file: str, count: int) -> None:
    base = load_config().get(game_id, {}).get("game", {}).get("base")
    path = find_archive(Path(base) / "STATIC", file) if base else None
    if path is None:
        pytest.skip(f"{file} of the game isn't here")
    data = path.read_bytes()
    films = read_scene_parts(data, FILM)
    known = {
        name: film
        for name, film in films.values()
        if name in REAL and _sha(film) == REAL[name][0]
    }
    if len(known) != count:
        pytest.skip(f"another version of {file}")
    for name, stored in known.items():
        _source, pictures, time, is_mended, expected = REAL[name]
        assert (mended(stored) is not stored) == is_mended, name
        film, milliseconds = read_film(stored)
        assert (len(film), milliseconds) == (pictures, time), name
        shown = hashlib.sha256()
        for number in range(len(film)):
            picture = film.image(number)
            assert picture.size == (320, 200)
            shown.update(picture.convert("RGB").tobytes())
        assert shown.hexdigest()[:16] == expected, name
    assert path.read_bytes() == data
