"""``palette-export``, ``map-list`` and ``map-render``: the same commands for Akalabeth and
Ultima I to V.

A game's group adds them with :func:`add_early_commands`. Its colours are those of the
graphics card, so nothing is read for them; which maps it has comes from its ``maps`` module
(:mod:`titan._tile_maps`).
"""

from __future__ import annotations

__all__ = ["add_early_commands"]

import json
from importlib import import_module
from pathlib import Path
from typing import Annotated, Callable, Literal, Optional

import typer

from titan._cli_aliases import TextOrJson, without_options
from titan._config import DEFAULT_OUTPUT, export_output
from titan._early_palettes import early_palettes
from titan._meta import meta, resolve_save
from titan._palettes import write_palette
from titan._resolution import Resolution, resolution_factor, scaled, size_tag
from titan._results import record_output
from titan._tile_maps import TileMap, draw_map, find_map
from titan.errors import InstallNotFoundError, exit_code
from titan.pictures import ColorTable

_GameDir = Annotated[
    Optional[str],
    typer.Option("-g", "--game-dir", help="Folder of the game (default: titan.toml)"),
]
_Folder = Annotated[
    Optional[str],
    typer.Option("-o", "--output-dir", help="Output directory" + DEFAULT_OUTPUT),
]


def _root(game_id: str, value: Optional[str]) -> Path:
    if value is None:
        raise InstallNotFoundError(
            f"provide --game-dir or set [{game_id}.game] base in titan.toml"
        )
    root = Path(value).expanduser()
    if not root.is_dir():
        raise InstallNotFoundError(f"there is no folder {root}")
    return root


def _maps(game_id: str, root: Path, **options: object) -> list[TileMap]:
    maps = import_module(f"titan.{game_id}.maps").game_maps(root, **options)
    if not maps:
        raise InstallNotFoundError(f"the game's maps weren't found in {root}")
    return maps


def _palette_command(game_id: str) -> Callable:
    keys = ", ".join(early_palettes(game_id))

    @meta(
        subject="palettes",
        action="export",
        results=("files",),
        params={"output": "output-dir"},
    )
    def palette_export_cmd(
        palette_name: Annotated[
            Optional[str],
            typer.Option(
                "--palette", help="One palette only, such as cga (default: all)"
            ),
        ] = None,
        swatch_size: Annotated[
            int, typer.Option("--swatch-size", min=1, help="Pixels per colour square")
        ] = 16,
        output: _Folder = None,
    ) -> None:
        """Export the game's colours as PNG swatches and text."""
        palettes = early_palettes(game_id)
        if palette_name is not None and palette_name not in palettes:
            raise typer.BadParameter(
                f"no palette called {palette_name!r} (there is {keys})",
                param_hint="--palette",
            )
        folder = Path(export_output(output, game_id, "palette-export"))
        for key, (title, colors) in palettes.items():
            if palette_name in (None, key):
                image, _table = write_palette(
                    ColorTable(colors), folder, key, swatch_size
                )
                typer.echo(f"{title}: {image}")
                record_output(image)

    return palette_export_cmd


def _list_command(game_id: str) -> Callable:
    @meta(
        subject="maps",
        action="view",
        results=("json", "text"),
        params={"output_format": "format"},
    )
    def map_list_cmd(
        gamedir: _GameDir = None,
        output_format: Annotated[
            TextOrJson,
            typer.Option("--format", help="Output format: text (default) or json"),
        ] = TextOrJson.text,
    ) -> None:
        """List the game's maps: worlds, towns, dungeons and battlefields."""
        try:
            maps = _maps(game_id, _root(game_id, gamedir))
        except (OSError, ValueError) as error:
            typer.echo(f"ERROR: {error}", err=True)
            raise typer.Exit(exit_code(error)) from error
        if output_format is TextOrJson.json:
            rows = [
                {"key": info.key, "title": info.title, "notes": list(info.notes)}
                for info in maps
            ]
            typer.echo(json.dumps(rows, indent=2))
            return
        width = max(len(info.key) for info in maps)
        typer.echo(f"{'Map':<{width}}  What it is")
        for info in maps:
            typer.echo(f"{info.key:<{width}}  {'; '.join((info.title, *info.notes))}")

    return map_list_cmd


def _render_command(
    game_id: str, graphics: tuple[str, ...], hours: bool, lucky: bool
) -> Callable:
    @meta(
        subject="maps",
        action="render",
        results=("files",),
        params={"output": "output-dir", **({"save": "save"} if lucky else {})},
        option_groups={"grid": ("grid_size",)},
        option_alternatives={"no_people": ("hour",)} if hours else {},
        defaults={"save": "the game's own save, else number 7"} if lucky else {},
        labels={"map_name": "Map"},
    )
    def map_render_cmd(
        map_name: Annotated[
            Optional[str],
            typer.Option(
                "--map", help='A map of map-list, or "all" (default: the world)'
            ),
        ] = None,
        part: Annotated[
            Optional[int],
            typer.Option(
                "--part",
                min=1,
                help="Only this floor, level or room of the map, counted from 1",
            ),
        ] = None,
        resolution: Annotated[
            Resolution,
            typer.Option("--resolution", help="Output size in percent of full size"),
        ] = "full",
        graphics_mode: Annotated[
            Literal["ega", "cga"],
            typer.Option("--graphics", help="Whose tiles to draw with: ega or cga"),
        ] = "ega",
        no_people: Annotated[
            bool,
            typer.Option("--no-people", help="Leave out people, monsters and things"),
        ] = False,
        hour: Annotated[
            int,
            typer.Option("--hour", min=0, max=23, help="Where people are at this hour"),
        ] = 12,
        lucky_number: Annotated[
            Optional[int],
            typer.Option(
                "--lucky-number",
                help="Whose world to draw: the number typed for a new character "
                "(default: the saved game's, else 7)",
            ),
        ] = None,
        save: Annotated[
            Optional[str],
            typer.Option("--save", help="Draw the world of this save (PLAYER.U0)"),
        ] = None,
        grid: Annotated[
            bool, typer.Option("--grid", help="Draw lines with the coordinates")
        ] = False,
        grid_size: Annotated[
            int, typer.Option("--grid-size", min=1, help="Tiles between two lines")
        ] = 8,
        output: _Folder = None,
        gamedir: _GameDir = None,
    ) -> None:
        """Draw maps with the game's own tiles; dungeons as plans with a legend."""
        options: dict[str, object] = {}
        if len(graphics) > 1:
            options["graphics"] = graphics_mode
        if hours:
            options["hour"] = hour
        if lucky:
            if save is not None and lucky_number is not None:
                raise typer.BadParameter(
                    "a save has a lucky number of its own", param_hint="--lucky-number"
                )
            options["lucky"] = lucky_number
            options["save"] = resolve_save(game_id, save)
        try:
            maps = _maps(game_id, _root(game_id, gamedir), **options)
            if map_name is None:
                module = import_module(f"titan.{game_id}.maps")
                first = getattr(module, "DEFAULT_MAP", maps[0].key)
                maps = [info for info in maps if info.key == first] or maps[:1]
            elif map_name.casefold() != "all":
                try:
                    maps = [find_map(maps, map_name)]
                except ValueError as error:
                    raise typer.BadParameter(str(error), param_hint="--map") from error
            folder = Path(export_output(output, game_id, "map-render"))
            folder.mkdir(parents=True, exist_ok=True)
            factor = resolution_factor(resolution)
            for info in maps:
                try:
                    image = draw_map(
                        info,
                        standing=not no_people,
                        grid=grid_size if grid else 0,
                        only=part,
                    )
                except ValueError as error:
                    if part is None:
                        raise
                    raise typer.BadParameter(str(error), param_hint="--part") from error
                tag = f"_{part}" if part is not None else ""
                name = info.key.replace(":", "_") + tag + size_tag(factor)
                path = folder / f"{name}.png"
                scaled(image, factor).save(path)
                about = f" ({info.notes[0]})" if lucky and info.notes else ""
                typer.echo(f"{info.title}{about}: {path}")
                record_output(path)
        except typer.BadParameter:
            raise
        except (OSError, ValueError) as error:
            typer.echo(f"ERROR: {error}", err=True)
            raise typer.Exit(exit_code(error)) from error

    unused = set()
    if len(graphics) < 2:
        unused.add("graphics_mode")
    if not hours:
        unused.add("hour")
    if not lucky:
        unused.update(("lucky_number", "save"))
    return without_options(map_render_cmd, unused)


def add_early_commands(
    app: typer.Typer,
    game_id: str,
    *,
    graphics: tuple[str, ...] = ("ega", "cga"),
    hours: bool = False,
    lucky: bool = False,
) -> None:
    """Add the three commands to *app*. *graphics* are the cards the game has tiles for;
    *hours* is for a game whose people go about their day, and *lucky* for Akalabeth, whose
    maps are made of a number."""
    app.command("palette-export")(_palette_command(game_id))
    app.command("map-list")(_list_command(game_id))
    app.command("map-render")(_render_command(game_id, graphics, hours, lucky))
