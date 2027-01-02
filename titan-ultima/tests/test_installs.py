"""The install protocol in ``titan._meta`` works the same way for every game."""

from __future__ import annotations

import subprocess
import sys
from importlib import import_module
from pathlib import Path
from types import SimpleNamespace

import pytest

from titan import _config, _meta, cli
from titan._config_health import config_report
from titan._setup_config import section_lines
from titan.u5laz import install as u5_install
from titan.u7.flex import U7FlexArchive
from titan.uo import installs as uo_installs

try:
    import tomllib
except ImportError:
    import tomli as tomllib  # type: ignore[no-redef]


@pytest.fixture
def workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Keep discovery away from real installs, Exult settings and config."""
    home = tmp_path / "home"
    work = tmp_path / "work"
    home.mkdir()
    work.mkdir()
    monkeypatch.chdir(work)
    monkeypatch.setattr(Path, "home", lambda: home)
    monkeypatch.setattr(_config, "explicit_config_path", None)
    monkeypatch.setattr(_config, "_config", {})
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    for method_name in ("exists", "is_dir", "is_file"):
        original = getattr(Path, method_name)

        def confined(path, original=original):
            return original(path) if path.absolute().is_relative_to(tmp_path) else False

        monkeypatch.setattr(Path, method_name, confined)
    return tmp_path


def _files(root: Path, names) -> Path:
    for name in names:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).touch()
    return root


def _uw1(root: Path) -> Path:
    return _files(root, ["DATA/PALS.DAT", "DATA/LEV.ARK", "DATA/W64.TR", "DATA/F16.TR"])


def _uw2(root: Path) -> Path:
    return _files(
        root, ["DATA/PALS.DAT", "DATA/LEV.ARK", "DATA/T64.TR", "DATA/BYT.ARK"]
    )


def _u6(root: Path) -> Path:
    from titan.u6.install import U6_RESOURCE_NAMES

    names = [name for key, name in U6_RESOURCE_NAMES.items() if key != "savegame"]
    return _files(root, names)


def _md(root: Path) -> Path:
    from titan.md.install import MD_RESOURCE_NAMES

    names = [name for key, name in MD_RESOURCE_NAMES.items() if key != "savegame"]
    return _files(root, names)


def _se(root: Path) -> Path:
    from titan.se.install import SE_RESOURCE_NAMES

    names = [name for key, name in SE_RESOURCE_NAMES.items() if key != "savegame"]
    return _files(root, names)


def _u8(base: Path, lang: str = "ENGLISH") -> Path:
    static = base / lang / "STATIC" if lang else base
    _files(static, ["FIXED.DAT", "U8PAL.PAL", "U8SHAPES.FLX"])
    if lang:
        _files(base / lang, ["USECODE/EUSECODE.FLX"])
    return base


def _u7(root: Path) -> Path:
    static = root / "STATIC"
    static.mkdir(parents=True)
    for name, records in {
        "SHAPES.VGA": [bytes(64)],
        "PALETTES.FLX": [bytes([20, 30, 40]) * 256],
        "TEXT.FLX": [b"test shape\0"],
    }.items():
        archive = U7FlexArchive()
        archive.records = records
        archive.save(str(static / name))
    return root


def _u9(root: Path) -> Path:
    from titan.u9.flx_writer import build_flx
    from titan.u9.install import U9_RESOURCE_NAMES

    static = root / "STATIC"
    static.mkdir(parents=True)
    for key, name in U9_RESOURCE_NAMES.items():
        (static / name.upper()).write_bytes(
            bytes(1024) if key == "palette" else build_flx({0: bytes(48)})
        )
    return root


def _uo(root: Path) -> Path:
    return _files(root, ["tiledata.mul", "hues.mul"])


def _early(game_id: str):
    from tests.early_fixtures import early_install

    return lambda root: early_install(game_id, root)


def _akalabeth(root: Path) -> Path:
    from tests.akalabeth_fixtures import akalabeth_install

    return akalabeth_install(root)


def _u5laz(root: Path) -> Path:
    from tests.test_u5_lazarus import make_game, make_lazarus

    make_lazarus(make_game(root) / "u5ll" / "Lazarus")
    return root


BUILDERS = {
    "akalabeth": _akalabeth,
    **{game_id: _early(game_id) for game_id in ("u1", "u2", "u3", "u4", "u5")},
    "u5laz": _u5laz,
    "u6": _u6,
    "se": _se,
    "md": _md,
    "uw1": _uw1,
    "uw2": _uw2,
    "u7bg": _u7,
    "u8": _u8,
    "u9": _u9,
    "uo": _uo,
}
FOLDERS = {"u7bg": "ultima7bg"}


def test_every_configured_game_has_install_support() -> None:
    for game in _meta.GAMES:
        assert _meta.has_install_support(game.id) == (game.config_section is not None)
    assert not _meta.has_install_support("u3nes")
    with pytest.raises(KeyError):
        _meta.install_candidates("u3nes")


@pytest.mark.parametrize(
    "module", sorted({m for m, _ in _meta._INSTALL_PROVIDERS.values()})
)
def test_providers_implement_the_protocol(module: str) -> None:
    provider = import_module(module)
    for name in ("install_candidates", "discover_installs", "install_config"):
        assert callable(getattr(provider, name)), (module, name)


@pytest.mark.parametrize("game_id", sorted(BUILDERS))
def test_discover_inspect_and_config_round_trip(workspace: Path, game_id: str) -> None:
    root = BUILDERS[game_id](workspace / "games" / FOLDERS.get(game_id, game_id))
    install = _meta.inspect_install(game_id, root)
    assert install is not None and install.valid, install
    assert install.game_id == game_id
    assert install.root == root.absolute()
    assert install.resources
    config = _meta.install_config(install)
    section = _meta.get_game(game_id).config_section
    assert list(config) == [section]
    assert config[section]["game"]["base"] == root.absolute().as_posix()
    # The section is plain TOML data a front end can write.
    assert tomllib.loads("\n".join(section_lines(config))) == config


@pytest.mark.parametrize("game_id", sorted(BUILDERS))
def test_other_folders_are_not_installs(workspace: Path, game_id: str) -> None:
    empty = workspace / "nothing"
    empty.mkdir()
    assert _meta.discover_installs(game_id, empty) == []
    assert _meta.inspect_install(game_id, empty) is None


def test_find_installs_starts_with_the_configured_base(workspace: Path) -> None:
    root = _u6(workspace / "custom" / "U6")
    config = {"u6": {"game": {"base": str(root)}}}
    assert _meta.install_candidates("u6", config)[0] == root
    assert [item.root for item in _meta.find_installs("u6", config)] == [
        root.absolute()
    ]


def test_underworld_games_tell_each_other_apart(workspace: Path) -> None:
    bundle = workspace / "home" / "GOG Games" / "Ultima Underworld 1+2"
    uw1 = _uw1(bundle / "UW")
    uw2 = _uw2(bundle / "UW2")
    assert [item.root for item in _meta.find_installs("uw1", {})] == [uw1.absolute()]
    assert [item.root for item in _meta.find_installs("uw2", {})] == [uw2.absolute()]
    # The DATA folder itself is accepted and resolves to the install root.
    assert _meta.inspect_install("uw2", uw2 / "DATA").root == uw2.absolute()
    assert _meta.inspect_install("uw1", uw2) is None


def test_incomplete_underworld_install_reports_problems(workspace: Path) -> None:
    root = _uw1(workspace / "UW")
    (root / "DATA" / "PALS.DAT").unlink()
    install = _meta.inspect_install("uw1", root)
    assert install is not None and not install.valid
    assert install.problems == {"palette": "NOT FOUND"}


def test_u8_language_folder_is_a_setting(workspace: Path) -> None:
    base = _u8(workspace / "Ultima 8")
    install = _meta.inspect_install("u8", base)
    assert install.settings["language"] == "ENGLISH"
    assert "usecode" in install.resources
    section = _meta.install_config(install)["u8"]
    assert section["game"]["language"] == "ENGLISH"
    assert section["paths"]["fixed"] == "FIXED.DAT"
    flat = _meta.inspect_install("u8", _u8(workspace / "flat", lang=""))
    assert flat.settings["language"] == ""


def test_u7_games_are_kept_apart(workspace: Path) -> None:
    collection = workspace / "Ultima VII - Complete"
    bg = _u7(collection / "ultima7bg")
    si = _u7(collection / "serpentisle")
    assert [i.root for i in _meta.discover_installs("u7bg", collection)] == [
        bg.absolute()
    ]
    assert [i.root for i in _meta.discover_installs("u7si", collection)] == [
        si.absolute()
    ]
    # An explicitly chosen root with an unhelpful name counts as the asked-for game.
    odd = _u7(workspace / "my copy")
    assert _meta.inspect_install("u7si", odd).settings["variant"] == "serpentisle"
    section = _meta.install_config(_meta.inspect_install("u7bg", bg))["u7bg"]
    assert section["paths"]["shapes"] == "STATIC/SHAPES.VGA"
    assert section["paths"]["gamedat"] == "gamedat/"


def _mark(root: Path, *names: str) -> Path:
    for name in names:
        (root / "STATIC" / name).write_bytes(b"\0")
    return root


def test_u7_game_comes_from_files_only_that_game_ships(workspace: Path) -> None:
    """A Serpent Isle copy is never a Black Gate install (and the reverse), whatever
    the folder is called: SISPEECH.SPC / PAPERDOL.VGA vs ENDGAME.DAT / U7SPEECH.SPC."""
    from titan.u7.install import detect_game

    si = _mark(_u7(workspace / "copy one"), "SISPEECH.SPC", "PAPERDOL.VGA")
    bg = _mark(_u7(workspace / "copy two"), "ENDGAME.DAT", "U7SPEECH.SPC")
    assert (detect_game(si), detect_game(bg)) == ("SI", "BG")
    assert _meta.discover_installs("u7bg", si) == []
    assert _meta.discover_installs("u7si", bg) == []
    assert [i.root for i in _meta.discover_installs("u7si", si)] == [si.absolute()]
    # Files outrank a misleading folder name.
    named_bg = _mark(_u7(workspace / "ultima7bg_copy"), "SISPEECH.SPC")
    assert detect_game(named_bg) == "SI"
    assert _meta.discover_installs("u7bg", named_bg) == []


def test_u7_names_with_a_suffix_and_unknown_folders(workspace: Path) -> None:
    from titan.u7.install import detect_game

    # "si"/"bg" ending a word anywhere in the name, as in C:\Ultima\ultima7si_no_exult.
    si = _u7(workspace / "ultima7si_no_exult")
    bg = _u7(workspace / "ultima7bg_no_exult")
    assert (detect_game(si), detect_game(bg)) == ("SI", "BG")
    assert _meta.discover_installs("u7bg", si) == []
    assert _meta.discover_installs("u7si", bg) == []
    # Nothing says which game: choosing the folder chooses the game.
    odd = _u7(workspace / "my copy")
    assert detect_game(odd) is None
    assert [i.root for i in _meta.discover_installs("u7bg", odd)] == [odd.absolute()]
    assert [i.root for i in _meta.discover_installs("u7si", odd)] == [odd.absolute()]


def test_install_functions_load_no_command_tree() -> None:
    code = (
        "import sys, titan._meta as m; "
        "[m.has_install_support(g.id) for g in m.GAMES]; "
        "bad = [n for n in ('typer', 'click', 'titan.cli') if n in sys.modules]; "
        "print(','.join(bad))"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert result.stdout.strip() == ""


def _configure(config: dict) -> Path:
    path = Path.cwd() / "titan.toml"
    path.write_text("\n".join(section_lines(config)), encoding="utf-8")
    return path


def _warnings(path: Path) -> list:
    return [i for i in config_report(str(path)) if i.severity == "warning"]


@pytest.mark.parametrize("game_id", sorted(BUILDERS))
def test_a_configured_game_that_is_gone(workspace: Path, game_id: str) -> None:
    """One problem says so, however many files the config lists, and only then."""
    root = BUILDERS[game_id](workspace / "games" / FOLDERS.get(game_id, game_id))
    config = _meta.install_config(_meta.inspect_install(game_id, root))
    section = _meta.get_game(game_id).config_section
    path = _configure(config)

    assert "root" not in _meta.configured_install(game_id, config).problems
    assert "folder not found" not in str(config_report(str(path)))
    for folder, status, words in (
        ("gone", "NOT FOUND", "doesn't exist"),
        ("other", "INVALID: none of the game's files", "has none of the game's files"),
    ):
        root.rename(workspace / folder)
        if folder == "other":
            root.mkdir()
        for settings in (config, {section: {"game": config[section]["game"]}}):
            path = _configure(settings)
            install = _meta.configured_install(game_id, _config.read_config(path))
            assert install.root == root.absolute()
            assert install.problems["root"] == status
            (issue,) = _warnings(path)
            assert issue.title == f"{section}: game folder not found"
            assert issue.message.startswith(f"[{section}.game] base is {root}")
            assert words in issue.message
            assert issue.action == "setup" and "titan setup" in issue.fix
            assert issue.game_id == game_id
        if folder == "gone":
            (workspace / folder).rename(root)


def test_a_named_uo_client_that_is_gone(workspace: Path) -> None:
    client = _uo(workspace / "client")
    path = _configure(
        {
            "uo": {
                "game": {"base": client.as_posix(), "install": "shard"},
                "installs": {"shard": {"path": (workspace / "gone").as_posix()}},
            }
        }
    )
    (issue,) = config_report(str(path))
    assert issue.message.startswith("[uo.installs.shard] path is ")
    assert f"which offers {client}" in issue.fix


def test_setup_keeps_or_corrects_the_uo_client_in_use(workspace, monkeypatch) -> None:
    """With named clients, Enter keeps the one in use, not the first one listed, and a
    client that is gone is corrected where it is named."""
    first, second = _uo(workspace / "first"), _uo(workspace / "second")
    monkeypatch.setattr(uo_installs, "uo_install_candidates", lambda: [])

    def setup(shard: Path) -> dict:
        path = _configure(
            {
                "uo": {
                    "game": {"install": "Shard"},
                    "installs": {
                        "a": {"path": first.as_posix()},
                        "shard": {"path": shard.as_posix()},
                    },
                }
            }
        )
        _answer(monkeypatch)
        assert cli.cmd_setup(SimpleNamespace(config=None)) == 0
        return tomllib.loads(path.read_text(encoding="utf-8"))["uo"]["installs"]

    assert setup(second)["shard"]["path"] == second.as_posix()
    corrected = setup(workspace / "gone")
    assert corrected["shard"]["path"] == corrected["a"]["path"] == first.as_posix()


def test_a_uo_client_name_that_is_not_configured(workspace: Path) -> None:
    path = _configure({"uo": {"game": {"install": "shard"}}})
    (issue,) = config_report(str(path))
    assert issue.title == "uo: settings don't work"
    assert "'shard' is not a configured [uo.installs.*] entry" in issue.message


def test_files_outside_a_gone_folder_are_still_reported(workspace: Path) -> None:
    palette = workspace / "palettes" / "U6PAL"
    paths = {"palette": palette.as_posix(), "map": "MAP"}
    gone = {"base": (workspace / "gone").as_posix()}
    path = _configure({"u6": {"game": gone, "paths": paths}})
    assert [i.key.split(":")[2] for i in config_report(str(path))] == [
        "root",  # first, whatever else is wrong
        "palette",
    ]
    # One of the game's files elsewhere is still something to work with.
    _files(palette.parent, [palette.name])
    assert (
        "root"
        not in _meta.configured_install(
            "u6", {"u6": {"game": gone, "paths": paths}}
        ).problems
    )
    (issue,) = config_report(str(path))
    assert "titan uses files it finds elsewhere" in issue.message


STANDARD = {
    "akalabeth": "GOG Games/Akalabeth - World of Doom",
    "u1": "GOG Games/Ultima 1",
    "u2": "GOG Games/Ultima 2",
    "u3": "GOG Games/Ultima 3",
    "u4": "GOG Games/Ultima 4 - Quest of the Avatar",
    "u5": "GOG Games/Ultima 5",
    "u5laz": "GOG Games/Dungeon Siege",
    "u6": "GOG Games/Ultima 6",
    "se": "GOG Games/The Savage Empire/SAVAGE",
    "md": "GOG Games/Martian Dreams/MARTIAN",
    "uw1": "GOG Games/Ultima Underworld 1+2/UW",
    "uw2": "GOG Games/Ultima Underworld 1+2/UW2",
    "u7bg": "GOG Games/Ultima VII - Complete/ultima7bg",
    "u8": "GOG Games/Ultima 8",
    "u9": "GOG Games/Ultima 9",
    "uo": "GOG Games/Ultima Online Classic",
}


@pytest.mark.parametrize("left", [False, True], ids=["gone", "empty"])
@pytest.mark.parametrize("game_id", sorted(STANDARD))
def test_setup_finds_a_moved_game_again(
    workspace, monkeypatch, game_id: str, left: bool
) -> None:
    """Enter for every question is enough: setup offers the folder it found, not the
    old one, also when that is still there without the game."""
    old = BUILDERS[game_id](workspace / "games" / FOLDERS.get(game_id, game_id))
    config = _meta.install_config(_meta.inspect_install(game_id, old))
    path = _configure(config)
    new = workspace / "home" / STANDARD[game_id]
    new.parent.mkdir(parents=True)
    monkeypatch.setattr(uo_installs, "uo_install_candidates", lambda: [new])
    monkeypatch.setattr(u5_install, "_guessed_games", lambda: [new])
    old.rename(new)
    if left:
        old.mkdir()
    (issue,) = _warnings(path)
    _answer(monkeypatch)
    assert cli.cmd_setup(SimpleNamespace(config=None)) == 0
    saved = _config.read_config(path)
    install = _meta.configured_install(game_id, saved)
    assert install.root == new.absolute()
    assert not [i for i in _warnings(path) if str(old) in i.message]
    assert "folder not found" not in str(_warnings(path))
    assert list(tomllib.loads(path.read_text(encoding="utf-8"))) == list(config)
    assert f"which offers {new}" in issue.fix


def test_setup_keeps_a_gone_folder_when_it_finds_nothing(workspace, monkeypatch):
    gone = {"base": (workspace / "gone").as_posix()}
    path = _configure({"u6": {"game": gone}, "u8": {"game": {**gone, "language": ""}}})
    _answer(monkeypatch)
    assert cli.cmd_setup(SimpleNamespace(config=None)) == 0
    saved = tomllib.loads(path.read_text(encoding="utf-8"))
    assert saved["u6"]["game"] == gone
    assert saved["u8"]["game"] == {**gone, "language": ""}


def test_setup_moves_paths_inside_a_moved_folder(workspace, monkeypatch) -> None:
    """A mod's archive follows the game; paths elsewhere, or not there, stay."""
    old = _u7(workspace / "ultima7bg")
    _files(old, ["mods/keyring/data/initgame.dat"])
    config = _meta.install_config(_meta.inspect_install("u7bg", old))
    elsewhere = workspace / "profile" / "keyring"
    kept = {"root": elsewhere.as_posix(), "saves": (old / "nope").as_posix()}
    archive = (old / "mods" / "keyring" / "data" / "initgame.dat").as_posix()
    mods = {"keyring": {"paths": {**kept, "archive": archive}}}
    path = _configure({"u7bg": {**config["u7bg"], "mods": mods}})
    new = workspace / "home" / STANDARD["u7bg"]
    new.parent.mkdir(parents=True)
    old.rename(new)
    _answer(monkeypatch)
    assert cli.cmd_setup(SimpleNamespace(config=None)) == 0
    saved = tomllib.loads(path.read_text(encoding="utf-8"))["u7bg"]
    assert saved["game"]["base"] == new.absolute().as_posix()
    assert saved["mods"]["keyring"]["paths"] == {
        **kept,
        "archive": (new / "mods/keyring/data/initgame.dat").absolute().as_posix(),
    }


def test_setup_changes_the_u8_folder(workspace, monkeypatch) -> None:
    """Another language's install, with the old one still there."""
    old = _u8(workspace / "old")
    new = _u8(workspace / "new", lang="FRENCH")
    path = _configure(_meta.install_config(_meta.inspect_install("u8", old)))
    _answer(monkeypatch, {"\nGame base path": str(new)})
    assert cli.cmd_setup(SimpleNamespace(config=None)) == 0
    saved = tomllib.loads(path.read_text(encoding="utf-8"))["u8"]
    assert saved["game"] == {"base": new.as_posix(), "language": "FRENCH"}
    usecode = new / "FRENCH" / "USECODE" / "EUSECODE.FLX"
    assert saved["paths"]["usecode"] == usecode.as_posix()


def _selected(path: Path, game_id: str) -> Path:
    """The folder a titan.toml selects, with every game file read from inside it."""
    install = _meta.configured_install(game_id, _config.read_config(path))
    section = _meta.get_game(game_id).config_section
    for key, file in install.resources.items():
        if _meta.path_kind(section, key) in ("install-file", "install-dir"):
            assert file.is_relative_to(install.root), key
    return install.root


@pytest.mark.parametrize("game_id", sorted(BUILDERS))
def test_configure_install_selects_one_install(workspace: Path, game_id: str) -> None:
    """A new file, a file with other games, and another folder instead of the first,
    which may still be there: its files aren't read any more."""
    name = FOLDERS.get(game_id, game_id)
    first = BUILDERS[game_id](workspace / "games" / name)
    second = BUILDERS[game_id](workspace / "more games" / name)
    section = _meta.get_game(game_id).config_section
    path = workspace / "new" / "config.toml"

    assert _meta.configure_install(_meta.inspect_install(game_id, first), path) is None
    assert _selected(path, game_id) == first.absolute()

    other = "u9" if game_id == "u6" else "u6"
    mine = {other: {"game": {"base": "elsewhere"}}, "custom": {"value": 1}}
    path.write_text(
        path.read_text(encoding="utf-8") + "\n".join(section_lines(mine)),
        encoding="utf-8",
    )
    before = path.read_bytes()
    backup = _meta.configure_install(_meta.inspect_install(game_id, second), path)
    assert backup is not None and backup.read_bytes() == before
    assert _selected(path, game_id) == second.absolute()
    saved = tomllib.loads(path.read_text(encoding="utf-8"))
    assert {key: saved[key] for key in mine} == mine
    assert first.as_posix() not in str(saved[section])


def test_configure_install_takes_the_games_files_from_the_new_folder(workspace):
    """Absolute and custom paths into the old folder go; those outside it stay."""
    old, new = _u7(workspace / "old/ultima7bg"), _u7(workspace / "new/ultima7bg")
    palette = workspace / "my.pal"
    palette.touch()
    path = _configure(
        {
            "u7bg": {
                "game": {"base": old.as_posix()},
                "paths": {
                    "static": (old / "STATIC").as_posix(),
                    "shapes": "STATIC/MINE.VGA",
                    "palette": palette.as_posix(),
                },
            }
        }
    )
    (old / "STATIC" / "MINE.VGA").touch()
    _meta.configure_install(_meta.inspect_install("u7bg", new), path)
    paths = tomllib.loads(path.read_text(encoding="utf-8"))["u7bg"]["paths"]
    assert (paths["static"], paths["shapes"]) == ("STATIC", "STATIC/SHAPES.VGA")
    assert paths["palette"] == palette.as_posix()


def test_configure_install_changes_the_uo_client_in_use(workspace: Path) -> None:
    client = _uo(workspace / "client")
    for installs in ({"Shard": {"path": "gone"}}, {}):
        path = _configure({"uo": {"game": {"install": "shard"}, "installs": installs}})
        _meta.configure_install(_meta.inspect_install("uo", client), path)
        assert _selected(path, "uo") == client


def test_configure_install_changes_nothing_when_it_cannot(workspace: Path) -> None:
    from titan.errors import ConfigFileError, InvalidDataError

    root = _uw1(workspace / "UW")
    good = _meta.inspect_install("uw1", root)
    (root / "DATA" / "PALS.DAT").unlink()
    path = _configure({"custom": {"value": 1}})
    before = path.read_bytes()
    with pytest.raises(InvalidDataError, match="palette NOT FOUND"):
        _meta.configure_install(_meta.inspect_install("uw1", root), path)
    assert path.read_bytes() == before
    path.write_text("u6 = 5", encoding="utf-8")
    with pytest.raises(ConfigFileError):
        _meta.configure_install(good, path)
    assert path.read_text(encoding="utf-8") == "u6 = 5"
    assert not list(path.parent.glob("*.bak*"))


def test_refresh_installs_notices_a_game_installed_since(workspace, monkeypatch):
    from titan import _stores

    root = _u6(workspace / "library" / "Ultima 6")
    records: list = []
    monkeypatch.setattr(_stores, "steam_records", lambda: list(records))
    _meta.refresh_installs()
    assert _meta.known_installs("u6", {}) == []
    records.append(
        _meta.InstallSource("steam", "1", "Ultima VI", root, "steam-manifest")
    )
    _meta.refresh_installs()
    assert [i.root for i, _ in _meta.known_installs("u6", {})] == [root.absolute()]


def _answer(monkeypatch: pytest.MonkeyPatch, answers: dict[str, str] | None = None):
    answers = answers or {}

    def answer(prompt: str) -> str:
        return next((v for k, v in answers.items() if prompt.startswith(k)), "")

    monkeypatch.setattr("builtins.input", answer)


def test_setup_detects_both_underworld_games(workspace, monkeypatch) -> None:
    bundle = workspace / "home" / "GOG Games" / "Ultima Underworld 1+2"
    uw1 = _uw1(bundle / "UW")
    uw2 = _uw2(bundle / "UW2")
    _answer(monkeypatch)
    assert cli.cmd_setup(SimpleNamespace(config=None)) == 0
    saved = tomllib.loads((Path.cwd() / "titan.toml").read_text())
    assert saved["uw1"] == {"game": {"base": uw1.absolute().as_posix()}}
    assert saved["uw2"] == {"game": {"base": uw2.absolute().as_posix()}}


def test_setup_rejects_a_folder_without_underworld_data(workspace, monkeypatch, capsys):
    elsewhere = workspace / "elsewhere"
    elsewhere.mkdir()
    _answer(monkeypatch, {"Ultima Underworld II base": str(elsewhere)})
    assert cli.cmd_setup(SimpleNamespace(config=None)) == 0
    assert "uw2" not in tomllib.loads((Path.cwd() / "titan.toml").read_text())
    assert "No Ultima Underworld II data at that path" in capsys.readouterr().out
