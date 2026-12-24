"""titan's error categories, exit codes, default export folder and run results."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from titan import _config, _results, cli
from titan.errors import (
    EXIT_CODES,
    ConfigError,
    ConfigFileError,
    InstallNotFoundError,
    InvalidDataError,
    TitanError,
    UnsupportedError,
    exit_code,
)
from titan.flex import FlexArchive


@pytest.fixture
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TITAN_DATA", str(tmp_path / "data"))
    monkeypatch.setattr(_config, "explicit_config_path", None)
    monkeypatch.setattr(_config, "_config", {})
    monkeypatch.setattr(_config, "find_config", lambda: None)
    return tmp_path


def test_categories_keep_the_builtin_types_callers_catch() -> None:
    assert issubclass(InvalidDataError, ValueError)
    assert issubclass(InstallNotFoundError, FileNotFoundError)
    assert issubclass(InstallNotFoundError, ConfigError)
    assert issubclass(ConfigFileError, ValueError)
    for category in (ConfigError, InvalidDataError, UnsupportedError):
        assert issubclass(category, TitanError)


def test_exit_codes() -> None:
    assert exit_code(InstallNotFoundError("x")) == EXIT_CODES["config"] == 78
    assert exit_code(InvalidDataError("x")) == EXIT_CODES["invalid-data"] == 65
    assert exit_code(UnsupportedError("x")) == EXIT_CODES["unsupported"] == 69
    assert exit_code(TitanError("x")) == EXIT_CODES["error"] == 1
    assert exit_code(FileNotFoundError("x")) == EXIT_CODES["file-not-found"] == 66
    assert exit_code(PermissionError("x")) == EXIT_CODES["io"] == 74
    assert exit_code(ValueError("x")) == 1
    assert len(set(EXIT_CODES.values())) == len(EXIT_CODES)


def test_game_errors_sit_under_the_categories() -> None:
    from titan.u6.palette import U6PaletteError
    from titan.u9.flx_archive import U9FlxArchiveError
    from titan.u9.flx_writer import U9FlxWriteError
    from titan.u9.preview import PreviewUnavailableError
    from titan.uw2.gr import UW2GRError

    assert issubclass(U6PaletteError, InvalidDataError)
    assert issubclass(U9FlxArchiveError, InvalidDataError)
    assert issubclass(UW2GRError, InvalidDataError)
    assert issubclass(U9FlxWriteError, TitanError)
    assert not issubclass(U9FlxWriteError, InvalidDataError)
    assert exit_code(PreviewUnavailableError("no pyvista")) == 69


def test_every_titan_error_class_derives_from_titan_errors() -> None:
    import re

    src = Path(cli.__file__).parent
    allowed = {"_Cancelled", "PromptCancelled", "FoldRunError"}
    for path in src.rglob("*.py"):
        if "third_party" in path.parts:
            continue
        for name, bases in re.findall(
            r"^class (\w+Error)\(([^)]*)\):", path.read_text(encoding="utf-8"), re.M
        ):
            if name in allowed or path.name == "errors.py":
                continue
            assert "Exception" not in bases.split(", "), (path.name, name)
            assert bases != "ValueError", (path.name, name)


def test_missing_install_is_a_config_error_with_a_hint(isolated: Path) -> None:
    result = CliRunner().invoke(cli.app, ["u6", "actor-list"])
    assert result.exit_code == 78, result.output
    assert "ERROR: No U6 game directory found" in result.output
    assert "titan setup" in result.output
    assert "Traceback" not in result.output


def test_invalid_titan_toml_is_reported_not_raised(isolated: Path) -> None:
    bad = isolated / "bad.toml"
    bad.write_text("[u6.game\nbase = 1\n", encoding="utf-8")
    result = CliRunner().invoke(cli.app, ["-c", str(bad), "config"])
    assert result.exit_code == 78, result.output
    assert "is not valid TOML" in result.output
    assert "rename it and run `titan setup`" in result.output


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("u6 = 5", "u6 should be a section ([u6]), not 5"),
        ("[uo]\ninstalls = 'x'", "uo.installs should be a section ([uo.installs])"),
        ("[u6.game]\nbase = 5", "[u6.game] base should be text, not 5"),
        ("[exult.paths]\nbg_flx = 1", "[exult.paths] bg_flx should be text, not 1"),
        ("search = 'D:/Games'", "search should be a section ([search])"),
        ("[search]\nfolders = 5", "[search] folders should be a folder or a list"),
    ],
)
def test_entries_of_the_wrong_kind_are_reported(
    isolated: Path, text: str, message: str
) -> None:
    bad = isolated / "bad.toml"
    bad.write_text(text, encoding="utf-8")
    result = CliRunner().invoke(cli.app, ["-c", str(bad), "u6", "actor-list"])
    assert result.exit_code == 78, result.output
    assert message in result.output and str(bad) in result.output
    assert "Traceback" not in result.output


def test_main_exits_70_for_a_bug(monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    def broken() -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(cli, "app", broken)
    assert cli.main() == 70
    assert "RuntimeError: boom" in capsys.readouterr().err


def test_main_replaces_characters_the_output_cannot_encode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Captured output on Windows is cp1252, which has no box-drawing characters.
    import io
    import sys

    buffer = io.BytesIO()
    stream = io.TextIOWrapper(buffer, encoding="cp1252", newline="\n")
    monkeypatch.setattr(sys, "stdout", stream)
    monkeypatch.setattr(cli, "app", lambda: print("── U7 Egg Query ──"))
    assert cli.main() == 0
    stream.flush()
    assert buffer.getvalue() == b"?? U7 Egg Query ??" + b"\n"


def _app_raising(error: BaseException):
    import typer

    from titan._cli_aliases import root_group

    app = typer.Typer(cls=root_group({}))

    @app.command()
    def run() -> None:
        raise error

    @app.command()
    def other() -> None:  # a second command keeps "run" a subcommand
        pass

    return app


@pytest.mark.parametrize(
    "error", ["abort", KeyboardInterrupt(), EOFError(), "prompt-cancelled"]
)
def test_cancelled_run_exits_with_the_cancelled_status(error, isolated) -> None:
    import typer

    from titan._wizard_ui import PromptCancelled

    error = {"abort": typer.Abort(), "prompt-cancelled": PromptCancelled()}.get(
        error, error
    )
    result = CliRunner().invoke(_app_raising(error), ["run"])
    assert result.exit_code == EXIT_CODES["cancelled"] == 130
    assert result.stderr.strip() == "Cancelled."


def test_wizard_cancel_and_quit_statuses(capsys) -> None:
    from titan import _wizard_ui as ui

    assert ui.cancelled("Search cancelled.") == EXIT_CODES["cancelled"]
    assert capsys.readouterr().err.strip() == "Search cancelled."
    # Quit unwinds like a cancel, but wizards catch it first and exit 0.
    assert issubclass(ui.WizardQuit, ui.PromptCancelled)


def test_export_dir_follows_titan_data(isolated: Path) -> None:
    assert (
        _config.export_dir("u8", "map-browse")
        == isolated / "data/u8/exports/map-browse"
    )
    assert _config.export_dir("uo") == isolated / "data/uo/exports"


def test_browser_defaults_resolve_when_the_command_runs(isolated: Path) -> None:
    import inspect

    from titan.u8.map_browser_ui import map_browse_cmd

    assert inspect.signature(map_browse_cmd).parameters["output"].default is None


def test_results_file_lists_what_a_command_wrote(
    isolated: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    archive = FlexArchive()
    archive.records = [b"one", b"two"]
    source = isolated / "TEST.FLX"
    archive.save(str(source))
    results = isolated / "results.json"
    monkeypatch.setenv(_results.RESULTS_ENV, str(results))
    out = isolated / "out"
    result = CliRunner().invoke(cli.app, ["flex-extract", str(source), "-o", str(out)])
    assert result.exit_code == 0, result.output
    document = json.loads(results.read_text(encoding="utf-8"))
    written = sorted(path.as_posix() for path in out.rglob("*") if path.is_file())
    assert written and document == {
        "outputs": [out.absolute().as_posix(), *written],
        "exit_code": 0,
    }


def test_results_file_reports_tagged_outputs_and_default_folders(
    isolated: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Commands report their output parameter (and default export folder)
    without calling record_output themselves."""
    import typer

    from titan._cli_aliases import root_group
    from titan._config import export_output
    from titan._meta import meta

    app = typer.Typer(cls=root_group({}))

    @app.command("one")
    @meta(results=("file",), params={"output": "output-file"})
    def one(output: str) -> None:
        Path(output).write_text("x")

    @app.command("many")
    @meta(results=("files",), params={"output": "output-dir"})
    def many(output: str = None) -> None:  # type: ignore[assignment]
        folder = Path(export_output(output, "u9", "many"))
        folder.mkdir(parents=True)
        (folder / "a.txt").write_text("a")

    @app.command("broken")
    @meta(results=("file",), params={"output": "output-file"})
    def broken(output: str) -> None:
        raise SystemExit(1)

    results = isolated / "results.json"
    monkeypatch.setenv(_results.RESULTS_ENV, str(results))

    def run(*args: str) -> dict:
        result = CliRunner().invoke(app, list(args))
        document = json.loads(results.read_text(encoding="utf-8"))
        assert document["exit_code"] == result.exit_code
        return document

    target = isolated / "one.txt"
    assert run("one", str(target))["outputs"] == [target.absolute().as_posix()]
    folder = isolated / "data" / "u9" / "exports" / "many"
    assert run("many")["outputs"] == [
        folder.as_posix(),
        (folder / "a.txt").as_posix(),
    ]
    # Nothing that doesn't exist is reported.
    assert run("broken", str(isolated / "never.txt"))["outputs"] == []
    monkeypatch.delenv(_results.RESULTS_ENV)
    results.unlink()
    CliRunner().invoke(app, ["one", str(target)])
    assert not results.exists() and _results.recorded_outputs() == []


def test_results_file_records_a_failed_run(
    isolated: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    results = isolated / "results.json"
    monkeypatch.setenv(_results.RESULTS_ENV, str(results))
    result = CliRunner().invoke(cli.app, ["u6", "actor-list"])
    assert result.exit_code == 78
    assert json.loads(results.read_text(encoding="utf-8")) == {
        "outputs": [],
        "exit_code": 78,
    }
