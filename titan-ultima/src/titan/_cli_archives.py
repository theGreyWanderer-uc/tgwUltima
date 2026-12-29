"""``archive-list`` and ``archive-extract``: the same two commands in every game's group.

A game's group adds them with :func:`add_archive_commands`; which files the game has
comes from its ``archive_list`` module (:func:`titan._meta.list_archives`), and reading
them from :mod:`titan.archives`.
"""

from __future__ import annotations

__all__ = ["add_archive_commands", "flavor_for"]

import json
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Annotated, Callable, Literal, Optional

import typer

from titan._cli_aliases import TextOrJson
from titan._config import DEFAULT_OUTPUT, export_output
from titan._meta import ArchiveInfo, Flavor, get_game, list_archives, list_flavors, meta
from titan.archives import ARCHIVE_FORMATS, extract, open_archive, parse_entries
from titan.errors import InstallNotFoundError, exit_code

_NAME_HELP = "Path to an archive, or the name of one archive-list shows"
_Format = Literal["flex", "flx", "library", "library16", "ark", "uop", "tank"]
_FormatOption = Annotated[
    Optional[_Format],
    typer.Option(
        "--archive-format",
        help="How the archive is stored (default: found from the file itself)",
    ),
]
_ListFile = Annotated[Optional[str], typer.Argument(help=_NAME_HELP)]
_ExtractFile = Annotated[str, typer.Argument(help=_NAME_HELP)]
_Output = Annotated[
    TextOrJson,
    typer.Option("--format", help="Output format: text (default) or json"),
]
_Entries = Annotated[
    Optional[str],
    typer.Option("--entries", help="Entry numbers, e.g. 3,7-9 (default: all)"),
]
_Folder = Annotated[
    Optional[str],
    typer.Option("-o", "--output-dir", help="Output directory" + DEFAULT_OUTPUT),
]
_Game = Annotated[
    Literal["bg", "si"],
    typer.Option("--game", help="Black Gate (bg) or Serpent Isle (si)"),
]
_Mod = Annotated[
    Optional[str], typer.Option("--mod", help="Mod or Exult game to use (see mods)")
]


def _list_meta(**more: str) -> Callable:
    return meta(
        subject="archives",
        action="view",
        results=("text", "json"),
        params={"file": "install-file", "output_format": "format", **more},
    )


def _extract_meta(**more: str) -> Callable:
    return meta(
        subject="archives",
        action="export",
        results=("files",),
        params={"file": "install-file", "output": "output-dir", **more},
    )


def flavor_for(game_id: str, mod: Optional[str], instead: str = "") -> Flavor:
    """The flavor plain commands use, or the one with *mod*. *instead* is what to do
    without an install, for the message that there is none."""
    flavors = list_flavors(game_id)
    if mod:
        for flavor in flavors:
            if flavor.args.get("mod", "").casefold() == mod.casefold():
                return flavor
        raise typer.BadParameter(f"no mod called {mod!r}", param_hint="--mod")
    if not flavors:
        raise InstallNotFoundError(f"no {game_id} install found{instead}")
    return next((flavor for flavor in flavors if flavor.default), flavors[0])


def _find(args: SimpleNamespace) -> tuple[Path, Optional[str]]:
    """The archive ``args.file`` names, and the format to read it as."""
    file, given = args.file, args.archive_format
    path = Path(file).expanduser()
    if path.is_file() and given:
        return path, given
    name = file.replace("\\", "/").casefold()
    installed = bool(args.mod or list_flavors(args.game_id))
    known = list_archives(flavor_for(args.game_id, args.mod)) if installed else []
    for info in known:
        if path.is_file():
            if path.samefile(info.path):
                return path, info.args["archive_format"] or None
        elif name in (info.key.casefold(), info.title.casefold()):
            return info.path, given or info.args["archive_format"] or None
    if path.is_file():
        return path, None
    raise FileNotFoundError(f"File not found: {file}")


def _own_folder(game_id: str, path: Path) -> str:
    """The folder under ``archive-extract`` for *path*: where it is in its install, so
    a mod's ``SHAPES.VGA`` doesn't land on the game's."""
    path = path.resolve()
    roots = [
        flavor.install.root.resolve()
        for flavor in list_flavors(game_id)
        if flavor.install is not None
    ]
    inside = [path.relative_to(root) for root in roots if path.is_relative_to(root)]
    shortest = min(inside, key=lambda place: len(place.parts), default=Path(path.name))
    return shortest.as_posix()


def _show_archives(found: list[ArchiveInfo], root: Optional[Path]) -> None:
    print(f"{root} — {len(found)} archives")
    width = max((len(info.key) for info in found), default=0)
    print(f"{'Archive':<{width}}  {'Format':<8}  {'Slots':>6}  {'Size':>13}  Holds")
    for info in found:
        label = ARCHIVE_FORMATS.get(info.format, "")
        slots = info.slots or "-"
        holds = "; ".join(filter(None, (*info.notes, info.error)))
        print(
            f"{info.key:<{width}}  {label:<8}  {slots:>6}  {info.size:>13,}  {holds}".rstrip()
        )


def cmd_archive_list(args: SimpleNamespace) -> int:
    """List a game's archives, or the entries of one."""
    if args.file is None:
        flavor = flavor_for(args.game_id, args.mod, "; give the file's path")
        found = list_archives(flavor)
        if args.json_output:
            rows = [
                {
                    "key": info.key,
                    "path": str(info.path),
                    "format": info.format,
                    "slots": info.slots or None,
                    "size": info.size,
                    "notes": list(info.notes),
                    "error": info.error,
                }
                for info in found
            ]
            print(json.dumps(rows, indent=2))
        else:
            _show_archives(found, flavor.install.root if flavor.install else None)
        return 0
    path, known = _find(args)
    with open_archive(path, known) as archive:
        if args.json_output:
            document = {
                "path": str(path),
                "format": archive.format,
                "slots": archive.slots,
                "entries": [
                    {"index": entry.index, "size": entry.size, "name": entry.name}
                    for entry in archive.entries
                ],
            }
            print(json.dumps(document, indent=2))
            return 0
        print(
            f"{path} — {ARCHIVE_FORMATS[archive.format]}, "
            f"{len(archive.entries)} of {archive.slots} slots used"
        )
        print(f"{'Entry':>6}  {'Size':>11}  Name")
        for entry in archive.entries:
            print(f"{entry.index:>6}  {entry.size:>11,}  {entry.name}".rstrip())
    return 0


def cmd_archive_extract(args: SimpleNamespace) -> int:
    """Extract all of an archive's entries, or some."""
    path, known = _find(args)
    try:
        indices = None if args.entries is None else parse_entries(args.entries)
    except ValueError as error:
        raise typer.BadParameter(str(error), param_hint="--entries") from error
    problems: list[Exception] = []
    with open_archive(path, known) as archive:
        bad = next((i for i in indices or () if i >= archive.slots), None)
        if bad is not None:
            raise typer.BadParameter(
                f"{path.name} has no entry {bad} (0-{archive.slots - 1})",
                param_hint="--entries",
            )
        game = get_game(args.game_id)
        group = game.cli_group if game else args.game_id
        name = f"archive-extract/{_own_folder(args.game_id, path)}"
        folder = export_output(args.output, group, name)

        def report(_entry: object, error: Exception) -> None:
            problems.append(error)
            print(f"ERROR: {error}", file=sys.stderr)

        written = extract(archive, folder, indices, report)
        if indices is not None:
            used = {entry.index for entry in archive.entries}
            for index in indices:
                if index not in used:
                    print(f"  Entry {index} is empty")
        count = sum(file.name != "_manifest.txt" for file in written)
        plural = "entry" if count == 1 else "entries"
        print(f"Extracted {count} {plural} from {path.name} -> {folder}")
    return exit_code(problems[0]) if problems else 0


def add_archive_commands(app: typer.Typer, *game_ids: str) -> None:
    """Add ``archive-list`` and ``archive-extract`` for the games *app*'s group holds:
    one, or Ultima VII's two, told apart with ``--game``."""
    if len(game_ids) > 1:
        _add_u7_commands(app)
        return
    (game_id,) = game_ids

    @app.command("archive-list")
    @_list_meta()
    def archive_list_cmd(
        file: _ListFile = None,
        archive_format: _FormatOption = None,
        output_format: _Output = TextOrJson.text,
    ) -> None:
        """List the game's archives, or the entries of one."""
        raise SystemExit(
            cmd_archive_list(
                SimpleNamespace(
                    game_id=game_id,
                    mod=None,
                    file=file,
                    archive_format=archive_format,
                    json_output=output_format is TextOrJson.json,
                )
            )
        )

    @app.command("archive-extract")
    @_extract_meta()
    def archive_extract_cmd(
        file: _ExtractFile,
        entries: _Entries = None,
        archive_format: _FormatOption = None,
        output: _Folder = None,
    ) -> None:
        """Extract an archive's entries: all of them, or those --entries names."""
        raise SystemExit(
            cmd_archive_extract(
                SimpleNamespace(
                    game_id=game_id,
                    mod=None,
                    file=file,
                    entries=entries,
                    archive_format=archive_format,
                    output=output,
                )
            )
        )


def _add_u7_commands(app: typer.Typer) -> None:
    @app.command("archive-list")
    @_list_meta(mod="mod")
    def archive_list_cmd(
        file: _ListFile = None,
        archive_format: _FormatOption = None,
        game: _Game = "bg",
        mod: _Mod = None,
        output_format: _Output = TextOrJson.text,
    ) -> None:
        """List the game's or a mod's archives, or the entries of one."""
        raise SystemExit(
            cmd_archive_list(
                SimpleNamespace(
                    game_id=f"u7{game}",
                    mod=mod,
                    file=file,
                    archive_format=archive_format,
                    json_output=output_format is TextOrJson.json,
                )
            )
        )

    @app.command("archive-extract")
    @_extract_meta(mod="mod")
    def archive_extract_cmd(
        file: _ExtractFile,
        entries: _Entries = None,
        archive_format: _FormatOption = None,
        game: _Game = "bg",
        mod: _Mod = None,
        output: _Folder = None,
    ) -> None:
        """Extract an archive's entries: all of them, or those --entries names."""
        raise SystemExit(
            cmd_archive_extract(
                SimpleNamespace(
                    game_id=f"u7{game}",
                    mod=mod,
                    file=file,
                    entries=entries,
                    archive_format=archive_format,
                    output=output,
                )
            )
        )
