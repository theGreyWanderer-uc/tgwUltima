"""The games' fonts: ``titan.pictures.Font``, each game's list of them
(``titan._meta.list_pictures`` with the subject ``fonts``), the readers of their files and the
commands every game has for them."""

from __future__ import annotations

import csv
import json
import struct
from pathlib import Path
from typing import Optional

import numpy as np
import pytest
from PIL import Image

from tests.md_fixtures import martian_library
from tests.test_dungeon_siege import make_tank
from tests.test_palette_list import _vga
from tests.test_palette_list import workspace as workspace
from tests.test_pictures import (
    GAMES,
    _configured as _with_pictures,
    _lzw,
    _options,
    _run,
    _u7_file,
)
from tests.test_u9_texture import _build_entry
from titan import _meta, _results
from titan._font_list import character_name, line_height, stencil
from titan.errors import InvalidDataError
from titan.flex import FlexArchive
from titan.pictures import (
    ColorTable,
    Font,
    Frame,
    Picture,
    export_pictures,
    font_sheet,
)
from titan.u5laz.lazarus import GAME_FILES, LAZARUS_FILES
from titan.u6.font import U6FontError, U6StoryFont
from titan.u7.shape import U7Shape
from titan.u8.shape import U8Shape
from titan.u9.flx_writer import write_flx
from titan.u9.picture_list import FONTS
from titan.uo.font import UOUnicodeFont
from titan.uw2.font import UW2Font

LETTER = np.array([[1, 0, 1], [1, 1, 1]], np.uint8)
"""The letter A of every font here."""
A, SPACE = ord("A"), ord(" ")


# -- titan.pictures.Font ---------------------------------------------------------------------


def _made_up(damaged: int = 0) -> Font:
    """A is 3x2 on the line, g 2x3 with a row below it, and é has a code of its own."""

    def draw(code: int, _palette: Optional[ColorTable]) -> list[Frame]:
        if code == damaged:
            raise struct.error("too short")
        size, anchor = {A: ((3, 2), (0, 2)), 103: ((2, 3), (1, 2)), 5: ((1, 1), None)}[
            code
        ]
        return [Frame(Image.new("RGBA", size, (255, 255, 255, 255)), anchor)]

    names = [Picture(5, "é"), Picture(A, "A"), Picture(103, "g")]
    return Font(
        names, draw, height=4, advance=lambda code: 5 if code == A else 2, space=3
    )


def test_a_text_is_as_large_as_it_needs_to_be() -> None:
    font = _made_up()
    assert font.write("A").size == (3, 2)
    assert font.write("g").size == (2, 3)
    assert font.write("Ag").size == (5 - 1 + 2, 3)  # the g starts left of its place
    assert font.write("A A").size == (5 + 3 + 3, 2)  # the font has no space
    assert font.write("A?A").size == font.write("A A").size
    assert font.write("A\ng").size == (4, 4 + 3)
    assert font.write("").getbbox() is None and font.write("  ").getbbox() is None
    assert (font.code("é"), font.code("A"), font.code("€")) == (5, A, ord("€"))
    pixels = np.asarray(font.write("é"))
    assert pixels.shape[:2] == (1, 1) and pixels[0, 0].tolist() == [255] * 4


def test_a_font_is_exported_with_where_each_character_goes(tmp_path: Path) -> None:
    font = _made_up()
    files = export_pictures(font, tmp_path / "each", scale=2)
    assert [file.name for file in files] == [
        "0005.png", "0065.png", "0103.png", "pictures.csv",
    ]  # fmt: skip
    with Image.open(files[1]) as image:
        assert image.size == (6, 4)
    files = export_pictures(font, tmp_path / "sheet", [A, 103], sheet=True)
    assert [file.name for file in files] == ["font.png", "pictures.csv"]
    with Image.open(files[0]) as image:
        assert image.size == (3 + 1 + 3, 3)
    with files[1].open(encoding="utf-8", newline="") as stream:
        rows = [tuple(row.values()) for row in csv.DictReader(stream)]
    assert rows == [
        ("font.png", "65", "A", "0", "0", "3", "2", "0", "2", "5"),
        ("font.png", "103", "g", "4", "0", "2", "3", "1", "2", "2"),
    ]


def test_a_damaged_character_doesnt_stop_the_others(tmp_path: Path) -> None:
    damaged: list[int] = []
    font = _made_up(damaged=A)

    def report(picture: Picture, _error: InvalidDataError) -> None:
        damaged.append(picture.index)

    files = export_pictures(font, tmp_path, report=report)
    assert [file.name for file in files] == ["0005.png", "0103.png", "pictures.csv"]
    assert damaged == [A]
    assert export_pictures(font, tmp_path, [A], report=report) == []
    with pytest.raises(InvalidDataError):
        export_pictures(font, tmp_path)
    with pytest.raises(InvalidDataError):
        font.write("A")


def test_many_characters_make_a_sheet_about_as_wide_as_high() -> None:
    def font(count: int) -> Font:
        frame = Frame(Image.new("RGBA", (4, 4), (255, 0, 0, 255)))
        pictures = [Picture(code) for code in range(count)]
        return Font(
            pictures, lambda *_: [frame], height=4, advance=lambda _: 4, space=4
        )

    assert font_sheet(font(40))[0].size == (16 * 5 - 1, 3 * 5 - 1)
    assert font_sheet(font(900))[0].size == (30 * 5 - 1, 30 * 5 - 1)
    assert font_sheet(font(3))[0].size == (3 * 5 - 1, 4)
    assert font_sheet(font(0))[0].size == (1, 1)


def test_characters_are_named_by_what_they_stand_for() -> None:
    names = [character_name(code) for code in (A, SPACE, 7, 200, 0x3A9)]
    assert names == ["A", "space", "", "", "Ω"]
    assert (
        character_name(0x80, "cp1252") == "€" and character_name(0x81, "cp1252") == ""
    )
    assert line_height([(5, 5), (7, 5), (3, 8)]) == 8 + 2
    assert line_height([]) == 1
    assert np.array_equal(np.asarray(stencil(LETTER))[:, :, 3] > 0, LETTER)


# -- the readers -----------------------------------------------------------------------------


def _story_font() -> bytes:
    """Ultima VI's ``U6.SET``, unpacked: A, and a space without ink."""
    widths, starts = bytearray(256), [0] * 256
    widths[A], widths[SPACE] = 3, 2
    starts[A], starts[SPACE] = 0x304, 0x30A
    low, high = (bytes(start >> shift & 0xFF for start in starts) for shift in (0, 8))
    pixels = np.where(LETTER, 7, 1).astype(np.uint8).tobytes() + b"\1" * 4
    return bytes([2, 0, 7, 1]) + widths + low + high + pixels


def _packed_rows(ink: np.ndarray) -> bytes:
    return np.packbits(ink, axis=1).tobytes()


def _underworld_font() -> bytes:
    """``FONT*.SYS`` with the characters up to A; those without a width are spaces."""
    letters = b"\0\0\0" * A + _packed_rows(LETTER) + b"\3"
    return struct.pack("<6h", 1, 2, 4, 2, 1, 3) + letters


def _unicode_font() -> bytes:
    """``unifont.mul`` with A one pixel right of the pen and three down, and one, 9, that is
    said to be where the file ends."""
    offsets = np.zeros(0x10000, "<i4")
    letter = struct.pack("<bbBB", 1, 3, 3, 2) + _packed_rows(LETTER)
    offsets[A], offsets[0x3A9] = 0x40000, 0x40000
    offsets[9] = 0x40000 + len(letter)
    return offsets.tobytes() + letter


def test_the_story_font_of_ultima_vi() -> None:
    font = U6StoryFont(_story_font())
    assert (font.height, font.widths[A], font.widths[66]) == (2, 3, 0)
    assert np.array_equal(font.glyph_array(A), LETTER)
    assert not font.glyph_array(SPACE).any()
    with pytest.raises(U6FontError, match="lies outside"):
        U6StoryFont(_story_font()[:-6]).glyph_array(A)
    with pytest.raises(U6FontError, match="out of range"):
        font.glyph_array(256)
    for wrong in (b"\2\0\7\1", bytes(0x400)):
        with pytest.raises(U6FontError):
            U6StoryFont(wrong)


def test_a_font_of_the_underworlds() -> None:
    font = UW2Font(_underworld_font())
    assert (len(font), font.height, font.space) == (A + 1, 2, 4)
    assert np.array_equal(font.glyph_array(A), LETTER)
    assert (font.width(A), font.width(SPACE)) == (3, 4)
    for wrong in (b"\1\0", bytes(12), struct.pack("<6h", 1, 5, 4, 2, 1, 3)):
        with pytest.raises(InvalidDataError):
            UW2Font(wrong)


def test_a_unicode_font_of_ultima_online() -> None:
    font = UOUnicodeFont(_unicode_font())
    assert font.codes == [A, 0x3A9]  # not the one at the end
    assert font.metrics(A) == (1, 3, 3, 2)
    assert np.array_equal(font.glyph_array(A), LETTER)
    with pytest.raises(InvalidDataError, match="lies outside"):
        UOUnicodeFont(_unicode_font()[:-1]).glyph_array(A)
    with pytest.raises(InvalidDataError, match="too short"):
        UOUnicodeFont(b"\0" * 100)


# -- made-up installs ------------------------------------------------------------------------


def _letters(count: int = 91) -> list[Optional[np.ndarray]]:
    """What the shapes that are fonts have: a frame for each character, most a single pixel."""
    return [LETTER if code == A else None for code in range(count)]


def _u7_font() -> bytes:
    shape = U7Shape()
    for letter in _letters():
        frame = U7Shape.Frame()
        ink = np.zeros((1, 1), np.uint8) if letter is None else letter
        frame.height, frame.width = ink.shape
        frame.set_hotspot_from_top_left(0, ink.shape[0] - 1)
        frame.pixels = np.where(ink, 5, 255).astype(np.uint8)
        shape.frames.append(frame)
    return shape.to_bytes()


def _u8_font() -> bytes:
    shape = U8Shape()
    for letter in _letters():
        frame = U8Shape.Frame()
        ink = np.zeros((2, 4), np.uint8) if letter is None else letter
        frame.height, frame.width = ink.shape
        frame.xoff, frame.yoff = 0, 2
        frame.pixels = np.where(ink, 5, 255).astype(np.uint8)
        shape.frames.append(frame)
    return shape.to_bytes()


def _u9_font() -> bytes:
    """A texture with 224 frames, the first for the space, which is a single pixel."""
    frames = []
    for code in range(32, 256):
        ink = LETTER if code in (A, 0x80) else np.zeros((1, 1), np.uint8)
        pixels = np.where(ink, 0xFFFF, 0).astype("<u2").tobytes()
        height, width = ink.shape
        # Bit 8: the pixels have four bits of each colour and four of how solid they are.
        entry = _build_entry(
            width, height, 0, 0x100, pixels, anchor_x=3 if code == SPACE else 0,
            anchor_y=height,
        )  # fmt: skip
        frames.append(entry[24:])
    at, directory = 16 + 8 * len(frames), b""
    for frame in frames:
        directory += struct.pack("<2I", at, len(frame))
        at += len(frame)
    header = struct.pack("<HBBHHII", 3, 0, 0, 2, 0, len(frames), 0)
    return header + directory + b"".join(frames)


def _uo_fonts() -> bytes:
    """``fonts.mul``: ten fonts with an A and a space of four pixels."""
    pixels = np.where(LETTER, 0x7FFF, 0).astype("<u2").tobytes()
    glyphs = b"".join(
        bytes((3, 2, 0)) + pixels if code == A else bytes((4 * (code == SPACE), 0, 0))
        for code in range(32, 256)
    )
    return (b"\0" + glyphs) * 10


def _siege_font() -> bytes:
    """A texture of Dungeon Siege's with an A and a space. The last pixel of each on its first
    row is magenta; the bottom row comes first."""
    pixels = np.zeros((4, 8, 4), np.uint8)
    pixels[1:3, :3][LETTER != 0] = 255
    pixels[0, [2, 7]] = (255, 0, 255, 0)
    return b"ipaR8888" + struct.pack("<4H", 0, 1, 8, 4) + pixels[::-1].tobytes()


_SIEGE = """[t:font,n:b_gui_fnt_12p_fine-print] {
  texture = b_gui_fnt_12p_fine-print; height = 4; startrange = 65; endrange = 67;
}
[t:font,n:nowhere] { texture = not_there; height = 4; }"""


def _configured(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, dict, _meta.Flavor]:
    """The made-up install of ``tests/test_pictures.py``, with fonts."""
    found = _with_pictures(game_id, workspace, monkeypatch)
    base = workspace / "game"
    if game_id == "u5laz":
        make_tank(
            base / GAME_FILES["logic"][0],
            {
                "ui/fonts/fonts.gas": _SIEGE.encode(),
                "art/bitmaps/gui/fonts/b_gui_fnt_12p_fine-print.raw": _siege_font(),
            },
        )
        for name in ("britannia_logic", "lazarus_logic"):
            path = workspace / "lazarus" / "resources" / LAZARUS_FILES[name]
            make_tank(path, {"readme.txt": b"x"})
        return found[0], found[1], _meta.list_flavors(game_id, found[1])[0]
    letters = bytearray(1024)
    letters[A * 8 : A * 8 + 2] = _packed_rows(LETTER)
    if game_id == "u6":
        (base / "U6.CH").write_bytes(letters * 2)
        (base / "U6.SET").write_bytes(_lzw(_story_font()))
    elif game_id == "md":
        folder = base / "MARTIAN"
        (folder / "FONTS.LZC").write_bytes(martian_library([_story_font()]))
        items = [b"\1", b"\1", b"\1", bytes(letters)]
        (folder / "SYSTEM.LZC").write_bytes(martian_library(items))
    elif game_id == "se":
        folder = base / "SAVAGE"
        (folder / "SAVAGE.FNT").write_bytes(martian_library([_story_font()]))
        items = [b"\1", b"\1", b"\1", bytes(letters)]
        (folder / "SYSTEM.LZC").write_bytes(martian_library(items))
    elif game_id in ("uw1", "uw2"):
        for name in ("FONTBIG.SYS", "FONT5X6P.SYS"):
            (base / "DATA" / name).write_bytes(_underworld_font())
    elif game_id in ("u7bg", "u7si"):
        static, font = base / "STATIC", _u7_font()
        _u7_file(static / "FONTS.VGA", {0: font, 2: font})
        if game_id == "u7bg":
            menu = {3: font, 9: font}
        else:
            menu = {9: font, 26: _vga(9)}
            _u7_file(static / "FONT0000.VGA", {0: font})
        _u7_file(static / "MAINSHP.FLX", menu)
    elif game_id == "u8":
        archive = FlexArchive()
        archive.records = [_u8_font()] * 16
        archive.save(str(base / "ENGLISH" / "STATIC" / "U8FONTS.FLX"))
    elif game_id == "uo":
        (base / "fonts.mul").write_bytes(_uo_fonts())
        for name in ("unifont.mul", "unifont12.mul", "unifont20.mul", "unifont_x.mul"):
            (base / name).write_bytes(_unicode_font())
    else:
        textures = dict.fromkeys(FONTS, _u9_font())
        write_flx(base / "static" / "bitmap16.flx", textures, count=1100)
    return found


# game: key -> title, height of a line, room for a space, how far on A takes the pen
_NORMAL = ("Normal text", 8, 8, 8)
FOUND: dict[str, dict[str, tuple]] = {
    "u5laz": {"fine-print-12": ("Fine Print, 12 points", 4, 1, 3)},
    "u6": {
        "normal": _NORMAL,
        "runic": ("Runes and Gargish", 8, 8, 8),
        "story": ("The story at the start and the end", 2, 2, 3),
    },
    "md": {"story": ("Conversations and the story", 2, 2, 3), "normal": _NORMAL},
    "se": {"story": ("The story", 2, 2, 3), "normal": _NORMAL},
    "uw1": {"normal": ("Normal text", 2, 4, 3), "big": ("Big letters", 2, 4, 3)},
    "u7bg": {
        "font-0": ("Normal yellow", 2, 1, 1),
        "font-2": ("", 2, 1, 3),
        "menu": ("Main menu", 2, 1, 3),
        "guardian": ("The Guardian's words", 2, 1, 1),
    },
    "u7si": {
        "font-0": ("Normal yellow", 2, 1, 1),
        "font-2": ("", 2, 1, 3),
        "menu": ("Main menu", 2, 1, 4),
        "font0000": ("Normal yellow, second version", 2, 1, 1),
    },
    "u8": {f"font-{number}": ("", 2, 4, 3) for number in range(16)},
    "uo": {
        **{f"ascii-{number}": ("", 2, 4, 3) for number in range(10)},
        "unicode-0": ("Unicode, uncial", 5, 8, 5),
        "unicode-12": ("Unicode, runes, big", 5, 8, 5),
        "unicode-20": ("Unicode, 20", 5, 8, 5),
    },
    "u9": {f"font-{number}": (title, 2, 6, 4) for number, title in FONTS.items()},
}
FOUND["uw2"] = FOUND["uw1"]


def _fonts(flavor: _meta.Flavor, config: dict) -> list[_meta.PictureSetInfo]:
    return _meta.list_pictures(flavor, config, "fonts")


@pytest.mark.parametrize("game_id", GAMES)
def test_a_games_fonts_can_be_written_with(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _configured(game_id, workspace, monkeypatch)
    fonts = _fonts(flavor, config)
    assert _meta.has_pictures(game_id, "fonts")
    assert [info.key for info in fonts] == list(FOUND[game_id])
    assert len({info.title for info in fonts}) == len(fonts)
    palettes = {p.key for p in _meta.list_palettes(flavor, config)}
    for info in fonts:
        title, height, space, advance = FOUND[game_id][info.key]
        assert title in ("", info.title) and info.title
        assert (info.subject, info.noun) == ("fonts", "character")
        assert info.palette in ("", _meta.OWN_PALETTE, *palettes)
        assert info.args == {
            "picture_set": info.key, "numbers": "", "palette_name": "", "text": "",
        }  # fmt: skip
        font = info.open()
        assert isinstance(font, Font)
        assert font.picture(A).name == "A" and all(p.frames == 1 for p in font.pictures)
        facts = (font.height, font.advance(SPACE), font.advance(A))
        assert facts == (height, space, advance), info.key
        [frame] = font.frames(A)
        ink = np.asarray(frame.image.crop(frame.image.getbbox()))[:, :, 3] > 0
        assert ink.astype(int).tolist() == LETTER.tolist(), info.key
        width, high = frame.image.size
        assert font.write("A A").size == (advance + space + width, high)
        assert font.write("A\nA").size == (width, height + high)


def test_a_character_above_127_is_the_games_own_alphabets(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _configured("u9", workspace, monkeypatch)
    font = _fonts(flavor, config)[0].open()
    assert isinstance(font, Font)
    assert [(p.index, p.name) for p in font.pictures] == [(A, "A"), (0x80, "€")]
    assert font.write("€").size == font.write("A").size


def test_a_mods_fonts_go_over_the_games(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, base = _configured("u7bg", workspace, monkeypatch)
    patch = workspace / "game" / "mods" / "mymod" / "patch"
    patch.mkdir(parents=True)
    _u7_file(patch / "fonts.vga", {2: _u7_font(), 5: _u7_font()})
    mod = _meta.ModInfo("mymod", "My Mod", "mod", True, {"patch": patch})
    monkeypatch.setattr("titan.u7.mods.list_mods", lambda config, game_id: [mod])
    flavor = _meta.Flavor(
        "u7bg", "mod:mymod", "My Mod", "mod", base.install, "exult",
        args={"game": "bg", "mod": "mymod"},
    )  # fmt: skip
    found = {info.key: "From My Mod" in info.notes for info in _fonts(flavor, config)}
    assert found == {
        "font-0": False, "font-2": True, "font-5": True, "menu": False, "guardian": False,
    }  # fmt: skip


@pytest.mark.parametrize("game_id", GAMES)
def test_a_damaged_font(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It's listed when a front end opened the game, and damaged or gone since."""
    _, config, flavor = _configured(game_id, workspace, monkeypatch)
    for info in _fonts(flavor, config):
        data = info.path.read_bytes()
        info.path.write_bytes(b"\xff" * 5)
        with pytest.raises((InvalidDataError, OSError)):
            info.open().frames(A)
        info.path.unlink()
        left = [(other.key, other.path) for other in _fonts(flavor, config)]
        assert (info.key, info.path) not in left
        info.path.write_bytes(data)
        assert len(info.open())


def test_a_shape_without_enough_frames_is_no_font(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.test_pictures import _u7_shape

    _, config, flavor = _configured("u7bg", workspace, monkeypatch)
    _u7_file(workspace / "game" / "STATIC" / "FONTS.VGA", {0: _u7_shape(1, 2)})
    with pytest.raises(InvalidDataError, match="isn't a font"):
        _fonts(flavor, config)[0].open()


# -- the commands ----------------------------------------------------------------------------


@pytest.mark.parametrize("game_id", GAMES)
def test_the_commands_export_a_font_and_write_with_it(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """As a front end runs them, with the listed parameters."""
    config_path, config, flavor = _configured(game_id, workspace, monkeypatch)
    results = workspace / "results.json"
    monkeypatch.setenv(_results.RESULTS_ENV, str(results))
    info = _fonts(flavor, config)[0]
    font = info.open()
    assert isinstance(font, Font)
    path = _meta.picture_command(game_id, "fonts")
    assert path is not None and path[1] == "fontset-export"
    command = [*path, info.args["picture_set"], *_options(game_id)]

    def outputs(*options: str) -> list[Path]:
        result = _run(config_path, *command, *options)
        assert result.exit_code == 0, result.output
        assert info.title in result.output
        listed = json.loads(results.read_text(encoding="utf-8"))["outputs"]
        return [Path(name) for name in listed]

    folder, *files = outputs("--characters", "65")
    own = "/".join([*_options(game_id)[1:], info.key])
    assert folder.as_posix().endswith(f"/{path[0]}/exports/fontset-export/{own}")
    assert sorted(file.name for file in files) == ["0065.png", "pictures.csv"]
    with Image.open(folder / "0065.png") as image:
        assert image.tobytes() == font.frames(A)[0].image.tobytes()

    folder, *files = outputs("--text", r"A A\nA", "--scale", "2", "-o", "written")
    assert (folder.name, [file.name for file in files]) == ("written", ["text.png"])
    expected = font.write("A A\nA")
    with Image.open(files[0]) as image:
        assert image.size == (expected.width * 2, expected.height * 2)


def test_fonts_are_listed_as_text_and_json(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, _, _ = _configured("u6", workspace, monkeypatch)
    result = _run(config, "u6", "fontset-list")
    assert result.output.splitlines()[0].split() == ["Font", "Is"]
    assert "Runes and Gargish; U6.CH" in result.output
    result = _run(config, "u6", "fontset-list", "story")
    assert "2 characters" in result.output and "Width" in result.output
    document = json.loads(
        _run(config, "u6", "fontset-list", "STORY", "--format", "json").output
    )
    assert document["pictures"] == [
        {"index": SPACE, "name": "space", "frames": 1, "note": "", "advance": 2},
        {"index": A, "name": "A", "frames": 1, "note": "", "advance": 3},
    ]


def test_commands_say_what_is_wrong_with_a_font(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, _, _ = _configured("u7bg", workspace, monkeypatch)
    result = _run(config, "u7", "fontset-export", "nope")
    assert result.exit_code == 2 and "no font called" in result.output
    result = _run(config, "u7", "fontset-export", "font-0", "--characters", "66")
    assert result.exit_code == 2 and "there is no character 66" in result.output
    # A palette of the game's; the menu's own is not one to choose.
    out = ["--text", "A", "-o", "out", "--palette", "slot:0"]
    assert _run(config, "u7", "fontset-export", "font-0", *out).exit_code == 0
    (workspace / "game" / "STATIC" / "FONTS.VGA").unlink()
    (workspace / "game" / "STATIC" / "MAINSHP.FLX").unlink()
    result = _run(config, "u7", "fontset-export", "font-0")
    assert result.exit_code == 78 and "the game's fonts weren't found" in result.output
