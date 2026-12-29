"""``modelset-list`` and ``modelset-export``: the same commands in the group of every game
that has 3D models.

A game's group adds them with :func:`add_model_commands`; the models come from its
``model_list`` module (:func:`titan._meta.list_models`), and writing them from
:mod:`titan.models`.
"""

from __future__ import annotations

__all__ = ["add_model_commands"]

import json
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Annotated, Any, Literal, Optional

import typer

from titan._cli_aliases import TextOrJson
from titan._cli_archives import flavor_for
from titan._config import DEFAULT_OUTPUT, export_output
from titan._meta import (
    MODEL_COMMAND,
    Flavor,
    ModelSetInfo,
    get_game,
    list_models,
    meta,
)
from titan.archives import parse_entries
from titan.errors import InstallNotFoundError, InvalidDataError, exit_code
from titan.models import ModelEntry, ModelSet, View, export_models

_OPTION = "--models"


def _sets(flavor: Flavor) -> list[ModelSetInfo]:
    sets = list_models(flavor)
    if not sets:
        raise InstallNotFoundError("the files with the game's 3D models weren't found")
    return sets


def _find(flavor: Flavor, name: str) -> ModelSetInfo:
    """The set called *name*, by its key or its title."""
    sets = _sets(flavor)
    for info in sets:
        if name.casefold() in (info.key.casefold(), info.title.casefold()):
            return info
    known = ", ".join(info.key for info in sets)
    raise typer.BadParameter(f"no set called {name!r} (there is {known})")


def _facts(info: ModelSetInfo) -> dict[str, Any]:
    return {"key": info.key, "title": info.title, "notes": list(info.notes)}


def _plural(count: int, noun: str) -> str:
    return f"{count:,} {noun}" + ("" if count == 1 else "s")


def _chosen(
    models: ModelSet, info: ModelSetInfo, numbers: Optional[str]
) -> Optional[list[int]]:
    """The models *numbers* names; ``None`` for all of them."""
    if numbers is None:
        return None
    try:
        indices = parse_entries(numbers)
    except ValueError as error:
        raise typer.BadParameter(str(error), param_hint=_OPTION) from error
    there = [index for index in indices if index in models]
    if not there:
        raise typer.BadParameter(
            f"{info.title}: there is no {info.noun} {numbers}", param_hint=_OPTION
        )
    return there


def cmd_model_list(args: SimpleNamespace) -> int:
    """List a game's sets of 3D models, those of one, or all about some."""
    flavor = flavor_for(args.game_id, None)
    if args.model_set is None:
        if args.numbers is not None:
            raise typer.BadParameter(
                "say which set the numbers are from (modelset-list lists them)",
                param_hint=_OPTION,
            )
        sets = _sets(flavor)
        if args.json_output:
            print(json.dumps([_facts(info) for info in sets], indent=2))
            return 0
        width = max(len(info.key) for info in sets)
        print(f"{'Set':<{width}}  Holds")
        for info in sets:
            print(f"{info.key:<{width}}  {'; '.join((info.title, *info.notes))}")
        return 0
    info = _find(flavor, args.model_set)
    models = info.open()
    chosen = _chosen(models, info, args.numbers)
    rows: list[dict[str, Any]] = []
    for entry in map(models.entry, chosen) if chosen is not None else models.entries:
        row = {"number": entry.index, "name": entry.name, "note": entry.note}
        if chosen is not None:
            model = models.read(entry.index)
            row["size"] = [round(side, 3) for side in model.size]
            row["details"] = dict(model.details)
        rows.append(row)
    if args.json_output:
        print(json.dumps({**_facts(info), "models": rows}, indent=2))
        return 0
    if chosen is None:
        print(f"{info.title} \N{EM DASH} {_plural(len(models), info.noun)}")
    for row in rows:
        note = f"  ({row['note']})" if row["note"] else ""
        print(f"{row['number']:>5}  {row['name']}{note}")
        if chosen is not None:
            width, height, depth = row["size"]
            print(f"       size: {width:g} wide, {height:g} high, {depth:g} deep")
            for key, value in row["details"].items():
                print(f"       {key.replace('_', ' ')}: {value}")
    return 0


def cmd_model_export(args: SimpleNamespace) -> int:
    """Write all of a set's models, or some, a file each."""
    flavor = flavor_for(args.game_id, None)
    info = _find(flavor, args.model_set)
    models = info.open()
    chosen = _chosen(models, info, args.numbers)
    game = get_game(args.game_id)
    group = game.cli_group if game else args.game_id
    folder = Path(export_output(args.output, group, f"{MODEL_COMMAND}/{info.key}"))
    problems: list[Exception] = []

    def report(entry: ModelEntry, error: InvalidDataError) -> None:
        problems.append(error)
        print(f"ERROR: {info.noun} {entry.index}: {error}", file=sys.stderr)

    written = export_models(
        models,
        folder,
        chosen,
        kind=args.format,
        size=args.size,
        view=View(args.turn, args.tilt),
        report=report,
    )
    print(f"Exported {_plural(len(written), info.noun)} of {info.title} -> {folder}")
    return exit_code(problems[0]) if problems else 0


_SET = typer.Argument(
    metavar="SET", help="The set of models, as modelset-list names it (things, ...)"
)
_NUMBERS = typer.Option(_OPTION, help="Their numbers, e.g. 3,7-9 (default: all)")


def add_model_commands(app: typer.Typer, game_id: str) -> None:
    """Add the commands for the 3D models of the game *app* is the group of."""
    game = get_game(game_id)
    assert game is not None and game.models, f"{game_id} lists no models"

    @app.command(
        "modelset-list",
        help="List the game's sets of 3D models, what is in one, or all about some.",
    )
    @meta(
        subject="models",
        action="view",
        results=("text", "json"),
        params={"output_format": "format"},
    )
    def modelset_list(
        model_set: Annotated[Optional[str], _SET] = None,
        numbers: Annotated[Optional[str], _NUMBERS] = None,
        output_format: Annotated[
            TextOrJson,
            typer.Option("--format", help="Output format: text (default) or json"),
        ] = TextOrJson.text,
    ) -> None:
        args = SimpleNamespace(
            game_id=game_id,
            model_set=model_set,
            numbers=numbers,
            json_output=output_format is TextOrJson.json,
        )
        raise SystemExit(cmd_model_list(args))

    @app.command(
        MODEL_COMMAND,
        help="Export a set of 3D models with their textures as GLB files, or as pictures: "
        f"all, or those {_OPTION} names.",
    )
    @meta(
        subject="models",
        action="export",
        results=("files",),
        params={"output": "output-dir", "output_format": "format"},
    )
    def modelset_export(
        model_set: Annotated[str, _SET],
        numbers: Annotated[Optional[str], _NUMBERS] = None,
        output_format: Annotated[
            Literal["glb", "png"],
            typer.Option(
                "--format",
                help="For 3D programs such as Blender (glb), or a picture (png)",
            ),
        ] = "glb",
        size: Annotated[
            int,
            typer.Option(
                min=16, max=4096, help="Width and height of a picture, in pixels"
            ),
        ] = 512,
        turn: Annotated[
            float, typer.Option(help="For a picture: degrees to turn the model")
        ] = 30.0,
        tilt: Annotated[
            float,
            typer.Option(
                min=-90, max=90, help="For a picture: degrees to look down on it"
            ),
        ] = 15.0,
        output: Annotated[
            Optional[str],
            typer.Option(
                "-o", "--output-dir", help="Output directory" + DEFAULT_OUTPUT
            ),
        ] = None,
    ) -> None:
        args = SimpleNamespace(
            game_id=game_id,
            model_set=model_set,
            numbers=numbers,
            format=output_format,
            size=size,
            turn=turn,
            tilt=tilt,
            output=output,
        )
        raise SystemExit(cmd_model_export(args))
