"""One list of palettes for every game (``titan._meta.list_palettes``)."""

from __future__ import annotations

import json
import struct
from pathlib import Path

import pytest
import typer.main
from PIL import Image
from typer.testing import CliRunner

from tests.early_fixtures import EARLY
from tests.md_fixtures import martian_library
from titan import _config, _meta, _results
from titan.cli import app
from titan.u7.flex import U7FlexArchive

GAMES = ["u6", "se", "md", "uw1", "u7bg", "u7si", "uw2", "u8", "uo", "u9"]
"""Games with palettes in their files; those of Ultima I to V are the graphics card's, and
tested in ``test_early_ultimas.py``."""


@pytest.fixture
def workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """No real installs, Exult settings or mods; titan's folders under tmp_path."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(Path, "home", lambda: home)
    monkeypatch.setattr(_config, "_config", {})
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setenv("TITAN_DATA", str(tmp_path / "data"))
    monkeypatch.setattr("titan.u7.install.exult_game_paths", lambda game: {})
    monkeypatch.setattr("titan.u7.flavors.exult_game_paths", lambda game: {})
    monkeypatch.setattr("titan.u7.install.find_exult_cfg", lambda *a, **k: None)
    return tmp_path


def _vga(seed: int = 0) -> bytes:
    """256 colours, 6 bits a component, no two alike."""
    return bytes(
        value
        for index in range(256)
        for value in (index % 64, index // 4, (index + seed) % 64)
    )


def packed(vga: bytes) -> bytes:
    """A palette as ``PALETTES.INT`` has it: four components in three bytes."""
    bits = sum(value << 6 * place for place, value in enumerate(vga))
    return bits.to_bytes(len(vga) * 6 // 8, "little")


def painted(vga: bytes, kind: bytes = b"ILBM") -> bytes:
    """A picture that is there for its palette, as Deluxe Paint saves it: one chunk of odd
    size, the colours of 8 bits a component, and the pixels."""
    chunks = [
        (b"NOTE", b"odd"),
        (b"CMAP", bytes(v * 4 for v in vga)),
        (b"BODY", b"\0\0"),
    ]
    data = kind + b"".join(
        name + struct.pack(">I", len(held)) + held + bytes(len(held) % 2)
        for name, held in chunks
    )
    return b"FORM" + struct.pack(">I", len(data)) + data


def _flx(path: Path, *records: bytes) -> None:
    archive = U7FlexArchive()
    archive.records = list(records)
    archive.save(str(path))


def _hues() -> bytes:
    def hue(number: int, name: bytes) -> bytes:
        colors = [(number + step) % 32 << 10 | step << 5 | step for step in range(32)]
        return struct.pack("<32HHH20s", *colors, colors[0], colors[-1], name)

    names = [b"", b"Jet Black", *[b"Blue"] * 6]
    return struct.pack("<I", 0) + b"".join(hue(i, name) for i, name in enumerate(names))


def _install(game_id: str, base: Path) -> dict:
    """A folder with the game's palette file, and the ``titan.toml`` naming it."""
    base.mkdir()

    def files(folder: Path, *names: str) -> Path:
        folder.mkdir(parents=True, exist_ok=True)
        for name in names:
            (folder / name).write_bytes(b"\0")
        return folder

    game: dict = {"base": str(base)}
    paths: dict = {}
    if game_id == "u6":
        files(base, "CHUNKS", "MAPTILES.VGA", "MAP")
        (base / "U6PAL").write_bytes(_vga() + bytes(256))
        (base / "PALETTES.INT").write_bytes(
            b"".join(packed(_vga(n)) for n in range(30, 38))
        )
        (base / "ENDPAL.LBM").write_bytes(painted(_vga(40)))
    elif game_id == "md":
        data = files(base / "MARTIAN", "CHUNKS", "MAPTILES.VGA", "MAP")
        (data / "MDPAL").write_bytes(_vga() + bytes(256))
        (data / "STRAX.PAL").write_bytes(painted(_vga(41), b"PBM "))
        (data / "MD_TITLE.PAL").write_bytes(painted(_vga(42), b"PBM "))
    elif game_id == "se":
        data = files(base / "SAVAGE", "CHUNKS", "MAPTILES.VGA", "MAP")
        (data / "SEPAL").write_bytes(_vga() + bytes(256))
        story = b"".join(bytes(v * 4 for v in _vga(n)) for n in (43, 44, 45))
        (data / "SAVAGE.PAL").write_bytes(martian_library([story + b"\0\0"]))
    elif game_id in ("uw1", "uw2"):
        walls = "W64.TR" if game_id == "uw1" else "T64.TR"
        data = files(base / "DATA", "LEV.ARK", walls)
        (data / "PALS.DAT").write_bytes(_vga() + _vga(7) + _vga(20))
    elif game_id in ("u7bg", "u7si"):
        static = files(base / "STATIC", "SHAPES.VGA")
        _flx(static / "PALETTES.FLX", _vga(), _vga(7), b"", _vga(20))
        paths = {"static": "STATIC"}
    elif game_id == "u8":
        static = files(base / "ENGLISH" / "STATIC", "FIXED.DAT")
        (static / "U8PAL.PAL").write_bytes(b"\0\0\0\1" + _vga())
        game["language"], paths = "ENGLISH", {"palette": "U8PAL.PAL"}
    elif game_id == "uo":
        files(base, "tiledata.mul")
        (base / "hues.mul").write_bytes(_hues())
    else:
        static = files(base / "static", "terrain.9")
        colors = struct.iter_unpack("3B", _vga())
        (static / "ankh.pal").write_bytes(
            b"".join(bytes((*color, 0)) for color in colors)
        )
        paths = {"static": "static", "palette": "static/ankh.pal"}
    section = _meta.get_game(game_id).config_section  # type: ignore[union-attr]
    return {section: {"game": game, "paths": paths}}


def _configured(game_id: str, workspace: Path) -> tuple[Path, dict, _meta.Flavor]:
    import tomli_w

    path = workspace / "titan.toml"
    path.write_text(
        tomli_w.dumps(_install(game_id, workspace / "game")), encoding="utf-8"
    )
    config = _config.load_config(str(path))
    return path, config, _meta.list_flavors(game_id, config)[0]


def _argv(game_id: str, args: dict[str, str]) -> list[str]:
    """The command line for parameter values, as a front end builds it."""
    group, name = _meta.palette_command(game_id)  # type: ignore[misc]
    params = {
        p.name: p for p in typer.main.get_command(app).commands[group].commands[name].params
    }  # fmt: skip
    values, options = [], []
    for key, value in args.items():
        param = params[key]
        if value == "":  # titan: leave it out
            continue
        if param.param_type_name == "argument":
            values.append(value)
        elif param.is_flag:
            assert value == "true"
            options.append(param.opts[0])
        else:
            options += [max(param.opts, key=len), value]
    return [group, name, *values, *options]


def _export(config: Path, argv: list[str], monkeypatch) -> list[Path]:
    """Run titan and return the images it says it wrote."""
    results = config.with_name("results.json")
    monkeypatch.setenv(_results.RESULTS_ENV, str(results))
    result = CliRunner().invoke(app, ["--config", str(config), *argv])
    assert result.exit_code == 0, result.output
    outputs = json.loads(results.read_text(encoding="utf-8"))["outputs"]
    return [Path(output) for output in outputs if output.endswith(".png")]


def _colors(image: Path, count: int) -> list[tuple[int, ...]]:
    """The colours of an exported swatch, in palette order."""
    with Image.open(image) as opened:
        picture = opened.convert("RGB")
    across = 16 if count == 256 else count
    size = picture.width // across
    return [
        picture.getpixel((i % across * size, i // across * size)) for i in range(count)
    ]


def test_every_game_with_a_palette_export_lists_its_palettes() -> None:
    root = typer.main.get_command(app)
    for game in _meta.GAMES:
        if (
            game.config_section is None
        ):  # Ultima III for the NES is in a group with DOS's
            assert not _meta.has_palettes(game.id)
            continue
        commands = root.commands[game.cli_group].commands
        exports = {
            name
            for name in commands
            if (info := _meta.command_meta(game.cli_group, name)) is not None
            and (info.subject, info.action) == ("palettes", "export")
        }
        assert _meta.has_palettes(game.id) == bool(exports), game.id
        if exports:
            group, name = _meta.palette_command(game.id)  # type: ignore[misc]
            assert group == game.cli_group and name in exports, game.id
    listed = [g.id for g in _meta.GAMES if _meta.has_palettes(g.id)]
    assert listed == ["akalabeth", *EARLY, *GAMES]


@pytest.mark.parametrize("game_id", GAMES)
def test_the_listed_arguments_export_the_listed_colours(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config_path, config, flavor = _configured(game_id, workspace)
    palettes = _meta.list_palettes(flavor, config)
    assert palettes and not any(p.error for p in palettes)
    assert len({p.key for p in palettes}) == len({p.title for p in palettes})
    size = 32 if game_id == "uo" else 256
    for palette in palettes:
        assert len(palette.colors) == size
        assert all(0 <= part <= 255 for color in palette.colors for part in color)
        assert all(0 <= index < size for index in palette.roles)
        cycling = {
            index
            for cycle in palette.cycles
            for index in range(cycle.start, cycle.start + cycle.length)
        }
        assert all(set(frame) <= cycling for frame in palette.frames)

    last = palettes[-1]
    [image] = _export(config_path, _argv(game_id, dict(last.args)), monkeypatch)
    assert _colors(image, size) == list(last.colors)

    everything = _meta.all_palettes_args(flavor, config)
    images = _export(config_path, _argv(game_id, everything), monkeypatch)  # type: ignore[arg-type]
    assert sorted(_colors(i, size) for i in images) == sorted(
        list(p.colors) for p in palettes
    )


@pytest.mark.parametrize("game_id", GAMES)
def test_a_palette_file_that_is_missing_or_damaged(
    game_id: str, workspace: Path
) -> None:
    _path, config, flavor = _configured(game_id, workspace)
    files = [
        path
        for path in (workspace / "game").rglob("*")
        if path.name.lower()
        in ("u6pal", "mdpal", "pals.dat", "palettes.flx", "u8pal.pal", "hues.mul", "ankh.pal",
            "palettes.int", "endpal.lbm", "strax.pal", "md_title.pal", "sepal", "savage.pal")
    ]  # fmt: skip
    assert len(files) == {"u6": 3, "md": 3, "se": 2}.get(game_id, 1)
    for file in files:
        file.write_bytes(file.read_bytes()[:100])
    for palette in _meta.list_palettes(flavor, config):
        assert palette.error and not palette.colors, game_id  # said, not raised
    for file in files:
        file.unlink()
    assert _meta.list_palettes(flavor, config) == []
    assert _meta.all_palettes_args(flavor, config) is None


def test_games_without_palettes_list_none() -> None:
    flavor = _meta.Flavor("u3nes", "configured", "X", "install")
    assert not _meta.has_palettes("u3nes") and _meta.palette_command("u3nes") is None
    assert _meta.list_palettes(flavor, {}) == []
    assert _meta.all_palettes_args(flavor, {}) is None


def test_the_scenes_of_ultima_6_and_martian_dreams_have_palettes_of_their_own(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config_path, config, flavor = _configured("u6", workspace)
    game, *scenes, ending = _meta.list_palettes(flavor, config)
    assert game.key == "game" and game.roles and game.cycles
    assert [p.key for p in scenes] == [f"index:{n}" for n in range(8)]
    for number, palette in enumerate(scenes):
        assert list(palette.colors) == _wanted(30 + number)
        assert palette.args["index"] == f"{number}" and not palette.cycles
    vga = _vga(40)
    assert ending.key == "ending" and ending.args["index"] == ""
    assert ending.colors[5] == tuple(v * 4 for v in vga[15:18])  # already 8 bits

    # One of several, and one that isn't there.
    path = str(workspace / "game" / "PALETTES.INT")
    out = ["-o", str(workspace / "one")]
    [image] = _export(
        config_path, ["u6", "palette-export", path, "--index", "3", *out], monkeypatch
    )
    assert _colors(image, 256) == _wanted(33)
    result = CliRunner().invoke(
        app,
        ["--config", str(config_path), "u6", "palette-export", path, "--index", "8"],
    )
    assert result.exit_code == 65 and "no palette 8" in result.output

    # Without the files of the scenes there is still the game's.
    for name in ("PALETTES.INT", "ENDPAL.LBM"):
        (workspace / "game" / name).unlink()
    assert [p.key for p in _meta.list_palettes(flavor, config)] == ["game"]


@pytest.mark.parametrize(
    "command",
    [
        ["u6", "palette-export"],
        ["md", "palette-export"],
        ["md", "palette-export", "-g"],
        ["se", "palette-export"],
        ["se", "palette-export", "-g"],
    ],
)
def test_a_folder_without_the_game_has_no_palettes_to_export(
    command: list[str], workspace: Path
) -> None:
    config_path, _, _ = _configured(command[0], workspace)
    empty = workspace / "empty"
    empty.mkdir()
    result = CliRunner().invoke(
        app, ["--config", str(config_path), *command, str(empty)]
    )
    assert result.exit_code != 0
    # A message, not a bug's traceback.
    assert isinstance(result.exception, SystemExit), result.exception
    assert "ERROR" in result.output


def _wanted(seed: int) -> list[tuple[int, ...]]:
    vga = [value * 255 // 63 for value in _vga(seed)]
    return list(zip(vga[::3], vga[1::3], vga[2::3]))


def test_u7_palettes_have_names_and_exults_cycling(workspace: Path) -> None:
    _path, config, flavor = _configured("u7bg", workspace)
    palettes = _meta.list_palettes(flavor, config)
    assert [(p.key, p.title) for p in palettes] == [
        ("slot:0", "Day"),
        ("slot:1", "Dusk"),
        ("slot:3", "Invisible"),  # slot 2 is empty
    ]
    day = palettes[0]
    assert (day.frame_ms, len(day.frames), day.frames[0]) == (100, 24, {})
    assert (day.cycles[1].name, day.cycles[1].start, day.cycles[1].length) == (
        "fire", 232, 8,
    )  # fmt: skip
    assert day.frames[1][233] == day.colors[232]  # each colour moves up one
    assert day.frames[1][232] == day.colors[239]


def test_a_u7_mods_palettes_lie_over_the_games(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config_path, config, base = _configured("u7si", workspace)
    patch = workspace / "mymod" / "patch"
    patch.mkdir(parents=True)
    _flx(patch / "palettes.flx", _vga(), _vga(40), b"", b"", _vga(50))
    mod = _meta.ModInfo("mymod", "My Mod", "mod", True, {"patch": patch})
    monkeypatch.setattr("titan.u7.mods.list_mods", lambda config, game_id: [mod])
    flavor = _meta.Flavor(
        "u7si", "mod:mymod", "My Mod", "mod", base.install, "exult",
        args={"game": "si", "mod": "mymod"},
    )  # fmt: skip
    palettes = _meta.list_palettes(flavor, config)
    assert [(p.title, p.notes) for p in palettes] == [
        ("Day", ("Slot 0", "Same as the base game's")),
        ("Dusk", ("Slot 1", "Changed by this mod")),
        ("Invisible", ("Slot 3",)),  # only the base game has it
        ("Overcast", ("Slot 4", "Added by this mod")),
    ]
    for palette in (palettes[1], palettes[2]):
        out = ["-o", str(workspace / palette.title)]  # titan lists a folder's new files
        argv = _argv("u7si", dict(palette.args)) + out
        [image] = _export(config_path, argv, monkeypatch)
        assert _colors(image, 256) == list(palette.colors)
    everything = _meta.all_palettes_args(flavor, config)
    assert len(_export(config_path, _argv("u7si", everything), monkeypatch)) == 4  # type: ignore[arg-type]


def test_u7_patch_dir_without_palettes_is_an_error(workspace: Path) -> None:
    config_path, _config_data, _flavor = _configured("u7bg", workspace)
    source = workspace / "game" / "STATIC" / "PALETTES.FLX"
    result = CliRunner().invoke(
        app,
        ["--config", str(config_path), "u7", "palette-export", str(source)]
        + ["--patch-dir", str(workspace / "home")],
    )
    assert result.exit_code != 0


def test_u8_effects_match_the_palette_browsers(workspace: Path) -> None:
    import typing

    from titan.u8.cli.palettes import PaletteEffect
    from titan.u8.palette_browser import U8_PALETTE_EFFECT_KEYS

    assert typing.get_args(PaletteEffect) == (*U8_PALETTE_EFFECT_KEYS, "all")
    _path, config, flavor = _configured("u8", workspace)
    palettes = _meta.list_palettes(flavor, config)
    assert [p.title for p in palettes[:3]] == ["Game palette", "Greyscale", "No red"]
    assert all(red == 0 for red, _green, _blue in palettes[2].colors)


def test_md_frames_are_the_games_palette_updates(workspace: Path) -> None:
    from titan.md.palette import build_martian_palette
    from titan.u6.palette import U6Palette

    _path, config, flavor = _configured("md", workspace)
    palette, *_ = _meta.list_palettes(flavor, config)
    base = U6Palette.parse(_vga() + bytes(256))
    assert palette.frame_ms == 0  # titan doesn't know how fast they come
    for step, frame in enumerate(palette.frames):
        shown = [frame.get(i, color) for i, color in enumerate(palette.colors)]
        assert shown == list(build_martian_palette(base, step + 1).colors)
    again = build_martian_palette(base, len(palette.frames) + 1).colors
    assert again == build_martian_palette(base, 1).colors  # one whole round


def test_uo_hues_go_by_the_number_the_game_uses(workspace: Path) -> None:
    _path, config, flavor = _configured("uo", workspace)
    hues = _meta.list_palettes(flavor, config)
    assert [(h.title, h.notes) for h in hues[:3]] == [
        ("Hue 1", ()),
        ("Hue 2", ("Jet Black",)),
        ("Hue 3", ("Blue",)),
    ]
    assert hues[1].args == {"range_start": "1", "range_end": "2", "limit": ""}


def test_uo_exports_report_their_default_folder(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Front ends learn where a UO export went when no ``-o`` was given."""
    config_path, _config_data, _flavor = _configured("uo", workspace)
    results = workspace / "results.json"
    monkeypatch.setenv(_results.RESULTS_ENV, str(results))
    result = CliRunner().invoke(
        app, ["--config", str(config_path), "uo", "hue-export", "--range-end", "1"]
    )
    assert result.exit_code == 0, result.output
    folder = workspace / "data" / "uo" / "exports" / "hues"
    outputs = json.loads(results.read_text(encoding="utf-8"))["outputs"]
    assert outputs == [
        folder.as_posix(),
        (folder / "00000.png").as_posix(),
        (folder / "manifest.csv").as_posix(),
    ]
