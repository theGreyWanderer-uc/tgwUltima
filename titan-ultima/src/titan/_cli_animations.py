"""``animset-list`` and ``animset-export``: the same commands in the group of every game in
which something moves.

A game's group adds them with :func:`add_animation_commands`; the animations come from its
``animation_list`` module (:func:`titan._meta.list_animations`), and writing them from
:mod:`titan.animations`.
"""

# No ``from __future__ import annotations``: typer doesn't look up the annotations of a
# command that ``without_options`` changed.

__all__ = ["add_animation_commands"]

import json
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Annotated, Any, Literal, Optional

import typer

from titan._cli_aliases import TextOrJson, without_options
from titan._cli_archives import flavor_for
from titan._config import DEFAULT_OUTPUT, export_output
from titan._draw3d import View
from titan._meta import (
    ANIMATION_COMMAND,
    AnimationSetInfo,
    Flavor,
    get_game,
    list_animations,
    meta,
)
from titan.animations import AnimationSet, Figure, Move, export_animations
from titan.archives import parse_entries
from titan.errors import InstallNotFoundError, InvalidDataError, exit_code

_SOLID = {"u5laz", "u9"}
"""The games whose animations are 3D models: drawn from any side, and not enlarged."""
_FIGURES, _MOVES, _FACING = "--figures", "--moves", "--facing"
_MANY = 1000
"""So many animations take long enough to say how many there are beforehand."""


def _sets(flavor: Flavor) -> list[AnimationSetInfo]:
    sets = list_animations(flavor)
    if not sets:
        raise InstallNotFoundError("the files with the game's animations weren't found")
    return sets


def _find(flavor: Flavor, name: str) -> AnimationSetInfo:
    """The set called *name*, by its key or its title."""
    sets = _sets(flavor)
    for info in sets:
        if name.casefold() in (info.key.casefold(), info.title.casefold()):
            return info
    known = ", ".join(info.key for info in sets)
    raise typer.BadParameter(f"no set called {name!r} (there is {known})")


def _facts(info: AnimationSetInfo) -> dict[str, Any]:
    return {"key": info.key, "title": info.title, "notes": list(info.notes)}


def _plural(count: int, noun: str) -> str:
    return f"{count:,} {noun}" + ("" if count == 1 else "s")


def _numbers(text: Optional[str], option: str) -> Optional[list[int]]:
    if text is None:
        return None
    try:
        return parse_entries(text)
    except ValueError as error:
        raise typer.BadParameter(str(error), param_hint=option) from error


def _chosen(
    animations: AnimationSet, info: AnimationSetInfo, numbers: Optional[str]
) -> tuple[Figure, ...]:
    """The figures *numbers* names; all of them for ``None``."""
    indices = _numbers(numbers, _FIGURES)
    if indices is None:
        return animations.figures
    there = tuple(animations.figure(n) for n in indices if n in animations)
    if not there:
        raise typer.BadParameter(
            f"{info.title}: there is no {info.noun} {numbers}", param_hint=_FIGURES
        )
    return there


def _sides(move: Move) -> str:
    return f"  (from {', '.join(move.facings)})" if len(move.facings) > 1 else ""


def cmd_animation_list(args: SimpleNamespace) -> int:
    """List a game's sets of animations, the figures of one, or the moves of some."""
    flavor = flavor_for(args.game_id, args.mod)
    if args.animation_set is None:
        if args.numbers is not None:
            raise typer.BadParameter(
                "say which set the numbers are from (animset-list lists them)",
                param_hint=_FIGURES,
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
    info = _find(flavor, args.animation_set)
    animations = info.open()
    figures = _chosen(animations, info, args.numbers)
    whole = args.numbers is not None
    if args.json_output:
        rows = [
            {
                "number": figure.index,
                "name": figure.name,
                "note": figure.note,
                "moves": [
                    {
                        "number": move.index,
                        "name": move.name,
                        "note": move.note,
                        "facings": list(move.facings),
                    }
                    for move in figure.moves
                ]
                if whole
                else len(figure.moves),
            }
            for figure in figures
        ]
        print(json.dumps({**_facts(info), "figures": rows}, indent=2))
        return 0
    if not whole:
        print(f"{info.title} \N{EM DASH} {_plural(len(animations), info.noun)}")
    for figure in figures:
        note = f"  ({figure.note})" if figure.note else ""
        moves = "" if whole else f"  [{_plural(len(figure.moves), 'move')}]"
        print(f"{figure.index:>5}  {figure.name}{note}{moves}")
        for move in figure.moves if whole else ():
            note = f"  ({move.note})" if move.note else ""
            print(f"       {move.index:>4}  {move.name}{note}{_sides(move)}")
    return 0


def _wanted(
    figures: tuple[Figure, ...], moves: Optional[list[int]], facing: str
) -> int:
    """How many animations there are to write; a usage error when it's none."""
    chosen = [
        move
        for figure in figures
        for move in figure.moves
        if moves is None or move.index in moves
    ]
    if not chosen:
        raise typer.BadParameter("none of them has such a move", param_hint=_MOVES)
    if not facing:
        return sum(max(1, len(move.facings)) for move in chosen)
    count = sum(facing in move.facings or not move.facings for move in chosen)
    if not count:
        sides = ", ".join(dict.fromkeys(s for move in chosen for s in move.facings))
        raise typer.BadParameter(
            f"nothing is to be seen from {facing!r} (there is {sides})",
            param_hint=_FACING,
        )
    return count


def cmd_animation_export(args: SimpleNamespace) -> int:
    """Write moves of all of a set's figures, or of some."""
    flavor = flavor_for(args.game_id, args.mod)
    info = _find(flavor, args.animation_set)
    animations = info.open()
    figures = _chosen(animations, info, args.numbers)
    moves = _numbers(args.moves, _MOVES)
    facing = args.facing.strip().lower() if args.facing else ""
    count = _wanted(figures, moves, facing)
    if count >= _MANY:
        print(
            f"Writing {count:,} animations of {_plural(len(figures), info.noun)}: "
            f"{_FIGURES} and {_MOVES} take less",
            file=sys.stderr,
        )
    game = get_game(args.game_id)
    group = game.cli_group if game else args.game_id
    # A mod's animations, and each of Ultima VII's two games', have a folder of their own.
    own = [flavor.args[name] for name in ("game", "mod") if flavor.args.get(name)]
    folder = Path(
        export_output(args.output, group, "/".join((ANIMATION_COMMAND, *own, info.key)))
    )
    problems: list[Exception] = []

    def report(figure: Figure, move: Move, error: InvalidDataError) -> None:
        problems.append(error)
        print(
            f"ERROR: {info.noun} {figure.index}, move {move.index}: {error}",
            file=sys.stderr,
        )

    written = export_animations(
        animations,
        folder,
        [figure.index for figure in figures],
        moves=moves,
        facing=facing,
        kind=args.format,
        size=args.size,
        scale=args.scale,
        view=View(args.turn, args.tilt),
        report=report,
    )
    print(f"Exported {_plural(len(written), 'file')} of {info.title} -> {folder}")
    return exit_code(problems[0]) if problems else 0


_SET = typer.Argument(
    metavar="SET",
    help="The set of animations, as animset-list names it (creatures, ...)",
)
_NUMBERS = typer.Option(_FIGURES, help="Their numbers, e.g. 3,7-9 (default: all)")
_GAME = typer.Option("--game", help="Black Gate (bg) or Serpent Isle (si)")
_MOD = typer.Option("--mod", help="Mod or Exult game to use (see mods)")


def add_animation_commands(app: typer.Typer, *game_ids: str) -> None:
    """Add the commands for what moves in the games of *app*'s group: one game, or
    Ultima VII's two, told apart with ``--game``."""
    game = get_game(game_ids[0])
    assert game is not None and game.animations, f"{game_ids[0]} lists no animations"
    two = len(game_ids) > 1
    more = {"mod": "mod"} if two else {}
    left_out = set() if two else {"game", "mod"}
    solid = game_ids[0] in _SOLID
    left_out |= {"facing", "scale"} if solid else {"size", "turn", "tilt"}

    def game_id(game: str) -> str:
        return f"u7{game}" if two else game_ids[0]

    def animset_list(
        animation_set: Annotated[Optional[str], _SET] = None,
        numbers: Annotated[Optional[str], _NUMBERS] = None,
        game: Annotated[Literal["bg", "si"], _GAME] = "bg",
        mod: Annotated[Optional[str], _MOD] = None,
        output_format: Annotated[
            TextOrJson,
            typer.Option("--format", help="Output format: text (default) or json"),
        ] = TextOrJson.text,
    ) -> None:
        args = SimpleNamespace(
            game_id=game_id(game),
            mod=mod,
            animation_set=animation_set,
            numbers=numbers,
            json_output=output_format is TextOrJson.json,
        )
        raise SystemExit(cmd_animation_list(args))

    def animset_export(
        animation_set: Annotated[str, _SET],
        numbers: Annotated[Optional[str], _NUMBERS] = None,
        moves: Annotated[
            Optional[str],
            typer.Option(
                _MOVES,
                help="Numbers of their moves, as animset-list lists them (default: all)",
            ),
        ] = None,
        facing: Annotated[
            Optional[str],
            typer.Option(_FACING, help="Seen from this side only (south, west, ...)"),
        ] = None,
        game: Annotated[Literal["bg", "si"], _GAME] = "bg",
        mod: Annotated[Optional[str], _MOD] = None,
        output_format: Annotated[
            Optional[Literal["gif", "png"]],
            typer.Option(
                "--format",
                help="One moving picture for each move (gif), or all its pictures (png). "
                "Without it, a film with sound becomes a video, anything else a GIF",
            ),
        ] = None,
        scale: Annotated[
            int, typer.Option(min=1, max=16, help="How many times as large")
        ] = 1,
        size: Annotated[
            int,
            typer.Option(min=16, max=4096, help="Width and height, in pixels"),
        ] = 320,
        turn: Annotated[
            float, typer.Option(help="Degrees to turn the 3D model")
        ] = 30.0,
        tilt: Annotated[
            float,
            typer.Option(min=-90, max=90, help="Degrees to look down on it"),
        ] = 15.0,
        output: Annotated[
            Optional[str],
            typer.Option(
                "-o", "--output-dir", help="Output directory" + DEFAULT_OUTPUT
            ),
        ] = None,
    ) -> None:
        args = SimpleNamespace(
            game_id=game_id(game),
            mod=mod,
            animation_set=animation_set,
            numbers=numbers,
            moves=moves,
            facing=facing,
            format=output_format,
            scale=scale,
            size=size,
            turn=turn,
            tilt=tilt,
            output=output,
        )
        raise SystemExit(cmd_animation_export(args))

    app.command(
        "animset-list",
        help="List the game's sets of animations, who and what is in one, or the moves of "
        "some.",
    )(
        meta(
            subject="animations",
            action="view",
            results=("text", "json"),
            params={"output_format": "format", **more},
        )(without_options(animset_list, left_out))
    )
    app.command(
        ANIMATION_COMMAND,
        help="Export animations as GIFs, or each of their pictures as PNG: of all in a "
        f"set, or those {_FIGURES} names.",
    )(
        meta(
            subject="animations",
            action="export",
            results=("files",),
            params={"output": "output-dir", "output_format": "format", **more},
        )(without_options(animset_export, left_out))
    )
