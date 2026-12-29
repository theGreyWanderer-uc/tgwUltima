"""Ultima Underworld 1 CLI, registered as ``titan uw1``."""

from __future__ import annotations

__all__ = ["uw1_app"]

import json
from pathlib import Path
from typing import Annotated, Callable, Iterable, Optional

import typer

from titan.uw1.texture import (
    UW1TextureError,
    export_all_textures,
    inspect_texture_archives,
)
from titan._meta import meta
from titan._config import export_output
from titan._results import record_output
from titan._uw_install import data_directory
from titan._uw_palettes import export_uw_palettes, palette_count
from titan.uw1.levels import ABYSS, UW1Levels, extract_levels
from titan.uw1.palette import UW1Palette
from titan.uw2.grid_render import render_grids_direct
from titan.uw2.map3d import (
    DEFAULT_ZOOM,
    export_map_scene,
    render_map_scene,
    render_stacked_worlds,
)
from titan.uw2.map_pipeline import render_maps_direct
from titan.uw2.scene3d import DEFAULT_Z_SCALE, parse_tile_region
from titan.errors import InstallNotFoundError, exit_code
from titan import _cli_uw_maps as uw
from titan._cli_archives import add_archive_commands
from titan._cli_models import add_model_commands
from titan._cli_pictures import add_picture_commands
from titan._cli_placed import add_placed_commands
from titan._cli_sounds import add_sound_commands
from titan._cli_texts import add_text_commands
from titan._cli_animations import add_animation_commands
from titan._cli_aliases import TextOrJson, alias_group

uw1_app = typer.Typer(
    cls=alias_group(
        {
            "--gamedir": "--game-dir",
            "--output": "--output-dir",
            "--json": ("--format", "json"),
        }
    ),
    name="uw1",
    help="Ultima Underworld: The Stygian Abyss — maps, texture archives and palettes.",
    no_args_is_help=True,
    pretty_exceptions_enable=False,
)


def _game_directory(value: str | None) -> Path | None:
    """The ``--game-dir`` value; when omitted, the CLI fills it from the configured install (titan._input_fill)."""
    return Path(value).expanduser() if value else None


def _require_game_directory(explicit: str | None) -> Path:
    game_directory = _game_directory(explicit)
    if game_directory is None:
        raise InstallNotFoundError(
            "provide --game-dir or set [uw1.game] base in titan.toml"
        )
    return game_directory


@uw1_app.command("texture-info")
@meta(
    subject="tiles",
    action="view",
    params={"output_format": "format"},
    results=("json", "text"),
)
def texture_info_cmd(
    gamedir: Annotated[
        Optional[str],
        typer.Option("--game-dir", "-g", help="UW1 install root or DATA directory"),
    ] = None,
    output_format: Annotated[
        TextOrJson,
        typer.Option("--format", help="Output format: text (default) or json"),
    ] = TextOrJson.text,
) -> None:
    """Inspect every UW1 floor and wall texture archive."""
    json_output = output_format is TextOrJson.json
    try:
        summaries = inspect_texture_archives(_require_game_directory(gamedir))
    except (OSError, UW1TextureError) as error:
        typer.echo(f"ERROR: {error}", err=True)
        raise typer.Exit(exit_code(error)) from error

    if json_output:
        typer.echo(json.dumps(summaries, indent=2))
        return
    total = 0
    for summary in summaries:
        count = summary["texture_count"]
        resolution = summary["resolution"]
        if not isinstance(count, int) or not isinstance(resolution, int):
            raise UW1TextureError("texture summary contains non-integer metadata")
        total += count
        typer.echo(
            f"{summary['archive']}: {count} textures at {resolution}x{resolution}"
        )
    typer.echo(f"Total: {total} textures across {len(summaries)} archives")


@uw1_app.command("texture-export")
@meta(
    subject="tiles",
    action="export",
    results=("files",),
    params={"output": "output-dir"},
)
def texture_export_cmd(
    output: Annotated[
        str, typer.Option("-o", "--output-dir", help="Texture export directory")
    ],
    gamedir: Annotated[
        Optional[str],
        typer.Option("--game-dir", "-g", help="UW1 install root or DATA directory"),
    ] = None,
    scale: Annotated[
        int, typer.Option("--scale", min=1, help="Nearest-neighbour scale factor")
    ] = 1,
    contact_sheets: Annotated[
        bool,
        typer.Option("--contact-sheets", help="Also export one sheet per archive"),
    ] = False,
) -> None:
    """Export all UW1 floor and wall textures to PNG plus CSV/JSON manifests."""
    try:
        result = export_all_textures(
            _require_game_directory(gamedir),
            output,
            scale=scale,
            contact_sheets=contact_sheets,
        )
    except (OSError, UW1TextureError) as error:
        typer.echo(f"ERROR: {error}", err=True)
        raise typer.Exit(exit_code(error)) from error

    typer.echo(
        f"Exported {result['texture_count']} UW1 textures from "
        f"{result['archive_count']} archives -> {Path(output)}"
    )
    typer.echo(f"CSV manifest: {Path(output) / 'textures_manifest.csv'}")
    record_output(output)
    typer.echo(f"JSON manifest: {Path(output) / 'textures_manifest.json'}")


@uw1_app.command("palette-export")
@meta(
    subject="palettes",
    action="export",
    results=("files",),
    params={"output": "output-dir", "file": "palette"},
)
def palette_export_cmd(
    file: Annotated[
        Optional[Path],
        typer.Argument(help="Path to PALS.DAT (default: the game's)"),
    ] = None,
    index: Annotated[int, typer.Option("--index", min=0, help="Palette index")] = 0,
    all_palettes: Annotated[
        bool, typer.Option("--all", help="Export every palette in the file")
    ] = False,
    swatch_size: Annotated[
        int, typer.Option("--swatch-size", min=1, help="Pixels per color swatch")
    ] = 16,
    output: Annotated[
        Optional[str], typer.Option("-o", "--output-dir", help="Output directory")
    ] = None,
    gamedir: Annotated[
        Optional[str],
        typer.Option("--game-dir", "-g", help="UW1 install root or DATA directory"),
    ] = None,
) -> None:
    """Export one UW1 PALS.DAT palette (or --all) as PNG swatches and text."""
    path = file or data_directory(_require_game_directory(gamedir)) / "PALS.DAT"
    if not path.is_file():
        raise FileNotFoundError(f"File not found: {path}")
    indices = range(palette_count(path)) if all_palettes else [index]
    folder = Path(export_output(output, "uw1", "palette-export"))
    for number, image, table in export_uw_palettes(
        path, indices, folder, swatch_size, UW1Palette.from_file
    ):
        typer.echo(f"Exported UW1 palette {number}: {image}")
        typer.echo(f"Palette text: {table}")


GameDirOption = Annotated[
    Optional[str],
    typer.Option("--game-dir", "-g", help="UW1 install root or DATA directory"),
]
LevelsOption = Annotated[
    Optional[list[int]],
    typer.Option(
        "--level", min=1, max=9, help="Level, 1 to 9; repeat as needed (default: 1)"
    ),
]


def _maps(
    gamedir: str | None,
    label: str,
    make: Callable[[UW1Levels], Iterable[Path]],
    resolution: str = "full",
) -> None:
    """Run a map command: *make* its files from the install's levels, and list them."""
    try:
        written = list(make(UW1Levels(_require_game_directory(gamedir))))
    except (OSError, KeyError, ValueError) as error:
        typer.echo(f"ERROR: {error}", err=True)
        raise typer.Exit(exit_code(error)) from error
    uw.report_maps(written, label, resolution)


@uw1_app.command("map-render")
@meta(
    subject="maps",
    action="render",
    results=("files",),
    params={"output": "output-dir"},
    option_alternatives=uw.RENDER_ALTERNATIVES,
    option_groups=uw.RENDER_GROUPS,
    option_sets={"Geometry": uw.RENDER_GEOMETRY},
)
def map_render_cmd(
    output: uw.OutputDirOption = None,
    resolution: uw.ResolutionOption = "25",
    level: LevelsOption = None,
    tile_size: uw.TileSizeOption = 64,
    lift_pixels: uw.LiftPixelsOption = 4.0,
    floor_height_per_lift: uw.FloorHeightOption = 8.0,
    wall_height_scale: uw.WallHeightScaleOption = 1.0,
    max_wall_height: uw.MaxWallHeightOption = 24.0,
    no_obstruction_clip: uw.NoObstructionClipOption = False,
    margin: uw.MarginOption = 96,
    background: uw.BackgroundOption = "#08090b",
    orientation: uw.OrientationOption = "display",
    floor_texture_transform: uw.FloorTextureTransformOption = "auto",
    no_doors: uw.NoDoorsOption = False,
    no_flat_objects: uw.NoFlatObjectsOption = False,
    no_bridges: uw.NoBridgesOption = False,
    no_objects: uw.NoObjectsOption = False,
    tick: uw.TickOption = 0,
    object_scale: uw.ObjectScaleOption = 2.0,
    no_models: uw.NoModelsOption = False,
    model_style: uw.ModelStyleOption = "icons",
    model_icon_scale: uw.ModelIconScaleOption = 2.0,
    model_scale: uw.ModelScaleOption = 1.0,
    solid_fill: uw.SolidFillOption = "none",
    solid_fill_texture: uw.SolidFillTextureOption = "wall",
    solid_fill_brightness: uw.SolidFillBrightnessOption = 0.42,
    debug_grid: uw.DebugGridOption = False,
    grid_label_step: uw.GridLabelStepOption = 1,
    grid_coordinate_mode: uw.GridCoordinateModeOption = "display",
    gamedir: GameDirOption = None,
) -> None:
    """Render levels from above as a cutaway: floors, walls, doors and what lies about."""
    options = uw.options_of(locals(), "output", "resolution", "level", "gamedir")
    folder = export_output(output, "uw1", "map-render")
    _maps(
        gamedir,
        "Rendered UW1 map",
        lambda levels: render_maps_direct(
            levels, folder, slots=level or [1], **options
        ),
        resolution,
    )


@uw1_app.command("map-3d-render")
@meta(
    subject="maps", action="render", results=("files",), params={"output": "output-dir"}
)
def map_3d_render_cmd(
    output: uw.OutputDirOption = None,
    level: LevelsOption = None,
    region: uw.RegionOption = None,
    views: uw.ViewsOption = None,
    size: uw.SizeOption = 1200,
    plan_scale: uw.PlanScaleOption = 1,
    native: uw.NativeOption = False,
    width: uw.WidthOption = None,
    height: uw.HeightOption = None,
    include_ceilings: uw.IncludeCeilingsOption = False,
    no_sprites: uw.NoSpritesOption = False,
    model_scale: uw.SceneModelScaleOption = 1.0,
    sprite_scale: uw.SpriteScaleOption = 1.0,
    tick: uw.TickOption = 0,
    z_scale: uw.ZScaleOption = DEFAULT_Z_SCALE,
    zoom: uw.ZoomOption = DEFAULT_ZOOM,
    fit_margin: uw.FitMarginOption = 1.0,
    supersample: uw.SupersampleOption = 1,
    downsample_filter: uw.DownsampleFilterOption = "lanczos",
    texture_filter: uw.TextureFilterOption = "linear",
    texture_scale: uw.TextureScaleOption = 1,
    backend: uw.BackendOption = "auto",
    gamedir: GameDirOption = None,
) -> None:
    """Render levels in 3D, with their furniture, doors and everything placed on them."""
    views = views or ["iso-ne", "top"]
    options = uw.options_of(
        locals(), "output", "level", "region", "no_sprites", "gamedir"
    )
    uw.validate_view_options(
        downsample_filter=downsample_filter,
        texture_filter=texture_filter,
        backend=backend,
        views=views,
    )
    folder = export_output(output, "uw1", "map-3d-render")
    _maps(
        gamedir,
        "Rendered UW1 3D map",
        lambda levels: [
            path
            for number in level or [1]
            for path in render_map_scene(
                levels,
                folder,
                slot=number,
                region=parse_tile_region(region),
                include_sprites=not no_sprites,
                **options,  # type: ignore[arg-type]
            )
        ],
    )


@uw1_app.command("map-stack")
@meta(
    subject="maps", action="render", results=("files",), params={"output": "output-dir"}
)
def map_stack_cmd(
    output: uw.OutputDirOption = None,
    max_levels: Annotated[
        Optional[int],
        typer.Option("--max-levels", min=1, help="Only the first N levels"),
    ] = None,
    views: uw.ViewsOption = None,
    size: uw.SizeOption = 2400,
    width: uw.WidthOption = None,
    height: uw.HeightOption = None,
    stack_gap: uw.StackGapOption = 7.0,
    stagger_x: uw.StaggerXOption = 0.0,
    stagger_y: uw.StaggerYOption = 0.0,
    include_ceilings: uw.IncludeCeilingsOption = False,
    include_sprites: uw.IncludeSpritesOption = False,
    tick: uw.TickOption = 0,
    z_scale: uw.ZScaleOption = DEFAULT_Z_SCALE,
    zoom: uw.ZoomOption = DEFAULT_ZOOM,
    fit_margin: uw.FitMarginOption = 1.15,
    supersample: uw.SupersampleOption = 1,
    downsample_filter: uw.DownsampleFilterOption = "lanczos",
    texture_filter: uw.TextureFilterOption = "nearest",
    texture_scale: uw.TextureScaleOption = 4,
    backend: uw.BackendOption = "auto",
    gamedir: GameDirOption = None,
) -> None:
    """Render the eight levels of the Abyss in 3D, one below the other."""
    views = views or ["iso-ne"]
    options = uw.options_of(locals(), "output", "gamedir")
    uw.validate_view_options(
        downsample_filter=downsample_filter,
        texture_filter=texture_filter,
        backend=backend,
        views=views,
    )
    folder = export_output(output, "uw1", "map-stack")
    _maps(
        gamedir,
        "Rendered UW1 stacked levels",
        lambda levels: render_stacked_worlds(
            levels,
            folder,
            worlds=[ABYSS],
            **options,  # type: ignore[arg-type]
        ),
    )


@uw1_app.command("map-3d-export")
@meta(
    subject="maps", action="export", results=("files",), params={"output": "output-dir"}
)
def map_3d_export_cmd(
    output: uw.OutputDirOption = None,
    level: Annotated[
        int, typer.Option("--level", min=1, max=9, help="Level, 1 to 9")
    ] = 1,
    region: uw.RegionOption = None,
    include_ceilings: uw.IncludeCeilingsOption = False,
    no_sprites: uw.NoSpritesOption = False,
    model_scale: uw.SceneModelScaleOption = 1.0,
    sprite_scale: uw.SpriteScaleOption = 1.0,
    tick: uw.TickOption = 0,
    z_scale: uw.ZScaleOption = DEFAULT_Z_SCALE,
    gamedir: GameDirOption = None,
) -> None:
    """Export a level as a GLB file, with a named node for everything placed on it."""
    options = uw.options_of(
        locals(), "output", "level", "region", "no_sprites", "gamedir"
    )
    folder = export_output(output, "uw1", "map-3d-export")
    _maps(
        gamedir,
        "Exported UW1 3D map",
        lambda levels: [
            export_map_scene(
                levels,
                folder,
                slot=level,
                region=parse_tile_region(region),
                include_sprites=not no_sprites,
                **options,  # type: ignore[arg-type]
            )
        ],
    )


@uw1_app.command("map-grid")
@meta(
    subject="maps", action="render", results=("files",), params={"output": "output-dir"}
)
def map_grid_cmd(
    output: uw.OutputDirOption = None,
    level: LevelsOption = None,
    tile_size: uw.TileSizeOption = 64,
    margin: uw.MarginOption = 56,
    background: uw.BackgroundOption = "#08090b",
    grid_label_step: uw.GridLabelStepOption = 1,
    coordinate_mode: uw.CoordinateModeOption = "display",
    no_solid_labels: uw.NoSolidLabelsOption = False,
    gamedir: GameDirOption = None,
) -> None:
    """Render levels as flat grids of tiles with their coordinates."""
    options = uw.options_of(locals(), "output", "level", "gamedir")
    folder = export_output(output, "uw1", "map-grid")
    _maps(
        gamedir,
        "Rendered UW1 grid",
        lambda levels: render_grids_direct(
            levels, folder, slots=level or [1], **options
        ),
    )


@uw1_app.command("map-extract")
@meta(
    subject="maps", action="export", results=("files",), params={"output": "output-dir"}
)
def map_extract_cmd(
    output: uw.OutputDirOption = None,
    level: Annotated[
        Optional[list[int]],
        typer.Option(
            "--level",
            min=1,
            max=9,
            help="Level, 1 to 9; repeat as needed (default: all)",
        ),
    ] = None,
    gamedir: GameDirOption = None,
) -> None:
    """Write levels as JSON: their tiles, objects, textures and animations."""
    folder = export_output(output, "uw1", "map-extract")
    _maps(
        gamedir,
        "Extracted UW1 level",
        lambda levels: extract_levels(levels, folder, level or levels.slots),
    )


add_archive_commands(uw1_app, "uw1")
add_picture_commands(uw1_app, "uw1")
add_sound_commands(uw1_app, "uw1")
add_placed_commands(uw1_app, "uw1")
add_text_commands(uw1_app, "uw1")
add_animation_commands(uw1_app, "uw1")
add_model_commands(uw1_app, "uw1")
