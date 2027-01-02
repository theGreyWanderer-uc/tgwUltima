"""Savage Empire's commands. Paths fall back to ``[se.game] base`` in ``titan.toml``."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Optional

import typer

from titan._cli_aliases import alias_group
from titan._cli_animations import add_animation_commands
from titan._cli_archives import add_archive_commands
from titan._cli_pictures import add_picture_commands
from titan._cli_placed import add_placed_commands
from titan._cli_sounds import add_sound_commands
from titan._cli_texts import add_text_commands
from titan._meta import meta
from titan._resolution import RESOLUTION_HELP, Resolution
from titan.errors import InstallNotFoundError, exit_code
from titan.se.cli.inspect import add_inspection_commands
from titan.u6.map import DUNGEON_LEVELS

__all__ = ["se_app"]

se_app = typer.Typer(
    cls=alias_group({"--gamedir": "--game-dir", "--savegame": "--save"}),
    name="se",
    help="Savage Empire — maps, people, saved state, conversations and text.",
    no_args_is_help=True,
    pretty_exceptions_enable=False,
)

_NO_GAME = "Pass --game-dir or set [se.game] base in titan.toml"


@se_app.callback()
def savage_empire_commands() -> None:
    """Savage Empire commands."""


def _region(value: str) -> tuple[int, int, int, int]:
    try:
        x, y, width, height = map(int, value.split(","))
    except ValueError as error:
        raise typer.BadParameter(
            "--region must be x,y,width,height with four integers"
        ) from error
    return x, y, width, height


@se_app.command("map-render")
@meta(
    subject="maps",
    action="render",
    results=("image",),
    params={"output": "output-file", "palette": "palette", "savegame": "save"},
    option_groups={"objects": ("show_invisible",)},  # needs --objects
    option_alternatives={"full": ("region", "dungeon")},  # the area
    defaults={"resolution": "25"},  # a whole map; a --region crop is full size
)
def map_render_cmd(
    gamedir: Annotated[
        Optional[str],
        typer.Option("-g", "--game-dir", help="SAVAGE folder or the one it is in"),
    ] = None,
    palette: Annotated[
        Optional[str],
        typer.Option("-p", "--palette", help="Palette file (default: SEPAL)"),
    ] = None,
    region: Annotated[
        Optional[str],
        typer.Option("--region", help="Crop x,y,width,height in tiles"),
    ] = None,
    dungeon: Annotated[
        Optional[int],
        typer.Option(
            "--dungeon",
            min=0,
            max=DUNGEON_LEVELS - 1,
            help="Underground level instead of the surface. The game uses 0-2; 3 is empty"
            " and 4 has bits of ground side by side",
        ),
    ] = None,
    full: Annotated[
        bool,
        typer.Option(
            "--full", help="Render the whole map (surface: 16384x16384 pixels)"
        ),
    ] = False,
    tick: Annotated[int, typer.Option("--tick", min=0, help="Animation tick")] = 0,
    palette_tick: Annotated[
        int,
        typer.Option(
            "--palette-tick",
            min=0,
            help="How often the moving colors moved; 0 keeps them as stored",
        ),
    ] = 0,
    objects: Annotated[
        bool, typer.Option("--objects", help="Draw the objects on the map")
    ] = False,
    actors: Annotated[
        bool, typer.Option("--actors", help="Draw the people and creatures")
    ] = False,
    savegame: Annotated[
        Optional[str],
        typer.Option(
            "--save",
            help="SAVEGAME folder whose objects and people to draw (default: a new game's)",
        ),
    ] = None,
    show_invisible: Annotated[
        bool,
        typer.Option(
            "--show-invisible",
            help="Draw eggs and invisible objects too (requires --objects)",
        ),
    ] = False,
    resolution: Annotated[
        Optional[Resolution], typer.Option("--resolution", help=RESOLUTION_HELP)
    ] = None,
    output: Annotated[
        Optional[str], typer.Option("-o", "--output", help="Output PNG path")
    ] = None,
) -> None:
    """Render the surface or an underground level, optionally with what is on it."""
    from titan._config import export_output
    from titan._resolution import resolution_factor, scaled, size_tag
    from titan.se.map_render import SavageMapRenderer

    if not gamedir:
        raise InstallNotFoundError(_NO_GAME)
    if region is not None and full:
        raise typer.BadParameter("Choose --region or --full")
    if region is None and dungeon is None and not full:
        raise typer.BadParameter(
            "Specify --region x,y,width,height, --dungeon or --full"
        )
    if show_invisible and not objects:
        raise typer.BadParameter("--show-invisible requires --objects")
    crop = _region(region) if region is not None else None
    try:
        image = SavageMapRenderer.from_directory(gamedir, palette=palette).render_map(
            region=crop,
            dungeon=dungeon,
            tick=tick,
            palette_tick=palette_tick,
            objects=objects,
            actors=actors,
            save=Path(savegame) if savegame else None,
            show_invisible=show_invisible,
        )
        factor = resolution_factor(resolution, whole_map=region is None)
        image = scaled(image, factor)
        name = "se_surface" if dungeon is None else f"se_underground_{dungeon}"
        filename = f"{name}{size_tag(factor)}.png"
        # An omitted output goes to titan's export folder and is reported to front ends.
        path = Path(export_output(output, "se", "map-render", filename)).expanduser()
        path.parent.mkdir(parents=True, exist_ok=True)
        image.save(path, format="PNG")
    except (OSError, ValueError) as error:
        typer.echo(f"ERROR: Savage Empire map render: {error}", err=True)
        raise typer.Exit(exit_code(error)) from error
    typer.echo(f"Saved: {path} ({image.width}x{image.height})")


@se_app.command("palette-export")
@meta(
    subject="palettes",
    action="export",
    results=("files",),
    params={"output": "output-dir", "file": "palette"},
)
def palette_export_cmd(
    file: Annotated[
        Optional[Path],
        typer.Argument(
            help="SEPAL or SAVAGE.PAL, or the game's folder for all their palettes"
            " (default: the game's SEPAL)"
        ),
    ] = None,
    index: Annotated[
        Optional[int],
        typer.Option(
            "--index",
            min=0,
            help="Which palette of SAVAGE.PAL: 0 introduction, 1 story, 2 title"
            " (default: all)",
        ),
    ] = None,
    palette_tick: Annotated[
        int,
        typer.Option(
            "--palette-tick",
            min=0,
            help="How often SEPAL's moving colors moved; 0 keeps them as stored",
        ),
    ] = 0,
    swatch_size: Annotated[
        int, typer.Option("--swatch-size", min=1, help="Pixels per color swatch")
    ] = 16,
    output: Annotated[
        Optional[str], typer.Option("-o", "--output-dir", help="Output directory")
    ] = None,
    gamedir: Annotated[
        Optional[str],
        typer.Option("-g", "--game-dir", help="SAVAGE folder or the one it is in"),
    ] = None,
) -> None:
    """Export the palettes of the game and its scenes, each as a PNG swatch and a text table."""
    from titan._archive_list import files
    from titan._config import export_output
    from titan._palettes import write_palette
    from titan.se.game_profile import SE_PROFILE, resolve_savage_directory
    from titan.se.palette import build_savage_palette, read_savage_palettes

    def game_folder(folder: str | Path) -> Path:
        try:
            return resolve_savage_directory(folder)
        except ValueError as error:
            raise InstallNotFoundError(str(error)) from error

    if file is None:
        if not gamedir:
            raise InstallNotFoundError(f"Pass a palette file. {_NO_GAME}")
        file = game_folder(gamedir) / SE_PROFILE.palette_filename
    paths = [file]
    if file.is_dir():
        paths = files(game_folder(file), SE_PROFILE.palette_filename, "SAVAGE.PAL")
    folder = Path(export_output(output, "se", "palette-export"))
    try:
        for path in paths:
            palettes = dict(enumerate(read_savage_palettes(path)))
            several = len(palettes) > 1
            if index is not None and several:
                if index not in palettes:
                    raise typer.BadParameter(
                        f"{path.name} has the palettes 0-{len(palettes) - 1}"
                    )
                palettes = {index: palettes[index]}
            for number, palette in palettes.items():
                stem = path.stem.lower() + (f"_{number}" if several else "")
                if palette_tick and not several:
                    palette = build_savage_palette(palette, palette_tick)
                    stem += f"_tick{palette_tick}"
                image, table = write_palette(palette, folder, stem, swatch_size)
                typer.echo(f"Palette swatch saved: {image}")
                typer.echo(f"Palette text: {table}")
    except (OSError, ValueError) as error:
        typer.echo(f"ERROR: Savage Empire palettes: {error}", err=True)
        raise typer.Exit(exit_code(error)) from error


add_inspection_commands(se_app)
add_archive_commands(se_app, "se")
add_picture_commands(se_app, "se")
add_sound_commands(se_app, "se")
add_placed_commands(se_app, "se")
add_text_commands(se_app, "se")
add_animation_commands(se_app, "se")
