"""``titan u7 flags-set``: a new save in which some story flags are set or cleared."""

from __future__ import annotations

__all__ = ["flags_set_cmd"]

from pathlib import Path
from types import SimpleNamespace
from typing import Annotated, Literal, Mapping, Optional

import typer

from titan._cli_archives import flavor_for
from titan._cli_placed import find_save
from titan._config import get_config
from titan._meta import Flavor, list_flavors, list_placed, meta
from titan._placed_list import titled
from titan.archives import parse_entries
from titan.errors import InvalidDataError, TitanError
from titan.placed import value_text
from titan.u7.flag_edit import game_of, next_save, write_flags, write_save
from titan.u7.flag_uses import read_flag_notes
from titan.u7.flavors import flavor_of_save
from titan.u7.save import U7Save


def _wanted(on: Optional[str], off: Optional[str]) -> dict[int, bool]:
    """The flags to change, and to what."""
    wanted: dict[int, bool] = {}
    for option, text, value in (("--on", on, True), ("--off", off, False)):
        if text is None:
            continue
        try:
            numbers = parse_entries(text)
        except ValueError as error:
            raise typer.BadParameter(str(error), param_hint=option) from error
        both = [number for number in numbers if number in wanted]
        if both:
            raise typer.BadParameter(
                f"flag {both[0]} can't be both on and off", param_hint=option
            )
        wanted.update(dict.fromkeys(numbers, value))
    if not wanted:
        raise typer.BadParameter("give the flags' numbers with --on or --off")
    return wanted


def _find_save(args: SimpleNamespace) -> Path:
    path = Path(args.save).expanduser()
    if path.is_dir():
        raise typer.BadParameter(
            f"{path} is a folder; give a save file (GAMEnn.U7, or Exult's exultNNbg.sav)",
            param_hint="SAVE",
        )
    if path.is_file():
        return path
    return find_save(flavor_for(f"u7{args.game or 'bg'}", args.mod), args.save)


def _flavor(args: SimpleNamespace, path: Path, game: Optional[str]) -> Optional[Flavor]:
    """The flavor the save at *path* is of, for the flags' names."""
    games = [f"u7{game}"] if game else ["u7bg", "u7si"]
    if args.mod:
        return flavor_for(games[0], args.mod)
    found = flavor_of_save(path, get_config(), *games)
    if found is None and game:
        flavors = list_flavors(games[0])
        found = next((flavor for flavor in flavors if flavor.default), None)
        found = found or next(iter(flavors), None)
    return found


def _names(path: Path, flavor: Optional[Flavor], game: Optional[str]) -> dict[int, str]:
    """What flagset-list calls the flags of the save at *path*; without the game's files, what
    titan's own notes do."""
    if flavor is not None:
        try:
            for info in list_placed(flavor, subject="flags", save=str(path)):
                return {entry.index: entry.name for entry in info.open().entries}
        except (OSError, TitanError):
            pass  # The names are only shown: the save can be changed without them.
    notes: Mapping = read_flag_notes(game, {}) if game else {}
    return {number: titled(known.name) for number, known in notes.items() if known.name}


def cmd_flags_set(args: SimpleNamespace) -> int:
    """Write a copy of a save with some flags set or cleared."""
    wanted = _wanted(args.on, args.off)
    source = _find_save(args)
    target = Path(args.output).expanduser() if args.output else None
    if target is not None and target.exists():
        raise typer.BadParameter(
            f"{target} is there already; titan only writes new saves",
            param_hint="--output",
        )
    data = source.read_bytes()
    try:
        edit = write_flags(data, wanted, args.title)
    except InvalidDataError as error:
        raise InvalidDataError(f"{source}: {error}") from error
    except ValueError as error:
        raise typer.BadParameter(str(error)) from error
    save = U7Save.from_bytes(data)
    game = args.game or game_of(save, source.name)
    names = _names(source, _flavor(args, source, game), game)
    print(f"{source.name}" + (f' "{save.title}"' if save.title else ""))
    for flag in edit.asked:
        now, new = value_text(flag.before), value_text(flag.after)
        said = f"{now} -> {new}" if now != new else f"already {now}"
        print(f"{flag.flag:>7}  {said:<11}  {names.get(flag.flag, '')}".rstrip())
    if not edit.changes and args.title is None:
        print("Nothing to change, so no new save was written.")
        return 0
    if target is None:
        try:
            target = next_save(source)
        except ValueError as error:
            raise typer.BadParameter(str(error), param_hint="--output") from error
    if args.dry_run:
        print(f"Would write: {target}")
        return 0
    write_save(target, edit)
    print(f'Wrote: {target} "{edit.title}"' if edit.title else f"Wrote: {target}")
    print("Load it from the game's list of saves; going on with the last game doesn't.")
    return 0


@meta(
    subject="flags",
    action="edit",
    results=("file",),
    params={"output": "output-file", "save": "save", "mod": "mod"},
)
def flags_set_cmd(
    save: Annotated[
        str,
        typer.Argument(
            help="The save: its path, or its file's name or title as saveset-list shows it"
        ),
    ],
    on: Annotated[
        Optional[str], typer.Option("--on", help="Flags to set, e.g. 3,7-9")
    ] = None,
    off: Annotated[
        Optional[str], typer.Option("--off", help="Flags to clear, e.g. 3,7-9")
    ] = None,
    title: Annotated[
        Optional[str],
        typer.Option("--title", help="The new save's title (default: the same)"),
    ] = None,
    game: Annotated[
        Optional[Literal["bg", "si"]],
        typer.Option(
            "--game",
            help="Black Gate (bg) or Serpent Isle (si) (default: what the save is of)",
        ),
    ] = None,
    mod: Annotated[
        Optional[str], typer.Option("--mod", help="Mod or Exult game to use (see mods)")
    ] = None,
    output: Annotated[
        Optional[str],
        typer.Option(
            "-o",
            "--output",
            help="The new save (default: the next free slot beside it)",
        ),
    ] = None,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Only show what would change")
    ] = False,
) -> None:
    """Set or clear story flags in a new copy of a save, Exult's or the original game's."""
    raise SystemExit(
        cmd_flags_set(
            SimpleNamespace(
                save=save,
                on=on,
                off=off,
                title=title,
                game=game,
                mod=mod,
                output=output,
                dry_run=dry_run,
            )
        )
    )
