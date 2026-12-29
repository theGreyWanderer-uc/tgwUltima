"""Films that are files of their own (``titan._video``): any picture in any order, the sound that
goes with them, and what is written of them."""

from __future__ import annotations

import io
import wave
from pathlib import Path

import pytest

from tests.moving_fixtures import video
from titan._config import load_config
from titan._video import Video, film_set
from titan.errors import InvalidDataError

GREYS = [16 + 5 * n for n in range(40)]
"""Of each picture of a film: far enough apart to tell them after compression."""


def _grey(film: Video, number: int) -> int:
    picture = film.image(number)
    assert (picture.mode, picture.size) == ("RGBA", (64, 48))
    red, _green, _blue, alpha = picture.getpixel((30, 20))
    assert alpha == 255
    return red


def _is_picture(film: Video, number: int) -> bool:
    return abs(_grey(film, number) - GREYS[number]) <= 2


@pytest.fixture
def film(tmp_path: Path) -> Path:
    return video(tmp_path / "intro.dat", GREYS)


def test_every_picture_in_any_order(film: Path) -> None:
    opened = Video(film)
    count = len(opened.times)
    assert count == len(GREYS)
    orders = (
        range(count),
        reversed(range(count)),
        [n * 17 % count for n in range(count)],
        [39, 0, 39, 13, 13, 12, 24, 23, 25, 11, 1],
    )
    for order in orders:
        assert [n for n in order if not _is_picture(opened, n)] == []


def test_the_times_add_up_to_the_length(film: Path) -> None:
    """Thirty pictures a second aren't whole milliseconds; the sound would run away."""
    opened = Video(film)
    assert set(opened.times) == {33, 34}
    assert sum(opened.times) == round(len(GREYS) * 1000 / 30)
    assert opened.details == {
        "pictures": 40,
        "pictures_per_second": 30.0,
        "video": "MPEG-1 video",
        "sound": "MP2 (MPEG audio layer 2), 44,100 Hz, stereo",
    }


def test_the_sound(film: Path, tmp_path: Path) -> None:
    sound = Video(film).sound()
    assert sound.extension == "wav"
    with wave.open(io.BytesIO(sound.data)) as wav:
        shape = wav.getnchannels(), wav.getsampwidth(), wav.getframerate()
        assert shape == (2, 2, 44100)
        assert wav.getnframes() / 44100 == pytest.approx(40 / 30, abs=0.06)
        assert max(wav.readframes(wav.getnframes())) > 0
    assert not Video(video(tmp_path / "silent.dat", GREYS[:3], sound=False)).has_sound


@pytest.mark.parametrize("left", [0.9, 0.96, 0.99])
def test_a_film_that_is_cut_off(film: Path, left: float) -> None:
    """Its last pictures are missing, and all it says to have are there."""
    data = film.read_bytes()
    film.write_bytes(data[: int(len(data) * left)])
    opened = Video(film)
    count = len(opened.times)
    assert 20 < count <= 40
    looks = [_grey(opened, n) for n in range(count)]
    assert looks == sorted(set(looks))
    assert [_grey(opened, n) for n in reversed(range(count))] == looks[::-1]
    assert opened.sound().data


def test_a_film_with_damage_goes_on_after_it(film: Path) -> None:
    data = bytearray(film.read_bytes())
    middle = len(data) // 2
    data[middle : middle + 300] = b"\xff" * 300
    film.write_bytes(data)
    opened = Video(film)
    assert len(opened.times) > 30
    for number in range(len(opened.times)):
        opened.image(number)
    assert _grey(opened, len(opened.times) - 1) == pytest.approx(GREYS[-1], abs=2)


def test_mpeg_1_is_written_as_it_is(film: Path, tmp_path: Path) -> None:
    written = Video(film).write(tmp_path / "00_What. A film")
    assert written.name == "00_What. A film.mpg"
    assert written.read_bytes() == film.read_bytes()


def test_others_are_converted(tmp_path: Path) -> None:
    source = Video(video(tmp_path / "film.avi", GREYS))
    written = source.write(tmp_path / "film")
    assert written.name == "film.mp4"
    made = Video(written)
    assert made.times[:-1] == source.times[:-1]
    assert [n for n in range(40) if abs(_grey(made, n) - GREYS[n]) > 3] == []
    lengths = [len(each.sound().data) / 4 / 44100 for each in (source, made)]
    assert lengths[0] == pytest.approx(lengths[1], abs=0.06)


def test_a_film_is_let_go_with_its_animation(film: Path) -> None:
    animation = film_set([(4, "Introduction", film)]).read(4, 0)
    assert animation.picture(5).size == (64, 48)
    assert animation.sound is not None and animation.video is not None
    del animation
    film.unlink()  # Windows keeps a file that is open


def test_what_is_no_film(film: Path, tmp_path: Path) -> None:
    broken = tmp_path / "broken.dat"
    broken.write_bytes(b"Lynn's diary. " * 500)
    with pytest.raises(InvalidDataError, match="broken.dat isn't a film"):
        Video(broken)
    with pytest.raises(InvalidDataError, match="only.dat has no pictures"):
        Video(video(tmp_path / "only.dat", []))
    with pytest.raises(FileNotFoundError):
        Video(tmp_path / "none.dat")


PICTURES = {
    "ambush.dat": 1776,
    "armageddon.dat": 966,
    "column.dat": 3068,
    "goodendgame.dat": 8238,
    "intro.dat": 6112,
    "maelstrom.dat": 552,
    "moongate.dat": 1210,
    "prison.dat": 676,
    "pyros.dat": 1336,
    "raven.dat": 1844,
    "samhayne.dat": 2396,
    "skarabrae.dat": 552,
    "intro.bik": 2584,
}
"""How many pictures ffmpeg gives of each of the games' films."""


@pytest.mark.parametrize("game_id, folder", [("u9", "Movies"), ("uo", "Music")])
def test_the_games_films(game_id: str, folder: str) -> None:
    base = load_config().get(game_id, {}).get("game", {}).get("base")
    inside = Path(base) / folder if base else None
    paths = sorted(inside.iterdir()) if inside and inside.is_dir() else []
    paths = [path for path in paths if path.name.casefold() in PICTURES]
    if not paths:
        pytest.skip("the game isn't here")
    for path in paths:
        opened = Video(path)
        count = len(opened.times)
        assert count == PICTURES[path.name.casefold()], path.name
        assert opened.has_sound
        near = count // 3
        straight = [opened.image(near + n).tobytes() for n in range(3)]
        opened.image(count - 1)
        assert opened.image(near + 2).tobytes() == straight[2]
