"""Tests for U3 generation, native-map bridging, and render prompting."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest
from typer.testing import CliRunner

from titan._config import export_dir
from titan.cli import app
from titan.errors import InstallNotFoundError, exit_code
from titan.u3 import cli as u3_cli
from titan.u3 import u3_nes_map_create as u3_map_create
from titan.u3.u3_nes_map_create import U3NesMapCreateResult
from titan.u3.u3_nes_sosaria import LANDS
from titan.u7 import install as u7_install
from titan.u7.native_map_create import U7NativeMapCreateResult


def _native_result(tmp_path: Path, *, dry_run: bool = False) -> U7NativeMapCreateResult:
    return U7NativeMapCreateResult(
        map_directory=str(tmp_path / "output" / "map04"),
        gamedat_directory=None,
        map_number=4,
        dry_run=dry_run,
        empty_map=False,
        materialized_empty_map=False,
        u7map_bytes=73728,
        ifix_files=144,
        fixed_objects=10,
        chunks_action="create",
        chunks_path=str(tmp_path / "output" / "u7chunks"),
        definitions_written=20,
        definitions_appended=0,
        remapped_definition_references=0,
    )


def _u3_result(tmp_path: Path) -> U3NesMapCreateResult:
    return U3NesMapCreateResult(
        map_number=4,
        seed=42,
        json_path=None,
        json_only=False,
        dry_run=False,
        counts={"definitions": 20, "fixed_objects": 10},
        generation={"seed": 42},
        native_map=_native_result(tmp_path),
    )


def test_u3_generation_document_flows_into_shared_native_writer(
    tmp_path: Path, monkeypatch
) -> None:
    document = {
        "map_number": 0,
        "counts": {"definitions": 20, "fixed_objects": 10},
        "generation": {"seed": 42},
    }
    captured: dict[str, object] = {}
    monkeypatch.setattr(
        u3_map_create,
        "load_u7_map_document",
        lambda path: {"source": str(path)},
    )
    monkeypatch.setattr(
        u3_map_create,
        "build_u3_nes_map_document",
        lambda source, land, seed: document,
    )

    def capture_native(output_root, map_number, **kwargs):
        captured.update(
            output_root=output_root,
            map_number=map_number,
            **kwargs,
        )
        return _native_result(tmp_path)

    monkeypatch.setattr(u3_map_create, "create_u7_native_map", capture_native)

    result = u3_map_create.create_u3_nes_map(
        "si_source.json",
        tmp_path / "output",
        map_number=4,
        seed=42,
    )

    assert result.native_map is not None
    assert document["map_number"] == 4
    assert captured["source_document"] is document
    assert captured["source_label"] == "titan.u3.map-create"


def test_u3_nes_map_create_forwards_native_options_and_no_render(
    tmp_path: Path, monkeypatch
) -> None:
    captured: dict[str, object] = {}

    def capture_create(source, output_root, **kwargs):
        captured.update(source=source, output_root=output_root, **kwargs)
        return _u3_result(tmp_path)

    monkeypatch.setattr(u3_cli, "create_u3_nes_map", capture_create)
    result = CliRunner().invoke(
        app,
        [
            "u3",
            "map-create",
            "si_source.json",
            "--output-root",
            str(tmp_path / "output"),
            "--map-num",
            "4",
            "--seed",
            "42",
            "--overwrite-map",
            "--update-chunks",
            "--no-render",
        ],
    )

    assert result.exit_code == 0, result.output
    assert captured["source"] == "si_source.json"
    assert captured["output_root"] == str(tmp_path / "output")
    assert captured["map_number"] == 4
    assert captured["seed"] == 42
    assert captured["overwrite_map"] is True
    assert captured["update_chunks"] is True
    assert "Created native U7 map 04" in result.output


def test_interactive_post_create_question_can_render_classic_map(
    tmp_path: Path, monkeypatch
) -> None:
    prompts: list[tuple[str, bool]] = []
    rendered: list[SimpleNamespace] = []

    monkeypatch.setattr(
        u3_cli,
        "create_u3_nes_map",
        lambda *args, **kwargs: _u3_result(tmp_path),
    )
    monkeypatch.setattr(u3_cli, "_is_interactive_terminal", lambda: True)

    def confirm_render(message: str, default: bool) -> bool:
        prompts.append((message, default))
        return True

    monkeypatch.setattr(
        u3_cli.typer,
        "confirm",
        confirm_render,
    )

    def capture_render(args: SimpleNamespace) -> int:
        rendered.append(args)
        return 0

    monkeypatch.setattr(
        u3_cli,
        "_render_created_map",
        capture_render,
    )

    result = CliRunner().invoke(
        app,
        [
            "u3",
            "map-create",
            "si_source.json",
            "--output-root",
            str(tmp_path / "output"),
        ],
    )

    assert result.exit_code == 0, result.output
    assert prompts == [
        ("Would you also like to render it in classic isometric format?", False)
    ]
    assert len(rendered) == 1
    assert rendered[0].map_num == 4


def test_noninteractive_create_does_not_prompt_or_render(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setattr(
        u3_cli,
        "create_u3_nes_map",
        lambda *args, **kwargs: _u3_result(tmp_path),
    )
    monkeypatch.setattr(u3_cli, "_is_interactive_terminal", lambda: False)
    monkeypatch.setattr(
        u3_cli.typer,
        "confirm",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("prompted")),
    )
    monkeypatch.setattr(
        u3_cli,
        "_render_created_map",
        lambda args: (_ for _ in ()).throw(AssertionError("rendered")),
    )

    result = CliRunner().invoke(
        app,
        [
            "u3",
            "map-create",
            "si_source.json",
            "--output-root",
            str(tmp_path / "output"),
        ],
    )

    assert result.exit_code == 0, result.output


def test_without_a_json_the_terrain_comes_from_serpent_isle_itself(
    tmp_path: Path, monkeypatch
) -> None:
    read: list[tuple[str, str]] = []
    sources: list[object] = []

    def read_game(static, *, game, include_shape_metadata):
        read.append((str(static), game))
        return {"source": "game"}

    def build(source, land, seed):
        sources.append((source, land))
        return {"counts": {}, "generation": {"seed": seed}}

    monkeypatch.setattr(u3_map_create, "build_u7_map_document", read_game)
    monkeypatch.setattr(u3_map_create, "build_u3_nes_map_document", build)
    monkeypatch.setattr(
        u3_map_create,
        "create_u7_native_map",
        lambda *args, **kwargs: _native_result(tmp_path),
    )

    u3_map_create.create_u3_nes_map(None, tmp_path, si_static="SI/STATIC")
    result = u3_map_create.create_u3_nes_map(
        None, tmp_path, land="ambrosia", si_static="SI/STATIC"
    )

    assert read == [("SI/STATIC", "si")] * 2
    assert sources == [
        ({"source": "game"}, "sosaria"),
        ({"source": "game"}, "ambrosia"),
    ]
    assert result.map_number == 5  # beside Sosaria's 4


def test_without_a_json_or_serpent_isle_there_is_no_map(tmp_path: Path) -> None:
    with pytest.raises(InstallNotFoundError, match="Serpent Isle"):
        u3_map_create.create_u3_nes_map(None, tmp_path / "output")
    assert not (tmp_path / "output").exists()


@pytest.fixture
def made(tmp_path: Path, monkeypatch) -> dict[str, dict]:
    """What the command asks for: of the map (``create``) and of its picture (``render``).
    Serpent Isle is configured, and titan's own folders are in *tmp_path*."""
    asked: dict[str, dict] = {}

    def create(source, output_root, **kwargs):
        asked["create"] = {"source": source, "output_root": output_root, **kwargs}
        number = kwargs["map_number"] or LANDS[kwargs["land"]].map_number
        return replace(_u3_result(tmp_path), map_number=number)

    def render(args: SimpleNamespace) -> int:
        asked["render"] = vars(args)
        return 0

    monkeypatch.setenv("TITAN_DATA", str(tmp_path / "data"))
    monkeypatch.setattr(u3_cli, "create_u3_nes_map", create)
    monkeypatch.setattr(u3_cli, "_is_interactive_terminal", lambda: False)
    monkeypatch.setattr("titan.u7.cli.maps.cmd_map_render", render)
    monkeypatch.setattr(
        u7_install,
        "resolve_u7_static_and_palette",
        lambda game: (f"{game}/STATIC", f"{game}/PALETTES.FLX"),
    )
    return asked


def test_one_step_makes_the_map_and_its_picture(made) -> None:
    result = CliRunner().invoke(app, ["u3", "map-create", "--render"])

    assert result.exit_code == 0, result.output
    create, render = made["create"], made["render"]
    own = str(export_dir("u3", "map-create"))
    assert create["source"] is None
    assert create["si_static"] == "SI/STATIC"
    assert create["output_root"] == render["map_root"] == own
    # In titan's own folder an earlier map is in nobody's way.
    assert create["overwrite_map"] is True and create["update_chunks"] is True
    assert render["game"] == "si" and render["map_num"] == 4
    assert render["resolution"] == 0.25
    assert Path(render["output"]).parent == Path(own).resolve()


def test_ambrosia_gets_a_number_and_a_picture_of_its_own(made) -> None:
    args = ["u3", "map-create", "--render", "--land"]
    pictures = []
    for land, number in (("sosaria", 4), ("ambrosia", 5)):
        result = CliRunner().invoke(app, [*args, land])
        assert result.exit_code == 0, result.output
        assert made["create"]["land"] == land
        assert made["render"]["map_num"] == number
        pictures.append(Path(made["render"]["output"]).name)

    assert pictures == [
        "u3_sosaria_map04_classic.png",
        "u3_ambrosia_map05_classic.png",
    ]


def test_a_folder_of_ones_own_is_not_overwritten_unasked(tmp_path: Path, made) -> None:
    result = CliRunner().invoke(
        app,
        ["u3", "map-create", "-o", str(tmp_path / "mine"), "--static", "other"]
        + ["--render", "--resolution", "full"],
    )

    assert result.exit_code == 0, result.output
    assert made["create"]["output_root"] == str(tmp_path / "mine")
    assert made["create"]["si_static"] == "other"
    assert made["create"]["overwrite_map"] is False
    assert made["create"]["update_chunks"] is False
    assert made["render"]["resolution"] == 1.0
    assert made["render"]["static"] == "other"


def test_the_command_says_that_serpent_isle_is_missing(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setattr(
        u7_install, "resolve_u7_static_and_palette", lambda game: (None, None)
    )

    result = CliRunner().invoke(
        app, ["u3", "map-create", "-o", str(tmp_path / "output"), "--render"]
    )

    assert result.exit_code == exit_code(InstallNotFoundError(""))
    assert "Serpent Isle" in result.output
