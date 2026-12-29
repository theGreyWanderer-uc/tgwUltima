"""Remaster an artificial Dungeon Siege font without game data."""

import json
from pathlib import Path
import struct

import numpy as np
from PIL import Image
import pytest
from typer.testing import CliRunner

import titan
from titan import cli
from titan.dungeon_siege.font_remaster import read_stock_font, remaster_font
from titan.dungeon_siege.raw import decode_raw
from titan.errors import EXIT_CODES, InvalidDataError

FONT = Path(titan.__file__).parent / "fonts" / "bundled" / "dosVga437-win.ttf"


def _write_raw(path: Path, pixels: np.ndarray) -> Path:
    """``pixels`` in visual order, BGRA."""
    height, width = pixels.shape[:2]
    path.write_bytes(
        struct.pack("<8s4H", b"ipaR8888", 0, 1, width, height) + pixels[::-1].tobytes()
    )
    return path


@pytest.fixture
def stock(tmp_path: Path) -> Path:
    """224 cells, 8 wide and 13 tall, each with one column of ink on rows 3-9."""
    pixels = np.zeros((128, 256, 4), np.uint8)
    for y in range(0, 7 * 13, 13):
        pixels[y, 7::8] = (255, 0, 255, 0)
        pixels[y + 3 : y + 10, 1::8] = (120, 180, 240, 255)  # BGRA
    return _write_raw(tmp_path / "test.raw", pixels)


def test_font_remaster_help():
    result = CliRunner().invoke(cli.app, ["u5laz", "font-remaster", "--help"])
    assert result.exit_code == 0
    for option in (
        "--font",
        "--glyph-dir",
        "--scale",
        "--output-dir",
        "--fonts-gas",
        "--line-height",
        "--first-char",
        "--cap-height",
        "--baseline",
    ):
        assert option in result.stdout


def test_reads_layout_from_the_stock_font(stock):
    base = read_stock_font(stock)
    assert (base.height, len(base.cells), base.background) == (13, 224, (0, 0, 0))
    assert (base.cap_height, base.small_height, base.baseline) == (7, 7, 10)
    assert base.small_caps
    assert min(base.cells) == 32 and max(base.cells) == 255


def test_font_remaster_round_trip(stock, tmp_path):
    work = tmp_path / "work"
    args = ["u5laz", "font-remaster", str(stock), "-o", str(work)]
    runner = CliRunner()
    result = runner.invoke(cli.app, [*args, "--font", str(FONT)])
    assert result.exit_code == 0, result.output
    assert "512x256, line height 26" in result.output
    glyphs = work / "glyphs"
    assert len(list(glyphs.glob("*.png"))) == 224
    assert (work / "preview.png").is_file()
    target = work / stock.name
    draft = target.read_bytes()
    result = runner.invoke(cli.app, [*args, "--glyph-dir", str(glyphs)])
    assert result.exit_code == 0, result.output
    assert target.read_bytes() == draft

    # H is the ninth glyph of band two. Keep one pixel of ink on visual row 6.
    mask = Image.new("L", (16, 26))
    mask.putpixel((4, 6), 255)
    mask.save(glyphs / "48.png")
    with pytest.raises(InvalidDataError, match="Preserving"):
        remaster_font(stock, work, font=FONT)
    remaster_font(stock, work, glyph_dir=glyphs)
    atlas = np.asarray(decode_raw(target.read_bytes()))[::-1]
    assert atlas.shape == (256, 512, 4)
    assert tuple(atlas[32, 132]) == (240, 180, 120, 255)
    assert np.count_nonzero(atlas[26:52, 128:144, 3]) == 1
    markers = np.all(atlas == [255, 0, 255, 0], axis=2)
    assert markers.sum() == 224
    assert markers[: 7 * 26 : 26, 15::16].all()


def test_font_remaster_at_scale_three(stock, tmp_path):
    result = remaster_font(stock, tmp_path / "x3", scale=3, font=FONT)
    assert (result.size, result.line_height) == ((768, 384), 39)
    with Image.open(result.glyphs / "48.png") as mask:
        assert mask.size == (24, 39)
    atlas = np.asarray(decode_raw(result.target.read_bytes()))[::-1]
    markers = np.all(atlas == [255, 0, 255, 0], axis=2)
    assert markers.sum() == 224
    assert markers[: 7 * 39 : 39, 23::24].all()
    out = tmp_path / "x3-rebuilt"
    rebuilt = remaster_font(stock, out, scale=3, glyph_dir=result.glyphs)
    assert rebuilt.target.read_bytes() == result.target.read_bytes()


def test_other_layouts(tmp_path):
    """10-row cells starting at H, lowercase with ascenders, a coloured background."""
    pixels = np.zeros((32, 64, 4), np.uint8)
    pixels[:, :, :3] = (9, 8, 7)  # BGR
    for y in (0, 10, 20):
        pixels[y, 5::6] = (255, 0, 255, 0)
    first = ord("H")
    for char, top in (("H", 1), ("a", 3), ("b", 1)):
        index = ord(char) - first
        y, x = 10 * (index // 10), 6 * (index % 10)
        pixels[y + top : y + 8, x + 1] = (200, 200, 200, 255)
    stock = _write_raw(tmp_path / "other.raw", pixels)
    base = read_stock_font(stock, first_char=first)
    assert (base.height, len(base.cells), base.background) == (10, 30, (7, 8, 9))
    assert (base.cap_height, base.small_height, base.baseline) == (7, 5, 8)
    assert not base.small_caps
    result = remaster_font(stock, tmp_path / "out", font=FONT, first_char=first)
    assert (result.size, result.line_height) == ((128, 64), 20)
    with Image.open(result.glyphs / "61.png") as mask:
        _, top, _, bottom = mask.getbbox()
        assert bottom - top == 10
    atlas = np.asarray(decode_raw(result.target.read_bytes()))[::-1]
    assert tuple(atlas[62, 0]) == (7, 8, 9, 0)  # below the last row of cells


def test_font_remaster_rejects_bad_masks_and_layout(stock, tmp_path):
    work = tmp_path / "out"
    glyphs = work / "glyphs"
    with pytest.raises(InvalidDataError, match="separate"):
        remaster_font(stock, tmp_path, font=FONT)
    with pytest.raises(InvalidDataError, match="Scale"):
        remaster_font(stock, work, scale=1, font=FONT)
    remaster_font(stock, work, font=FONT)
    raw = (work / stock.name).read_bytes()
    first = glyphs / "20.png"
    for mask, message in [
        (Image.new("L", (15, 26)), "16x26"),
        (Image.new("L", (16, 26), 128), "black and white"),
        (Image.new("L", (16, 26), 255), "top-right"),
        (Image.new("RGBA", (16, 26)), "opaque"),
    ]:
        mask.save(first)
        with pytest.raises(InvalidDataError, match=message):
            remaster_font(stock, work, glyph_dir=glyphs)
    first.unlink()
    with pytest.raises(InvalidDataError, match="20.png"):
        remaster_font(stock, work, glyph_dir=glyphs)
    assert (work / stock.name).read_bytes() == raw
    with pytest.raises(InvalidDataError, match="run past 255"):
        read_stock_font(stock, first_char=33)
    pixels = np.zeros((128, 256, 4), np.uint8)
    pixels[0, 7] = pixels[13, 7] = pixels[30, 7] = (255, 0, 255, 0)
    with pytest.raises(InvalidDataError, match="evenly spaced"):
        read_stock_font(_write_raw(tmp_path / "uneven.raw", pixels))
    stock.write_bytes(stock.read_bytes()[:16] + bytes(256 * 128 * 4))
    with pytest.raises(InvalidDataError, match="no font markers"):
        remaster_font(stock, work, glyph_dir=glyphs)


def test_scan_ignores_stray_magenta_and_reads_marker_rgb(tmp_path):
    pixels = np.zeros((32, 64, 4), np.uint8)
    pixels[::10, 7::8] = (255, 0, 255, 64)
    pixels[19, 0] = (255, 0, 255, 0)
    pixels[2:8, 2] = (255, 255, 255, 255)
    stock = _write_raw(tmp_path / "partial.raw", pixels)
    base = read_stock_font(stock, first_char=65)
    assert base.height == 10 and len(base.cells) == 32
    assert base.cells[96][2].shape == (10, 8, 4)
    assert base.cells[65][2][0, -1, 3] == 0
    result = remaster_font(stock, tmp_path / "work", first_char=65, font=FONT)
    atlas = np.asarray(decode_raw(result.target.read_bytes()))[::-1]
    assert len(atlas) >= 80
    markers = np.all(atlas[:, :, :3] == (255, 0, 255), axis=2)
    assert markers.sum() == 32 and markers[:80:20, 15::16].all()
    rebuilt = remaster_font(
        stock, tmp_path / "again", first_char=65, glyph_dir=result.glyphs
    )
    assert rebuilt.target.read_bytes() == result.target.read_bytes()


def test_numbers_from_fonts_gas_and_explicit_metrics(tmp_path):
    pixels = np.zeros((16, 80, 4), np.uint8)
    pixels[0, 7::8] = (255, 0, 255, 0)
    pixels[2:9, 1::8] = (255, 255, 255, 255)
    stock = _write_raw(tmp_path / "digits.raw", pixels)
    gas = tmp_path / "fonts.gas"
    gas.write_text(
        "[t:font,n:counter] { texture = DIGITS; height = 11; startrange = 48; endrange = 58; }"
    )
    work = tmp_path / "digits"
    result = CliRunner().invoke(
        cli.app,
        [
            "u5laz",
            "font-remaster",
            str(stock),
            "--fonts-gas",
            str(gas),
            "--font",
            str(FONT),
            "-o",
            str(work),
        ],
    )
    assert result.exit_code == 0, result.output
    assert "line height 22" in result.output
    assert sorted(p.stem for p in (work / "glyphs").glob("*.png")) == [
        f"{n:02X}" for n in range(48, 58)
    ]
    base = read_stock_font(stock, first_char=48, line_height=11)
    assert (base.cap_height, base.baseline) == (7, 9)
    other = read_stock_font(
        stock, first_char=48, line_height=11, cap_height=5, baseline=8
    )
    assert (other.cap_height, other.baseline) == (5, 8)
    rebuilt = remaster_font(
        stock,
        tmp_path / "rebuilt",
        first_char=48,
        line_height=11,
        glyph_dir=work / "glyphs",
    )
    assert rebuilt.target.read_bytes() == (work / stock.name).read_bytes()


def test_antialiased_stock_fallback_can_be_rebuilt(tmp_path):
    # CP1252 undefined bytes are preserved from the stock texture.
    pixels = np.zeros((10, 8, 4), np.uint8)
    pixels[0, -1] = (255, 0, 255, 255)
    pixels[2:5, 1, 3] = [25, 128, 220]
    stock = _write_raw(tmp_path / "symbol.raw", pixels)
    result = remaster_font(stock, tmp_path / "work", first_char=129, font=FONT)
    with Image.open(result.glyphs / "81.png") as mask:
        assert set(np.unique(np.asarray(mask))) == {0, 255}
        assert mask.getpixel((15, 0)) == 0
    rebuilt = remaster_font(
        stock, tmp_path / "again", first_char=129, glyph_dir=result.glyphs
    )
    assert rebuilt.target.read_bytes() == result.target.read_bytes()


def test_scale_and_input_guards(stock, tmp_path):
    for opts in (
        {"scale": 100000},
        {"scale": 64},
        {"first_char": -1},
        {"line_height": 0},
        {"baseline": 14},
        {"cap_height": 12},
    ):
        with pytest.raises(InvalidDataError):
            remaster_font(stock, tmp_path / "bad", font=FONT, **opts)
    assert not (tmp_path / "bad").exists()


def test_rebuild_does_not_need_stock_ink(tmp_path):
    pixels = np.zeros((10, 8, 4), np.uint8)
    pixels[0, -1] = (255, 0, 255, 0)
    stock = _write_raw(tmp_path / "blank.raw", pixels)
    Image.new("L", (16, 20)).save(tmp_path / "80.png")
    result = remaster_font(stock, tmp_path / "out", first_char=128, glyph_dir=tmp_path)
    assert result.target.exists()


def test_gas_overrides_and_missing_texture(stock, tmp_path):
    gas = tmp_path / "fonts.gas"
    gas.write_text("[t:font,n:other] { texture = other; height = 12; }")
    with pytest.raises(InvalidDataError, match="no font using texture"):
        read_stock_font(stock, fonts_gas=gas)
    gas.write_text(
        "[t:font,n:test] { texture = test; height = 12; startrange = 33; endrange = 255; }"
    )
    layout = read_stock_font(stock, fonts_gas=gas, line_height=13, first_char=32)
    assert layout.height == 13 and min(layout.cells) == 32
    assert any("endrange" in note for note in layout.notes)
    gas.write_text(
        gas.read_text() + "[t:font,n:alias] { texture = test; height = 11; }"
    )
    with pytest.raises(InvalidDataError, match="conflicting layouts"):
        read_stock_font(stock, fonts_gas=gas)


@pytest.mark.parametrize("command", ["font-inspect", "font-compare"])
def test_analysis_help(command):
    result = CliRunner().invoke(cli.app, ["u5laz", command, "--help"])
    assert result.exit_code == 0
    for option in ("--fonts-gas", "--line-height", "--first-char"):
        assert option in result.stdout


def test_inspect_numbers(tmp_path):
    pixels = np.zeros((9, 16, 4), np.uint8)
    pixels[0, 7::8] = (255, 0, 255, 0)
    pixels[2:4, 1:3, 3] = 255
    pixels[4, 3, 3] = pixels[7, 1, 3] = 255
    raw = _write_raw(tmp_path / "numbers.raw", pixels)
    gas = tmp_path / "fonts.gas"
    gas.write_text(
        "[t:font,n:digits]{texture=numbers; height=9; startrange=48; endrange=50;}"
    )
    result = CliRunner().invoke(
        cli.app,
        [
            "u5laz",
            "font-inspect",
            str(raw),
            "--fonts-gas",
            str(gas),
            "--format",
            "json",
        ],
    )
    assert result.exit_code == 0, result.output
    report = json.loads(result.stdout)
    assert report["blank"] == ["31"]
    assert report["glyphs"]["30"] == {
        "x": 0,
        "y": 0,
        "advance": 8,
        "ink": 6,
        "solid_2x2": 1,
        "components": 2,
    }


def test_compare_layout_and_missing_ink(stock, tmp_path):
    out = tmp_path / "check"
    pixels = np.zeros((256, 512, 4), np.uint8)
    for y in range(0, 7 * 26, 26):
        pixels[y, 15::16] = (255, 0, 255, 0)
        pixels[y + 6 : y + 20, 2::16, 3] = 255
    raw = _write_raw(tmp_path / "other.raw", pixels)
    args = [
        "u5laz",
        "font-compare",
        str(stock),
        str(raw),
        "--scale",
        "2",
        "-o",
        str(out),
    ]
    result = CliRunner().invoke(cli.app, args)
    assert result.exit_code == 0, result.output
    assert json.loads((out / "comparison.json").read_text())["compatible"]
    with Image.open(out / "sampling.png") as preview:
        preview.verify()
    pixels[0, 13] = pixels[0, 15]
    pixels[0, 15] = 0
    pixels[0, 31, 3] = 255
    pixels[6:20, 2, 3] = 0
    _write_raw(raw, pixels)
    result = CliRunner().invoke(cli.app, args)
    assert result.exit_code == EXIT_CODES["invalid-data"]
    errors = json.loads((out / "comparison.json").read_text())["errors"]
    assert "0x20 lost all ink" in errors
    assert "0x20 advance expected 16, got 14" in errors
    assert "0x21 x expected 16, got 14" in errors
    assert "Candidate has visible scan markers" in errors
