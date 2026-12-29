"""``titan uw2`` LEV.ARK map extract, verify, grid, render and 3D commands."""

from __future__ import annotations

import json
import struct
from pathlib import Path
from types import SimpleNamespace
from typing import Annotated, Optional

import typer

from titan import _cli_uw_maps as uw
from titan._cli_aliases import TextOrJson
from titan._config import export_output
from titan._meta import meta
from titan.uw2.cli._common import (
    CeilingSourceOption,
    GameDirOption,
    NameFilesOption,
    SlotsOption,
    _require_file,
    _require_uw2_game_directory,
    _uw2_data_file,
)
from titan.uw2.grid_render import render_grids_direct
from titan.uw2.map3d import (
    DEFAULT_ZOOM,
    export_map_scene,
    render_map_scene,
    render_stacked_worlds,
)
from titan.uw2.map_pipeline import (
    export_render_assets,
    extract_maps,
    render_maps,
    render_maps_direct,
    verify_maps,
)
from titan.uw2.scene3d import (
    DEFAULT_Z_SCALE,
    UW2SceneError,
    parse_tile_region,
)
from titan.errors import exit_code


def cmd_map_extract(args: SimpleNamespace) -> int:
    """Decode LEV.ARK into renderer-ready level JSON."""
    game_directory = _require_uw2_game_directory(args.gamedir)
    lev_path = _uw2_data_file("LEV.ARK", game_directory)
    if not _require_file(lev_path, "map archive"):
        return 1
    try:
        summaries = extract_maps(
            game_directory,
            args.output,
            slots=args.slots,
            write_decoded_blocks=args.write_decoded_blocks,
        )
    except (OSError, KeyError, ValueError) as error:
        typer.echo(f"ERROR: {error}", err=True)
        return exit_code(error)
    typer.echo(f"Extracted {len(summaries)} UU2 maps: {Path(args.output)}")
    return 0


def cmd_map_verify(args: SimpleNamespace) -> int:
    """Smoke-check LEV.ARK block shapes and decode every populated slot."""
    game_directory = _require_uw2_game_directory(args.gamedir)
    lev_path = _uw2_data_file("LEV.ARK", game_directory)
    if not _require_file(lev_path, "map archive"):
        return 1
    try:
        report = verify_maps(game_directory)
    except (OSError, KeyError, ValueError, struct.error) as error:
        typer.echo(f"ERROR: {error}", err=True)
        return exit_code(error)

    if args.output:
        destination = Path(args.output)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(json.dumps(report, indent=2), encoding="utf-8")
        typer.echo(f"Wrote UU2 map verification report: {destination}")

    if args.json_output:
        typer.echo(json.dumps(report, indent=2))
    else:
        slots = report["populated_level_slots"]
        typer.echo(f"LEV.ARK: {report['lev_ark']}")
        typer.echo(f"Header prefix: {report['header_prefix_hex']}")
        typer.echo(
            f"Blocks: {report['block_count']} total, "
            f"{report['available_blocks']} available"
        )
        typer.echo(f"Populated level slots: {len(slots)}")
        typer.echo("Slots: " + ", ".join(str(slot) for slot in slots))
        typer.echo(
            "Observed 0x7c06 markers: "
            + ", ".join(
                f"{marker} x{count}"
                for marker, count in report["level_markers"].items()
            )
        )

    if not report["ok"]:
        typer.echo("", err=True)
        typer.echo("Errors:", err=True)
        for error_text in report["errors"]:
            typer.echo(f"- {error_text}", err=True)
        return 1

    typer.echo("Smoke checks passed.")
    return 0


def cmd_map_grid(args: SimpleNamespace) -> int:
    """Render flat top-down diagnostic grids from original files."""
    game_directory = _require_uw2_game_directory(args.gamedir)
    lev_path = _uw2_data_file("LEV.ARK", game_directory)
    if not _require_file(lev_path, "map archive"):
        return 1
    slots = args.slots if args.slots else [0]
    options = uw.options_of(vars(args), "gamedir", "output", "slots")
    try:
        written = render_grids_direct(
            game_directory, args.output, slots=slots, **options
        )
    except (OSError, KeyError, ValueError) as error:
        typer.echo(f"ERROR: {error}", err=True)
        return exit_code(error)
    for path in written:
        typer.echo(f"Rendered UU2 grid: {path}")
    return 0


def cmd_map_3d_render(args: SimpleNamespace) -> int:
    """Render one textured map scene from camera presets."""
    game_directory = _require_uw2_game_directory(args.gamedir)
    slots = args.slot if isinstance(args.slot, (list, tuple)) else [args.slot]
    written: list[Path] = []
    try:
        for slot in slots:
            written.extend(
                render_map_scene(
                    game_directory,
                    args.output,
                    slot=slot,
                    region=parse_tile_region(args.region),
                    views=args.views,
                    size=args.size,
                    width=args.width,
                    height=args.height,
                    include_ceilings=args.include_ceilings,
                    include_sprites=not args.no_sprites,
                    model_scale=args.model_scale,
                    sprite_scale=args.sprite_scale,
                    tick=args.tick,
                    ceiling_source=args.ceiling_source,
                    z_scale=args.z_scale,
                    zoom=args.zoom,
                    fit_margin=args.fit_margin,
                    supersample=args.supersample,
                    downsample_filter=args.downsample_filter,
                    texture_filter=args.texture_filter,
                    texture_scale=args.texture_scale,
                    backend=args.backend,
                    name_files=args.name_files,
                    plan_scale=getattr(args, "plan_scale", 1),
                    native=getattr(args, "native", False),
                )
            )
    except (OSError, KeyError, ValueError, UW2SceneError) as error:
        typer.echo(f"ERROR: {error}", err=True)
        return exit_code(error)
    for path in written:
        typer.echo(f"Rendered UU2 3D map: {path}")
    return 0


def cmd_map_stack(args: SimpleNamespace) -> int:
    """Render each world's levels as one vertically stacked cutaway."""
    game_directory = _require_uw2_game_directory(args.gamedir)
    lev_path = _uw2_data_file("LEV.ARK", game_directory)
    if not _require_file(lev_path, "map archive"):
        return 1
    try:
        written = render_stacked_worlds(
            game_directory,
            args.output,
            worlds=args.worlds,
            max_levels=args.max_levels,
            views=args.views,
            size=args.size,
            width=args.width,
            height=args.height,
            include_ceilings=args.include_ceilings,
            include_sprites=args.include_sprites,
            stack_gap=args.stack_gap,
            stagger_x=args.stagger_x,
            stagger_y=args.stagger_y,
            ceiling_source=args.ceiling_source,
            z_scale=args.z_scale,
            zoom=args.zoom,
            fit_margin=args.fit_margin,
            supersample=args.supersample,
            downsample_filter=args.downsample_filter,
            texture_filter=args.texture_filter,
            texture_scale=args.texture_scale,
            backend=args.backend,
            tick=args.tick,
        )
    except (OSError, KeyError, ValueError, UW2SceneError) as error:
        typer.echo(f"ERROR: {error}", err=True)
        return exit_code(error)
    for path in written:
        typer.echo(f"Rendered UU2 stacked world: {path}")
    return 0


def cmd_map_3d_export(args: SimpleNamespace) -> int:
    """Export one textured map scene as GLB with individual object nodes."""
    game_directory = _require_uw2_game_directory(args.gamedir)
    try:
        written = export_map_scene(
            game_directory,
            args.output,
            slot=args.slot,
            region=parse_tile_region(args.region),
            include_ceilings=args.include_ceilings,
            include_sprites=not args.no_sprites,
            model_scale=args.model_scale,
            sprite_scale=args.sprite_scale,
            tick=args.tick,
            ceiling_source=args.ceiling_source,
            z_scale=args.z_scale,
            name_files=args.name_files,
        )
    except (OSError, KeyError, ValueError, UW2SceneError) as error:
        typer.echo(f"ERROR: {error}", err=True)
        return exit_code(error)
    typer.echo(f"Exported UU2 3D map: {written}")
    return 0


def cmd_map_render(args: SimpleNamespace) -> int:
    """Render directly from original archives; intermediates are optional."""
    game_directory = _require_uw2_game_directory(args.gamedir)
    output = Path(args.output)
    workdir = Path(args.workdir or output / "_map_data")
    reuse_workdir = bool(getattr(args, "reuse_workdir", False))
    keep_intermediates = bool(getattr(args, "keep_intermediates", False))
    render_options = uw.options_of(
        vars(args),
        "gamedir",
        "output",
        "workdir",
        "slots",
        "reuse_workdir",
        "keep_intermediates",
        "resolution",
    )
    try:
        if reuse_workdir:
            written = render_maps(
                workdir,
                output,
                slots=args.slots,
                **render_options,
            )
        else:
            if keep_intermediates:
                summaries = extract_maps(game_directory, workdir, slots=args.slots)
                if len(summaries) != len(set(args.slots)):
                    missing = sorted(
                        set(args.slots) - {row["slot_index"] for row in summaries}
                    )
                    raise ValueError(f"unavailable UU2 map slots: {missing}")
                counts = export_render_assets(game_directory, workdir)
                typer.echo(
                    "Kept map intermediates: "
                    + ", ".join(f"{name}={count}" for name, count in counts.items())
                )
            written = render_maps_direct(
                game_directory,
                output,
                slots=args.slots,
                **render_options,
            )
    except (OSError, KeyError, ValueError) as error:
        typer.echo(f"ERROR: {error}", err=True)
        return exit_code(error)
    uw.report_maps(written, "Rendered UU2 map", getattr(args, "resolution", "full"))
    return 0


@meta(
    subject="maps", action="export", results=("files",), params={"output": "output-dir"}
)
def map_extract_cmd(
    output: Annotated[
        str, typer.Option("-o", "--output-dir", help="Extraction directory")
    ],
    slots: SlotsOption = None,
    write_decoded_blocks: Annotated[
        bool,
        typer.Option("--write-decoded-blocks", help="Also preserve decoded ARK blocks"),
    ] = False,
    gamedir: GameDirOption = None,
) -> None:
    """Decode LEV.ARK maps, objects, automap data, notes, and lighting."""
    raise SystemExit(cmd_map_extract(SimpleNamespace(**locals())))


@meta(
    subject="maps",
    action="check",
    results=("json", "text"),
    params={"output_format": "format", "output": "output-file"},
)
def map_verify_cmd(
    output_format: Annotated[
        TextOrJson,
        typer.Option(
            "--format", help="Output format: text (default) or json (the full report)"
        ),
    ] = TextOrJson.text,
    output: Annotated[
        Optional[str], typer.Option("-o", "--output", help="Optional JSON report path")
    ] = None,
    gamedir: GameDirOption = None,
) -> None:
    """Smoke-check LEV.ARK block shapes and decode every populated map slot."""
    json_output = output_format is TextOrJson.json
    raise SystemExit(
        cmd_map_verify(
            SimpleNamespace(json_output=json_output, output=output, gamedir=gamedir)
        )
    )


@meta(
    subject="maps", action="render", results=("files",), params={"output": "output-dir"}
)
def map_3d_render_cmd(
    output: uw.OutputDirOption = None,
    slot: Annotated[
        Optional[list[int]],
        typer.Option("--slot", help="Zero-based LEV.ARK map slot; repeat as needed"),
    ] = None,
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
    ceiling_source: CeilingSourceOption = "runtime",
    z_scale: uw.ZScaleOption = DEFAULT_Z_SCALE,
    zoom: uw.ZoomOption = DEFAULT_ZOOM,
    fit_margin: uw.FitMarginOption = 1.0,
    supersample: uw.SupersampleOption = 1,
    downsample_filter: uw.DownsampleFilterOption = "lanczos",
    texture_filter: uw.TextureFilterOption = "linear",
    texture_scale: uw.TextureScaleOption = 1,
    backend: uw.BackendOption = "auto",
    name_files: NameFilesOption = False,
    gamedir: GameDirOption = None,
) -> None:
    """Render textured UU2 tile geometry and individually placed objects."""
    output = export_output(output, "uw2", "map-3d-render")
    views = views or ["iso-ne", "top"]
    slot = slot if slot else [0]
    uw.validate_view_options(
        downsample_filter=downsample_filter,
        texture_filter=texture_filter,
        backend=backend,
        ceiling_source=ceiling_source,
    )
    raise SystemExit(cmd_map_3d_render(SimpleNamespace(**locals())))


@meta(
    subject="maps", action="render", results=("files",), params={"output": "output-dir"}
)
def map_stack_cmd(
    output: uw.OutputDirOption = None,
    worlds: Annotated[
        Optional[list[str]],
        typer.Option("--world", help="World-name slug filter; repeat as needed"),
    ] = None,
    max_levels: Annotated[
        Optional[int],
        typer.Option("--max-levels", help="Only the first N levels per world"),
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
    ceiling_source: CeilingSourceOption = "runtime",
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
    """Render each world's levels as one vertically stacked cutaway."""
    output = export_output(output, "uw2", "map-stack")
    views = views or ["iso-ne"]
    uw.validate_view_options(
        downsample_filter=downsample_filter,
        texture_filter=texture_filter,
        backend=backend,
        ceiling_source=ceiling_source,
    )
    raise SystemExit(cmd_map_stack(SimpleNamespace(**locals())))


@meta(
    subject="maps", action="export", results=("files",), params={"output": "output-dir"}
)
def map_3d_export_cmd(
    output: uw.OutputDirOption = None,
    slot: Annotated[
        int, typer.Option("--slot", help="Zero-based LEV.ARK map slot")
    ] = 0,
    region: uw.RegionOption = None,
    include_ceilings: uw.IncludeCeilingsOption = False,
    no_sprites: uw.NoSpritesOption = False,
    model_scale: uw.SceneModelScaleOption = 1.0,
    sprite_scale: uw.SpriteScaleOption = 1.0,
    tick: uw.TickOption = 0,
    ceiling_source: CeilingSourceOption = "runtime",
    z_scale: uw.ZScaleOption = DEFAULT_Z_SCALE,
    name_files: NameFilesOption = False,
    gamedir: GameDirOption = None,
) -> None:
    """Export textured UU2 map GLB; retain every placed item as named nodes."""
    output = export_output(output, "uw2", "map-3d-export")
    uw.validate_view_options(ceiling_source=ceiling_source)
    raise SystemExit(cmd_map_3d_export(SimpleNamespace(**locals())))


@meta(
    subject="maps",
    action="render",
    results=("files",),
    params={"output": "output-dir", "workdir": "working-dir"},
    option_alternatives={**uw.RENDER_ALTERNATIVES, "no_lighting": ("min_brightness",)},
    option_groups=uw.RENDER_GROUPS,
    option_sets={
        "Geometry": uw.RENDER_GEOMETRY,
        "Intermediate files": ("workdir", "keep_intermediates", "reuse_workdir"),
    },
)
def map_render_cmd(
    output: uw.OutputDirOption = None,
    resolution: uw.ResolutionOption = "25",
    slots: SlotsOption = None,
    workdir: Annotated[
        Optional[str],
        typer.Option("--workdir", help="Optional intermediate data directory"),
    ] = None,
    keep_intermediates: Annotated[
        bool,
        typer.Option(
            "--keep-intermediates",
            help="Also write extracted JSON and texture PNG files",
        ),
    ] = False,
    reuse_workdir: Annotated[
        bool,
        typer.Option(
            "--reuse-workdir",
            help="Use legacy extracted workdir instead of original archives",
        ),
    ] = False,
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
    no_lighting: Annotated[bool, typer.Option("--no-lighting")] = False,
    min_brightness: Annotated[float, typer.Option("--min-brightness")] = 0.35,
    debug_grid: uw.DebugGridOption = False,
    grid_label_step: uw.GridLabelStepOption = 1,
    grid_coordinate_mode: uw.GridCoordinateModeOption = "display",
    name_files: NameFilesOption = False,
    gamedir: GameDirOption = None,
) -> None:
    """Render UU2 levels from original files using the U7-style cutaway pipeline."""
    output = export_output(output, "uw2", "map-render")
    slots = slots or [0]
    if keep_intermediates and reuse_workdir:
        raise typer.BadParameter(
            "cannot combine with --reuse-workdir", param_hint="--keep-intermediates"
        )
    if tick < 0:
        raise typer.BadParameter("must be non-negative", param_hint="--tick")
    raise SystemExit(cmd_map_render(SimpleNamespace(**locals())))


@meta(
    subject="maps", action="render", results=("files",), params={"output": "output-dir"}
)
def map_grid_cmd(
    output: Annotated[
        str, typer.Option("-o", "--output-dir", help="Rendered PNG directory")
    ],
    slots: SlotsOption = None,
    tile_size: uw.TileSizeOption = 64,
    margin: uw.MarginOption = 56,
    background: uw.BackgroundOption = "#08090b",
    grid_label_step: uw.GridLabelStepOption = 1,
    coordinate_mode: uw.CoordinateModeOption = "display",
    no_solid_labels: uw.NoSolidLabelsOption = False,
    name_files: NameFilesOption = False,
    gamedir: GameDirOption = None,
) -> None:
    """Render flat top-down diagnostic tile grids with coordinate labels."""
    raise SystemExit(cmd_map_grid(SimpleNamespace(**locals())))
