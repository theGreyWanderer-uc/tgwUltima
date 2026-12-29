"""Ultima V: Lazarus: two folders, one install (``titan.u5laz``)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from titan import _config, _meta, _stores, cli
from titan._meta import InstallSource
from titan.errors import EXIT_CODES, InvalidDataError
from titan.u5laz import lazarus as lz

try:
    import tomllib
except ImportError:
    import tomli as tomllib  # type: ignore[no-redef]


def tank(title: str = "Some tank", version: str = "", author: str = "") -> bytes:
    header = bytearray(0x324)
    header[:8] = b"DSigTank"
    for start, text in ((0x130, version), (0x1F8, title), (0x2C0, author)):
        data = text.encode("utf-16-le")
        header[start : start + len(data)] = data
    return bytes(header)


def make_game(root: Path) -> Path:
    for key, (name, _) in lz.GAME_FILES.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"MZ" if key == "exe" else tank())
    return root


def make_lazarus(folder: Path) -> Path:
    (folder / "resources").mkdir(parents=True)
    for name in lz.LAZARUS_FILES.values():
        (folder / "resources" / name).write_bytes(
            tank("Ultima V: Lazarus", "1.2", "Team Lazarus")
        )
    return folder


@pytest.fixture(autouse=True)
def workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """No real drives, home or launchers; ``drive`` stands in for ``C:/``."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(Path, "home", lambda: home)
    monkeypatch.setattr(_stores, "drives", lambda: [])
    monkeypatch.setattr(
        "titan.u5laz.install._installer_folders",
        lambda: [tmp_path / "drive" / "Lazarus"],
    )
    return tmp_path


def _steam(monkeypatch: pytest.MonkeyPatch, root: Path) -> None:
    record = InstallSource("steam", "39190", "Dungeon Siege", root, "steam-manifest")
    monkeypatch.setattr(_stores, "store_records", lambda config=None: [record])


def test_read_tank(tmp_path: Path) -> None:
    path = tmp_path / "a.dsres"
    path.write_bytes(tank("Ultima V: Lazarus", "1.2", "Team Lazarus"))
    assert lz.read_tank(path) == lz.TankInfo("Ultima V: Lazarus", "1.2", "Team Lazarus")
    for bad in (b"", b"DSigTank", bytes(0x400)):
        path.write_bytes(bad)
        with pytest.raises(InvalidDataError):
            lz.read_tank(path)


@pytest.mark.parametrize("inside", ["u5ll/Lazarus", "Lazarus"])
def test_steam_game_with_lazarus_inside(workspace, monkeypatch, inside) -> None:
    game = make_game(workspace / "steam" / "Dungeon Siege 1")
    make_lazarus(game / inside)
    _steam(monkeypatch, game)
    [install] = _meta.find_installs("u5laz", {})
    assert install.valid and install.root == game
    assert install.source is not None and install.source.label == "Steam"
    assert install.settings == {"version": "1.2"}
    assert _meta.install_config(install) == {
        "u5laz": {"game": {"base": game.as_posix()}, "paths": {"lazarus": inside}}
    }
    [flavor] = _meta.list_flavors("u5laz", {})
    assert (flavor.key, flavor.title) == ("steam:39190", "Steam")


def test_installer_default_folder(workspace, monkeypatch) -> None:
    game = make_game(workspace / "Dungeon Siege")
    folder = make_lazarus(workspace / "drive" / "Lazarus")
    _steam(monkeypatch, game)
    [install] = _meta.find_installs("u5laz", {})
    assert (install.root, install.resources["lazarus"]) == (game, folder)
    section = _meta.install_config(install)["u5laz"]
    assert section["paths"] == {"lazarus": folder.as_posix()}


def test_a_complete_copy_beats_an_incomplete_one(workspace) -> None:
    game = make_game(workspace / "Dungeon Siege")
    partial = make_lazarus(game / "u5ll" / "Lazarus")
    (partial / "resources" / "britannia_art.dsres").unlink()
    [install] = _meta.discover_installs("u5laz", game)
    assert install.problems == {"britannia_art": "NOT FOUND"}
    whole = make_lazarus(game / "Lazarus")
    [install] = _meta.discover_installs("u5laz", game)
    assert install.valid and install.resources["lazarus"] == whole


def test_dungeon_siege_alone_and_the_pascal_ide_are_not_lazarus(workspace) -> None:
    game = make_game(workspace / "Dungeon Siege")
    ide = workspace / "drive" / "Lazarus"
    ide.mkdir(parents=True)
    (ide / "lazarus.exe").touch()
    assert _meta.discover_installs("u5laz", game) == []
    assert _meta.discover_installs("u5laz", ide) == []


def test_the_lazarus_folder_leads_to_its_game(workspace, monkeypatch) -> None:
    game = make_game(workspace / "Dungeon Siege 1")
    inside = make_lazarus(game / "u5ll" / "Lazarus")
    for path in (inside, inside / "resources", game / "u5ll", game.parent):
        [install] = _meta.discover_installs("u5laz", path)
        assert install.valid and install.root == game, path
    # Elsewhere, the game comes from the store record.
    apart = make_lazarus(workspace / "stuff" / "MyLaz")
    _steam(monkeypatch, game)
    [install] = _meta.discover_installs("u5laz", apart)
    assert (install.root, install.resources["lazarus"]) == (game, apart)


def test_lazarus_without_dungeon_siege_says_what_is_missing(workspace) -> None:
    folder = make_lazarus(workspace / "stuff" / "MyLaz")
    [install] = _meta.discover_installs("u5laz", folder)
    assert set(install.problems) == {
        key for key, (_, needed) in lz.GAME_FILES.items() if needed
    }


def test_damaged_tank_and_missing_optional_files(workspace) -> None:
    game = make_game(workspace / "Dungeon Siege")
    folder = make_lazarus(game / "Lazarus")
    for key in ("devlogic", "world", "mpworld"):
        (game / lz.GAME_FILES[key][0]).unlink()
    assert _meta.inspect_install("u5laz", game).valid
    (folder / "resources" / "lazarus_art.dsres").write_bytes(b"junk")
    install = _meta.inspect_install("u5laz", game)
    assert list(install.problems) == ["lazarus_art"]
    assert install.problems["lazarus_art"].startswith("INVALID")


def test_configured_lazarus_folder_is_never_swapped(workspace) -> None:
    game = make_game(workspace / "Dungeon Siege")
    make_lazarus(game / "u5ll" / "Lazarus")
    mine = make_lazarus(workspace / "stuff" / "MyLaz")
    section: dict = {"game": {"base": str(game)}, "paths": {"lazarus": str(mine)}}
    install = _meta.configured_install("u5laz", {"u5laz": section})
    assert install.valid and install.resources["lazarus"] == mine
    assert install.configured == {"lazarus"}
    section["paths"]["lazarus"] = "gone"
    install = _meta.configured_install("u5laz", {"u5laz": section})
    assert install.problems == {"lazarus": "NOT FOUND"}
    del section["paths"]
    assert _meta.configured_install("u5laz", {"u5laz": section}).valid
    assert _meta.configured_install("u5laz", {}) is None


def test_setup_writes_both_folders_and_keeps_them(workspace, monkeypatch, capsys):
    from types import SimpleNamespace

    game = make_game(workspace / "Dungeon Siege")
    mine = make_lazarus(workspace / "stuff" / "MyLaz")
    _steam(monkeypatch, game)
    answers = {"Dungeon Siege folder": str(mine)}
    monkeypatch.setattr(
        "builtins.input",
        lambda prompt: next(
            (v for k, v in answers.items() if prompt.startswith(k)), ""
        ),
    )
    toml = workspace / "titan.toml"
    expected = {
        "game": {"base": game.as_posix()},
        "paths": {"lazarus": mine.as_posix()},
    }
    assert cli.cmd_setup(SimpleNamespace(config=str(toml))) == 0
    assert tomllib.loads(toml.read_text())["u5laz"] == expected
    # Again, accepting the defaults: the folder kept elsewhere is still accepted.
    answers.clear()
    capsys.readouterr()
    assert cli.cmd_setup(SimpleNamespace(config=str(toml))) == 0
    assert "No Dungeon Siege with" not in capsys.readouterr().out
    assert tomllib.loads(toml.read_text())["u5laz"] == expected


def _check(*args: str):
    return CliRunner().invoke(cli.app, ["u5laz", "lazarus-check", *args])


def test_check_reports_other_builds_without_failing(workspace) -> None:
    game = make_game(workspace / "Dungeon Siege")
    make_lazarus(game / "Lazarus")
    result = _check("-g", str(game), "--format", "json")
    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout)
    assert data["complete"] and data["lazarus_version"] == "1.2"
    assert data["engine_build"] is None and data["lazarus_release"] is None
    status = {item["key"]: item["status"] for item in data["files"]}
    assert status["exe"] == status["map"] == "unrecognized"
    assert status["terrain"] == "present"
    assert data["user_data"]["exists"] is False
    assert "must not be applied" in _check("-g", str(game)).stdout


def test_check_verifies_known_files(workspace, monkeypatch) -> None:
    game = make_game(workspace / "Dungeon Siege")
    make_lazarus(game / "Lazarus")
    monkeypatch.setattr(lz, "sha256_file", lambda path: "same")
    monkeypatch.setattr(lz, "KNOWN_SHA256", dict.fromkeys(lz.KNOWN_SHA256, "same"))
    monkeypatch.setattr(_config, "_config", {"u5laz": {"game": {"base": str(game)}}})
    report = lz.verify_install(_meta.configured_install("u5laz"))
    assert (report.engine_build, report.release) == ("DS1-1486", "1.20")


def test_check_fails_on_an_incomplete_or_absent_install(workspace) -> None:
    game = make_game(workspace / "Dungeon Siege")
    assert _check("-g", str(game)).exit_code == EXIT_CODES["config"]
    folder = make_lazarus(game / "Lazarus")
    (folder / "resources" / "lazarus_sound.dsres").unlink()
    result = _check("-g", str(game))
    assert result.exit_code == EXIT_CODES["invalid-data"]
    assert "INCOMPLETE" in result.stdout


def test_known_hashes_name_real_files() -> None:
    assert set(lz.KNOWN_SHA256) <= {*lz.GAME_FILES, *lz.LAZARUS_FILES}
    assert set(lz.LAZARUS_FILES) <= set(lz.KNOWN_SHA256)
    assert all(len(value) == 64 for value in lz.KNOWN_SHA256.values())


def test_moved_documents_folder(workspace, monkeypatch) -> None:
    assert lz.user_data_folder() == Path.home() / "Documents" / "Dungeon Siege"
    moved = str(workspace / "OneDrive" / "Documents")
    monkeypatch.setattr(_stores, "_registry_values", lambda path: [{"Personal": moved}])
    assert lz.user_data_folder() == Path(moved) / "Dungeon Siege"
