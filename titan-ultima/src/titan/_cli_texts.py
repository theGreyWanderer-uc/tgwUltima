"""``bookset-list``/``-export``, ``textset-list``/``-export``, ``talkset-list``/``-export``
and ``scriptset-list``/``-export``: the same commands in every game's group.

A game's group adds them with :func:`add_text_commands`; what is written and said in the game
comes from its ``text_list`` module (:func:`titan._meta.list_texts`), and writing it from
:mod:`titan.texts`.
"""

# No ``from __future__ import annotations``: the options' texts depend on what a command is
# about, and typer couldn't look up annotations that name a function's own variables.

__all__ = ["add_text_commands"]

import json
import re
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
    TEXT_COMMANDS,
    Flavor,
    TextSetInfo,
    get_game,
    list_texts,
    meta,
)
from titan.archives import parse_entries
from titan.errors import InstallNotFoundError, InvalidDataError, exit_code
from titan.texts import (
    TextEntry,
    TextSet,
    export_text_table,
    export_texts,
    text_data,
)


@dataclass(frozen=True)
class _Kind:
    """The words of one subject's commands."""

    subject: str
    option: str
    """The option that takes texts' numbers."""
    things: str
    """What its sets hold."""
    keys: str
    """Some sets' keys."""
    whole: str
    """What one of the texts is, read as a whole."""
    tables: bool = False
    """Whether a set is only ever one table: nobody wants a file for every name."""

    @property
    def export(self) -> str:
        return TEXT_COMMANDS[self.subject]

    @property
    def list(self) -> str:
        return self.export.replace("-export", "-list")


_KINDS = (
    _Kind("books", "--books", "books and signs", "books, signs, ...", "all of some"),
    _Kind(
        "text",
        "--texts",
        "names and game text",
        "objects, messages, ...",
        "only some",
        tables=True,
    ),
    _Kind(
        "conversations",
        "--talks",
        "conversations",
        "people, ...",
        "all that is said in some",
    ),
    _Kind("scripts", "--scripts", "scripts", "usecode, ...", "all of some"),
)


def _sets(flavor: Flavor, kind: _Kind) -> list[TextSetInfo]:
    sets = list_texts(flavor, subject=kind.subject)
    if not sets:
        raise InstallNotFoundError(
            f"the files with the game's {kind.things} weren't found"
        )
    return sets


def _find(flavor: Flavor, kind: _Kind, name: str) -> TextSetInfo:
    """The set called *name*, by its key or its title."""
    sets = _sets(flavor, kind)
    for info in sets:
        if name.casefold() in (info.key.casefold(), info.title.casefold()):
            return info
    known = ", ".join(info.key for info in sets)
    raise typer.BadParameter(f"no set called {name!r} (there is {known})")


def _facts(info: TextSetInfo) -> dict[str, Any]:
    return {"key": info.key, "title": info.title, "notes": list(info.notes)}


def _plural(count: int, noun: str) -> str:
    return f"{count:,} {noun}" + ("" if count == 1 else "s")


def _chosen(
    texts: TextSet, info: TextSetInfo, args: SimpleNamespace
) -> Optional[list[int]]:
    """The texts ``args.numbers`` names; ``None`` for all of them."""
    if args.numbers is None:
        return None
    option = args.kind.option
    try:
        indices = parse_entries(args.numbers)
    except ValueError as error:
        raise typer.BadParameter(str(error), param_hint=option) from error
    there = [index for index in indices if index in texts]
    if not there:
        raise typer.BadParameter(
            f"{info.title}: there is no {info.noun} {args.numbers}", param_hint=option
        )
    return there


def _search(infos: list[TextSetInfo], args: SimpleNamespace) -> int:
    """Show where the texts of some sets have the words ``args.find``."""
    found = []
    for info in infos:
        texts = info.open()
        for hit in texts.find(args.find):
            name = "" if texts.short else texts.entry(hit.index).name
            found.append((info, name, hit))
    if args.json_output:
        rows = [
            {
                "set": info.key,
                "number": hit.index,
                "name": name,
                "excerpt": hit.excerpt,
                "count": hit.count,
            }
            for info, name, hit in found
        ]
        print(json.dumps(rows, indent=2))
        return 0
    if not found:
        print(f"None of the {args.kind.things} has {args.find!r}.")
        return 0
    several = len(infos) > 1
    for info, name, hit in found:
        where = f"{info.key} " if several else ""
        times = f" ({hit.count} times)" if hit.count > 1 else ""
        print(
            f"{where}{hit.index:>5}  {name}{': ' if name else ''}{hit.excerpt}{times}"
        )
    print(f"Found in {_plural(len(found), infos[0].noun if not several else 'text')}.")
    return 0


def cmd_text_list(args: SimpleNamespace) -> int:
    """List a game's sets of texts, those of one, or whole texts; or look for words."""
    kind = args.kind
    flavor = flavor_for(args.game_id, args.mod)
    if args.text_set is None:
        if args.numbers is not None:
            raise typer.BadParameter(
                f"say which set the numbers are from ({kind.list} lists them)",
                param_hint=kind.option,
            )
        if args.find is not None:
            return _search(_sets(flavor, kind), args)
        sets = list_texts(flavor, subject=kind.subject)
        if args.json_output:
            print(json.dumps([_facts(info) for info in sets], indent=2))
            return 0
        width = max((len(info.key) for info in sets), default=3)
        print(f"{'Set':<{width}}  Holds")
        for info in sets:
            print(f"{info.key:<{width}}  {'; '.join((info.title, *info.notes))}")
        return 0
    info = _find(flavor, kind, args.text_set)
    if args.find is not None:
        return _search([info], args)
    texts = info.open()
    chosen = _chosen(texts, info, args)
    if args.json_output:
        if chosen is None:
            rows = [
                {"number": entry.index, "name": entry.name, "note": entry.note}
                for entry in texts.entries
            ]
        else:
            rows = text_data(texts, chosen)
        print(json.dumps({**_facts(info), "texts": rows}, indent=2))
        return 0
    if chosen is not None and not texts.short:
        for at, index in enumerate(chosen):
            entry, text = texts.entry(index), texts.read(index)
            if at:
                print()
            note = f" ({entry.note})" if entry.note else ""
            print(f"{info.noun.capitalize()} {index}: {entry.name}{note}")
            for key, value in text.details.items():
                print(f"  {key.replace('_', ' ')}: {value}")
            print()
            print(text.plain)
        return 0
    if chosen is None:
        print(f"{info.title} \N{EM DASH} {_plural(len(texts), info.noun)}")
    for entry in map(texts.entry, chosen) if chosen is not None else texts.entries:
        note = f"  ({entry.note})" if entry.note else ""
        print(f"{entry.index:>7}  {' '.join(entry.name.split())}{note}")
    return 0


def cmd_text_export(args: SimpleNamespace) -> int:
    """Write all of a set's texts, or some: a file each, or one table."""
    kind = args.kind
    flavor = flavor_for(args.game_id, args.mod)
    info = _find(flavor, kind, args.text_set)
    texts = info.open()
    chosen = _chosen(texts, info, args)
    game = get_game(args.game_id)
    group = game.cli_group if game else args.game_id
    # A mod's texts, and each of Ultima VII's two games', have a folder of their own.
    own = [flavor.args[name] for name in ("game", "mod") if flavor.args.get(name)]
    name = "/".join((kind.export, *own))
    stem = re.sub(r"[^\w.-]+", "_", info.key)
    table = f"{stem}.{args.format}"
    if kind.tables:
        path = Path(export_output(args.output, group, name, table))
    else:
        folder = Path(export_output(args.output, group, f"{name}/{info.key}"))
        path = folder / table
    if args.format != "text":
        count = export_text_table(
            texts, path, chosen, json_format=args.format == "json"
        )
        print(f"Exported {_plural(count, info.noun)} of {info.title} -> {path}")
        return 0
    problems: list[Exception] = []

    def report(entry: TextEntry, error: InvalidDataError) -> None:
        problems.append(error)
        print(f"ERROR: {info.noun} {entry.index}: {error}", file=sys.stderr)

    written = export_texts(texts, folder, chosen, report=report)
    print(f"Exported {_plural(len(written), info.noun)} of {info.title} -> {folder}")
    return exit_code(problems[0]) if problems else 0


def add_text_commands(app: typer.Typer, *game_ids: str) -> None:
    """Add the commands for what is written and said in the games of *app*'s group: one game,
    or Ultima VII's two, told apart with ``--game``."""
    game = get_game(game_ids[0])
    assert game is not None and game.texts, f"{game_ids[0]} lists no texts"
    for kind in _KINDS:
        if kind.subject in game.text_subjects:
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
    Find = Annotated[
        Optional[str],
        typer.Option(
            "--find", help="Look for these words, in one set or in all of them"
        ),
    ]
    Output = Annotated[
        TextOrJson,
        typer.Option("--format", help="Output format: text (default) or json"),
    ]
    Table = Annotated[
        Literal["csv", "json"],
        typer.Option("--format", help="A table for spreadsheets (csv), or json"),
    ]
    Files = Annotated[
        Literal["text", "csv", "json"],
        typer.Option(
            "--format",
            help="A text file each, or all of them in one table (csv) or json file",
        ),
    ]
    File = Annotated[
        Optional[str],
        typer.Option("-o", "--output", help="Output file" + DEFAULT_OUTPUT),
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
        text_set: ListSet = None,
        numbers: Numbers = None,
        find: Find = None,
        game: Game = "bg",
        mod: Mod = None,
        output_format: Output = TextOrJson.text,
    ) -> None:
        args = SimpleNamespace(
            kind=kind,
            game_id=game_id(game),
            mod=mod,
            text_set=text_set,
            numbers=numbers,
            find=find,
            json_output=output_format is TextOrJson.json,
        )
        raise SystemExit(cmd_text_list(args))

    def table_cmd(
        text_set: ExportSet,
        numbers: Numbers = None,
        game: Game = "bg",
        mod: Mod = None,
        output_format: Table = "csv",
        output: File = None,
    ) -> None:
        args = SimpleNamespace(
            kind=kind,
            game_id=game_id(game),
            mod=mod,
            text_set=text_set,
            numbers=numbers,
            format=output_format,
            output=output,
        )
        raise SystemExit(cmd_text_export(args))

    def files_cmd(
        text_set: ExportSet,
        numbers: Numbers = None,
        game: Game = "bg",
        mod: Mod = None,
        output_format: Files = "text",
        output: Folder = None,
    ) -> None:
        args = SimpleNamespace(
            kind=kind,
            game_id=game_id(game),
            mod=mod,
            text_set=text_set,
            numbers=numbers,
            format=output_format,
            output=output,
        )
        raise SystemExit(cmd_text_export(args))

    app.command(
        kind.list,
        help=f"List the game's sets of {kind.things}, what is in one, or {kind.whole}; "
        "or look for words in them.",
    )(
        meta(
            subject=kind.subject,
            action="view",
            results=("text", "json"),
            params={"output_format": "format", **more},
        )(without_options(list_cmd, left_out))
    )
    as_what = "a table" if kind.tables else "text files, or as one table"
    app.command(
        kind.export,
        help=f"Export a set of {kind.things} as {as_what}: all, or those {kind.option} "
        "names.",
    )(
        meta(
            subject=kind.subject,
            action="export",
            results=("table",) if kind.tables else ("files",),
            params={
                "output": "output-file" if kind.tables else "output-dir",
                "output_format": "format",
                **more,
            },
        )(without_options(table_cmd if kind.tables else files_cmd, left_out))
    )
