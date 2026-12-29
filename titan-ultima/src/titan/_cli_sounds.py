"""``soundset-list``/``soundset-export`` and ``track-list``/``track-export``: the same
commands in every game's group.

A game's group adds them with :func:`add_sound_commands`; which sets of sounds and songs
the game has comes from its ``sound_list`` module (:func:`titan._meta.list_sounds`), and
writing them from :mod:`titan.audio`.
"""

# No ``from __future__ import annotations``: the options' texts depend on what a command is
# about, and typer couldn't look up annotations that name a function's own variables.

__all__ = ["add_sound_commands"]

import json
import sys
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Annotated, Any, Literal, Optional

import typer

from titan._cli_aliases import TextOrJson, without_options
from titan._cli_archives import flavor_for
from titan._config import DEFAULT_OUTPUT, export_output
from titan._meta import (
    SOUND_COMMANDS,
    Flavor,
    SoundSetInfo,
    get_game,
    list_sounds,
    meta,
)
from titan.archives import parse_entries
from titan.audio import Sound, export_sounds
from titan.errors import InstallNotFoundError, InvalidDataError, exit_code


@dataclass(frozen=True)
class _Kind:
    """The words of one subject's commands."""

    subject: str
    option: str
    """The option that takes sounds' numbers."""
    things: str
    """What its sets hold."""
    keys: str
    """Some sets' keys."""

    @property
    def export(self) -> str:
        return SOUND_COMMANDS[self.subject]

    @property
    def list(self) -> str:
        return self.export.replace("-export", "-list")


_KINDS = (
    _Kind("sounds", "--sounds", "sounds", "effects, speech, ..."),
    _Kind("music", "--tracks", "songs", "music, introduction, ..."),
)


def _find(flavor: Flavor, kind: _Kind, name: str) -> SoundSetInfo:
    """The set called *name*, by its key or its title."""
    sets = list_sounds(flavor, subject=kind.subject)
    for info in sets:
        if name.casefold() in (info.key.casefold(), info.title.casefold()):
            return info
    if not sets:
        raise InstallNotFoundError(
            f"the files with the game's {kind.things} weren't found"
        )
    known = ", ".join(info.key for info in sets)
    raise typer.BadParameter(f"no set called {name!r} (there is {known})")


def _facts(info: SoundSetInfo) -> dict[str, Any]:
    return {
        "key": info.key,
        "title": info.title,
        "mt32": info.mt32,
        "notes": list(info.notes),
    }


def _length(seconds: Optional[float]) -> str:
    """``0:05.2``, or a question mark."""
    if seconds is None:
        return "?"
    tenths = round(seconds * 10)
    return f"{tenths // 600}:{tenths % 600 // 10:02d}.{tenths % 10}"


def cmd_sound_list(args: SimpleNamespace) -> int:
    """List a game's sets of sounds, or the sounds of one."""
    flavor = flavor_for(args.game_id, args.mod)
    if args.sound_set is None:
        sets = list_sounds(flavor, subject=args.kind.subject)
        if args.json_output:
            print(json.dumps([_facts(info) for info in sets], indent=2))
            return 0
        width = max((len(info.key) for info in sets), default=3)
        print(f"{'Set':<{width}}  Holds")
        for info in sets:
            print(f"{info.key:<{width}}  {'; '.join((info.title, *info.notes))}")
        return 0
    info = _find(flavor, args.kind, args.sound_set)
    sounds = info.open().sounds
    if args.json_output:
        rows = [
            {
                "index": sound.index,
                "name": sound.name,
                "seconds": None if sound.seconds is None else round(sound.seconds, 3),
                "note": sound.note,
            }
            for sound in sounds
        ]
        print(json.dumps({**_facts(info), "sounds": rows}, indent=2))
        return 0
    print(f"{info.title} — {'; '.join(info.notes)} — {len(sounds)} {info.noun}s")
    print(f"{info.noun.capitalize():>9}  {'Length':>7}  Name")
    for sound in sounds:
        note = f"  ({sound.note})" if sound.note else ""
        row = f"{sound.index:>9}  {_length(sound.seconds):>7}  {sound.name}{note}"
        print(row.rstrip())
    return 0


def cmd_sound_export(args: SimpleNamespace) -> int:
    """Write all of a set's sounds as files, or some."""
    option = args.kind.option
    flavor = flavor_for(args.game_id, args.mod)
    info = _find(flavor, args.kind, args.sound_set)
    try:
        indices = None if args.numbers is None else parse_entries(args.numbers)
    except ValueError as error:
        raise typer.BadParameter(str(error), param_hint=option) from error
    sounds = info.open()
    if indices is not None:
        there = [index for index in indices if index in sounds]
        if not there:
            raise typer.BadParameter(
                f"{info.title}: there is no {info.noun} {args.numbers}",
                param_hint=option,
            )
        if len(there) < len(indices):
            print(f"  {len(indices) - len(there)} of these numbers have no {info.noun}")
        indices = there
    game = get_game(args.game_id)
    # A mod's sounds, and each of Ultima VII's two games', have a folder of their own.
    own = [flavor.args[name] for name in ("game", "mod") if flavor.args.get(name)]
    name = "/".join((args.kind.export, *own, info.key))
    folder = export_output(args.output, game.cli_group if game else args.game_id, name)
    problems: list[Exception] = []

    def report(sound: Sound, error: InvalidDataError) -> None:
        problems.append(error)
        print(f"ERROR: {info.noun} {sound.index}: {error}", file=sys.stderr)

    export_sounds(sounds, Path(folder), indices, gm=args.gm, report=report)
    count = (len(sounds) if indices is None else len(indices)) - len(problems)
    plural = info.noun if count == 1 else f"{info.noun}s"
    print(f"Exported {count} {plural} from {info.title} -> {folder}")
    return exit_code(problems[0]) if problems else 0


def add_sound_commands(app: typer.Typer, *game_ids: str) -> None:
    """Add the commands for the sounds the games of *app*'s group have: one game, or
    Ultima VII's two, told apart with ``--game``."""
    game = get_game(game_ids[0])
    assert game is not None and game.sounds, f"{game_ids[0]} lists no sounds"
    for kind in _KINDS:
        if kind.subject in game.sound_subjects:
            _add(app, kind, game_ids)


def _add(app: typer.Typer, kind: _Kind, game_ids: tuple[str, ...]) -> None:
    help_text = f"The set of {kind.things}, as {kind.list} names it ({kind.keys})"
    argument = typer.Argument(metavar="SET", help=help_text)
    ListSet = Annotated[Optional[str], argument]
    ExportSet = Annotated[str, argument]
    Numbers = Annotated[
        Optional[str],
        typer.Option(kind.option, help="Their numbers, e.g. 3,7-9 (default: all)"),
    ]
    Gm = Annotated[
        bool,
        typer.Option(
            "--gm",
            help="Music for the MT-32 with General MIDI's instruments, "
            "which today's players have",
        ),
    ]
    Output = Annotated[
        TextOrJson,
        typer.Option("--format", help="Output format: text (default) or json"),
    ]
    Folder = Annotated[
        Optional[str],
        typer.Option("-o", "--output-dir", help="Output directory" + DEFAULT_OUTPUT),
    ]
    Game = Annotated[
        Literal["bg", "si"],
        typer.Option("--game", help="Black Gate (bg) or Serpent Isle (si)"),
    ]
    Mod = Annotated[
        Optional[str], typer.Option("--mod", help="Mod or Exult game to use (see mods)")
    ]
    two = len(game_ids) > 1
    more = {"mod": "mod"} if two else {}
    left_out = set() if two else {"game", "mod"}

    def game_id(game: str) -> str:
        return f"u7{game}" if two else game_ids[0]

    def list_cmd(
        sound_set: ListSet = None,
        game: Game = "bg",
        mod: Mod = None,
        output_format: Output = TextOrJson.text,
    ) -> None:
        args = SimpleNamespace(
            kind=kind,
            game_id=game_id(game),
            mod=mod,
            sound_set=sound_set,
            json_output=output_format is TextOrJson.json,
        )
        raise SystemExit(cmd_sound_list(args))

    def export_cmd(
        sound_set: ExportSet,
        numbers: Numbers = None,
        gm: Gm = False,
        game: Game = "bg",
        mod: Mod = None,
        output: Folder = None,
    ) -> None:
        args = SimpleNamespace(
            kind=kind,
            game_id=game_id(game),
            mod=mod,
            sound_set=sound_set,
            numbers=numbers,
            gm=gm,
            output=output,
        )
        raise SystemExit(cmd_sound_export(args))

    if kind.subject != "music":
        left_out.add("gm")
        files = "WAV files, or the MP3 or Ogg files the game has"
    else:
        files = "MIDI files, or the recordings the game has"
    app.command(
        kind.list,
        help=f"List the game's sets of {kind.things}, or what is in one.",
    )(
        meta(
            subject=kind.subject,
            action="view",
            results=("text", "json"),
            params={"output_format": "format", **more},
        )(without_options(list_cmd, left_out))
    )
    app.command(
        kind.export,
        help=f"Export a set of {kind.things} as {files}: all, or those {kind.option} names.",
    )(
        meta(
            subject=kind.subject,
            action="export",
            results=("files",),
            params={"output": "output-dir", **more},
        )(without_options(export_cmd, left_out))
    )
