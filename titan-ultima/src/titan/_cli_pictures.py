"""``sprite-list``/``sprite-export``, ``tileset-list``/``tileset-export``,
``gumpset-list``/``gumpset-export``, ``sceneset-list``/``sceneset-export`` and
``fontset-list``/``fontset-export``: the same commands in every game's group.

A game's group adds them with :func:`add_picture_commands`; which sets of pictures the
game has comes from its ``picture_list`` module, and which fonts from its ``font_list``
(:func:`titan._meta.list_pictures` asks both), and writing them from :mod:`titan.pictures`.
"""

# No ``from __future__ import annotations``: the options' texts depend on what a command is
# about, and typer couldn't look up annotations that name a function's own variables.

__all__ = ["add_picture_commands"]

import json
import sys
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Annotated, Any, Callable, Literal, Optional

import typer
from PIL import Image

from titan._cli_aliases import TextOrJson, without_options
from titan._cli_archives import flavor_for
from titan._config import DEFAULT_OUTPUT, export_output
from titan._meta import (
    PICTURE_COMMANDS,
    Flavor,
    PictureSetInfo,
    get_game,
    has_pictures,
    list_palettes,
    list_pictures,
    meta,
)
from titan.archives import parse_entries
from titan.errors import InstallNotFoundError, InvalidDataError, exit_code
from titan.pictures import ColorTable, Font, Picture, export_pictures


@dataclass(frozen=True)
class _Kind:
    """The words of one subject's commands."""

    subject: str
    option: str
    """The option that takes pictures' numbers."""
    things: str
    """What its sets hold."""
    keys: str
    """Some sets' keys."""
    sets: str = ""
    """What a game has several of, when that isn't "sets of :attr:`things`"."""
    sheet: str = "All frames of a picture in one image"
    """What ``--sheet`` does."""

    @property
    def export(self) -> str:
        return PICTURE_COMMANDS[self.subject]

    @property
    def list(self) -> str:
        return self.export.replace("-export", "-list")


_KINDS = (
    _Kind("sprites", "--sprites", "sprites", "objects, portraits, ..."),
    _Kind("tiles", "--tiles", "tiles or textures", "ground, walls, ..."),
    _Kind("gumps", "--gumps", "gumps", "windows, pointers, ..."),
    _Kind("scenes", "--pictures", "story pictures", "introduction, ending, ..."),
    _Kind(
        "fonts",
        "--characters",
        "fonts",
        "small, runic, ...",
        sets="fonts",
        sheet="All characters in one image",
    ),
)

_Output = Annotated[
    TextOrJson,
    typer.Option("--format", help="Output format: text (default) or json"),
]
_PaletteName = Annotated[
    Optional[str],
    typer.Option(
        "--palette",
        help="Palette to draw with, by name or number (default: the game's own)",
    ),
]
_Scale = Annotated[
    int, typer.Option("--scale", min=1, max=16, help="Enlarge every pixel this often")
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


def _find(flavor: Flavor, kind: _Kind, name: str) -> PictureSetInfo:
    """The set called *name*, by its key or its title."""
    sets = list_pictures(flavor, subject=kind.subject)
    for info in sets:
        if name.casefold() in (info.key.casefold(), info.title.casefold()):
            return info
    if not sets:
        raise InstallNotFoundError(
            f"the files with the game's {kind.things} weren't found"
        )
    known = ", ".join(info.key for info in sets)
    each = "font" if kind.subject == "fonts" else "set"
    raise typer.BadParameter(f"no {each} called {name!r} (there is {known})")


def _palette(flavor: Flavor, info: PictureSetInfo, name: str) -> ColorTable:
    """The colours of the palette called *name*: its key (``slot:3``), the last part of
    that (``3``) or its title."""
    if not info.palette:
        raise typer.BadParameter(
            f"{info.title}: the {info.noun}s have colours of their own",
            param_hint="--palette",
        )
    palettes = list_palettes(flavor)
    wanted = name.casefold()
    for matches in (
        lambda palette: palette.key.casefold(),
        lambda palette: palette.title.casefold(),
        lambda palette: palette.key.partition(":")[2].casefold(),
    ):
        for palette in palettes:
            if matches(palette) == wanted:
                if palette.error:
                    raise InvalidDataError(f"{palette.title}: {palette.error}")
                return ColorTable(palette.colors)
    raise typer.BadParameter(f"no palette called {name!r}", param_hint="--palette")


def _facts(info: PictureSetInfo) -> dict[str, Any]:
    return {
        "key": info.key,
        "title": info.title,
        "palette": info.palette,
        "notes": list(info.notes),
    }


def cmd_picture_list(args: SimpleNamespace) -> int:
    """List a game's sets of pictures, or the pictures of one."""
    flavor = flavor_for(args.game_id, args.mod)
    if args.picture_set is None:
        sets = list_pictures(flavor, subject=args.kind.subject)
        if args.json_output:
            print(json.dumps([_facts(info) for info in sets], indent=2))
            return 0
        width = max((len(info.key) for info in sets), default=4)
        each, holds = ("Font", "Is") if args.kind.sets else ("Set", "Holds")
        print(f"{each:<{width}}  {holds}")
        for info in sets:
            print(f"{info.key:<{width}}  {'; '.join((info.title, *info.notes))}")
        return 0
    info = _find(flavor, args.kind, args.picture_set)
    opened = info.open()
    pictures = opened.pictures
    font = opened if isinstance(opened, Font) else None
    if args.json_output:
        rows = [
            {
                "index": picture.index,
                "name": picture.name,
                "frames": picture.frames,
                "note": picture.note,
                **({"advance": font.advance(picture.index)} if font else {}),
            }
            for picture in pictures
        ]
        print(json.dumps({**_facts(info), "pictures": rows}, indent=2))
        return 0
    print(f"{info.title} — {'; '.join(info.notes)} — {len(pictures)} {info.noun}s")
    print(f"{info.noun.capitalize():>7}  {'Width' if font else 'Frames':>6}  Name")
    for picture in pictures:
        note = f"  ({picture.note})" if picture.note else ""
        size = font.advance(picture.index) if font else picture.frames
        row = f"{picture.index:>7}  {size:>6}  {picture.name}{note}"
        print(row.rstrip())
    return 0


def cmd_picture_export(args: SimpleNamespace) -> int:
    """Write all of a set's pictures as images, or some."""
    option = args.kind.option
    flavor = flavor_for(args.game_id, args.mod)
    info = _find(flavor, args.kind, args.picture_set)
    try:
        indices = None if args.numbers is None else parse_entries(args.numbers)
    except ValueError as error:
        raise typer.BadParameter(str(error), param_hint=option) from error
    colors = None
    if args.palette_name is not None:
        colors = _palette(flavor, info, args.palette_name)
    pictures = info.open()
    game = get_game(args.game_id)
    # A mod's pictures, and each of Ultima VII's two games', have a folder of their own.
    own = [flavor.args[name] for name in ("game", "mod") if flavor.args.get(name)]
    group = game.cli_group if game else args.game_id
    name = "/".join((args.kind.export, *own, info.key))
    if args.text is not None:
        assert isinstance(pictures, Font), info.key
        path = Path(export_output(args.output, group, name)) / "text.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        # What a shell has no way to type into one argument.
        written = pictures.write(args.text.replace("\\n", "\n"), colors)
        size = (written.width * args.scale, written.height * args.scale)
        written.resize(size, Image.Resampling.NEAREST).save(path)
        print(f"Wrote the text in {info.title} -> {path}")
        return 0
    if indices is not None:
        there = [index for index in indices if index in pictures]
        if not there:
            raise typer.BadParameter(
                f"{info.title}: there is no {info.noun} {args.numbers}",
                param_hint=option,
            )
        if len(there) < len(indices):
            print(f"  {len(indices) - len(there)} of these numbers have no {info.noun}")
        indices = there
    folder = export_output(args.output, group, name)
    problems: list[Exception] = []

    def report(_picture: Picture, error: InvalidDataError) -> None:
        problems.append(error)
        print(f"ERROR: {error}", file=sys.stderr)

    export_pictures(
        pictures,
        Path(folder),
        indices,
        palette=colors,
        sheet=args.sheet,
        scale=args.scale,
        report=report,
    )
    count = (len(pictures) if indices is None else len(indices)) - len(problems)
    plural = info.noun if count == 1 else f"{info.noun}s"
    print(f"Exported {count} {plural} from {info.title} -> {folder}")
    return exit_code(problems[0]) if problems else 0


def add_picture_commands(app: typer.Typer, *game_ids: str) -> None:
    """Add the commands for the pictures and fonts the games of *app*'s group have: one game,
    or Ultima VII's two, told apart with ``--game``."""
    kinds = [kind for kind in _KINDS if has_pictures(game_ids[0], kind.subject)]
    assert kinds, f"{game_ids[0]} lists no pictures"
    for kind in kinds:
        _add(app, kind, game_ids)


def _add(app: typer.Typer, kind: _Kind, game_ids: tuple[str, ...]) -> None:
    font = kind.subject == "fonts"
    help_text = f"The set of {kind.things}, as {kind.list} names it ({kind.keys})"
    if font:
        help_text = f"The font, as {kind.list} names it ({kind.keys})"
    argument = typer.Argument(metavar="FONT" if font else "SET", help=help_text)
    ListSet = Annotated[Optional[str], argument]
    ExportSet = Annotated[str, argument]
    Numbers = Annotated[
        Optional[str],
        typer.Option(kind.option, help="Their numbers, e.g. 3,7-9 (default: all)"),
    ]
    Text = Annotated[
        Optional[str],
        typer.Option(
            "--text", help="Write this text in the font instead (\\n: new line)"
        ),
    ]
    Sheet = Annotated[bool, typer.Option("--sheet", help=kind.sheet)]
    two = len(game_ids) > 1
    more = {"mod": "mod"} if two else {}
    left_out = set() if two else {"game", "mod"}
    if not font:
        left_out.add("text")

    def run(command: Callable[[SimpleNamespace], int], game: str, **given: Any) -> None:
        game_id = f"u7{game}" if two else game_ids[0]
        raise SystemExit(command(SimpleNamespace(kind=kind, game_id=game_id, **given)))

    def list_cmd(
        picture_set: ListSet = None,
        game: _Game = "bg",
        mod: _Mod = None,
        output_format: _Output = TextOrJson.text,
    ) -> None:
        json_output = output_format is TextOrJson.json
        run(
            cmd_picture_list,
            game,
            mod=mod,
            picture_set=picture_set,
            json_output=json_output,
        )

    def export_cmd(
        picture_set: ExportSet,
        numbers: Numbers = None,
        text: Text = None,
        palette_name: _PaletteName = None,
        sheet: Sheet = False,
        scale: _Scale = 1,
        game: _Game = "bg",
        mod: _Mod = None,
        output: _Folder = None,
    ) -> None:
        run(
            cmd_picture_export,
            game,
            mod=mod,
            picture_set=picture_set,
            numbers=numbers,
            text=text,
            palette_name=palette_name,
            sheet=sheet,
            scale=scale,
            output=output,
        )

    sets = kind.sets or f"sets of {kind.things}"
    writes = "the characters of a font" if font else f"a set of {kind.things}"
    app.command(kind.list, help=f"List the game's {sets}, or what is in one.")(
        meta(
            subject=kind.subject,
            action="view",
            results=("text", "json"),
            params={"output_format": "format", **more},
        )(without_options(list_cmd, left_out))
    )
    app.command(
        kind.export,
        help=f"Export {writes} as PNG images: all, or those {kind.option} names"
        + (", or a text written with it." if font else "."),
    )(
        meta(
            subject=kind.subject,
            action="export",
            results=("image", "files"),
            params={"output": "output-dir", **more},
        )(without_options(export_cmd, left_out))
    )
