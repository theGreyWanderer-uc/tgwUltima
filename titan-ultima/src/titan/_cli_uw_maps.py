"""What the map commands of the two Ultima Underworld games share: their options, the checks
on them, and how a command tells which maps it made.

The commands are in each game's CLI (:mod:`titan.uw1.cli`, :mod:`titan.uw2.cli.maps`), since
they number their maps differently; what draws the maps is the same.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Iterable, Literal, Mapping, Optional

import typer

from titan._config import DEFAULT_OUTPUT
from titan._resolution import Resolution, resolution_factor, scale_file
from titan._results import record_output
from titan.uw2.map3d import BACKENDS, DOWNSAMPLE_FILTERS, TEXTURE_FILTERS, VIEWS
from titan.uw2.scene3d import CEILING_SOURCES

OutputDirOption = Annotated[
    Optional[str], typer.Option("-o", "--output-dir", help=DEFAULT_OUTPUT.strip())
]
TickOption = Annotated[
    int,
    typer.Option("--tick", help="Which step of their animation things are shown at"),
]
ZScaleOption = Annotated[
    float,
    typer.Option("--z-scale", help="Map height units per rendered unit"),
]

# map-render: the cutaway
ResolutionOption = Annotated[
    Resolution,
    typer.Option("--resolution", help="Output size in percent of full resolution"),
]
TileSizeOption = Annotated[
    int, typer.Option("--tile-size", help="Pixels per tile at full resolution")
]
LiftPixelsOption = Annotated[
    float, typer.Option("--lift-pixels", help="Pixels a floor moves for each step up")
]
FloorHeightOption = Annotated[
    float,
    typer.Option("--floor-height-per-lift", help="Map height units in one step up"),
]
WallHeightScaleOption = Annotated[
    float, typer.Option("--wall-height-scale", help="Scale for the height of walls")
]
MaxWallHeightOption = Annotated[
    float, typer.Option("--max-wall-height", help="The most a wall takes, in pixels")
]
NoObstructionClipOption = Annotated[
    bool,
    typer.Option(
        "--no-obstruction-clip", help="Let walls cover the floors behind them"
    ),
]
MarginOption = Annotated[
    int, typer.Option("--margin", help="Pixels around the map at full resolution")
]
BackgroundOption = Annotated[
    str, typer.Option("--background", help="Color around the map (#RRGGBB)")
]
OrientationOption = Annotated[
    Literal["display", "raw"], typer.Option("--orientation", help="display or raw")
]
FloorTextureTransformOption = Annotated[
    Literal["auto", "none", "flip-y", "flip-x", "rotate-180"],
    typer.Option(
        "--floor-texture-transform",
        help="auto, none, flip-y, flip-x, or rotate-180",
    ),
]
NoDoorsOption = Annotated[bool, typer.Option("--no-doors", help="Do not draw doors")]
NoFlatObjectsOption = Annotated[
    bool,
    typer.Option(
        "--no-flat-objects",
        help="Do not draw what is on walls: stairs, banners, levers, writing",
    ),
]
NoBridgesOption = Annotated[
    bool, typer.Option("--no-bridges", help="Do not draw bridges, to see below them")
]
NoObjectsOption = Annotated[
    bool,
    typer.Option("--no-objects", help="Do not draw OBJECTS.GR or ANIMO.GR sprites"),
]
ObjectScaleOption = Annotated[
    float,
    typer.Option(
        "--object-scale",
        min=0.01,
        help="Sprite scale at 64-pixel tiles; scales with --tile-size",
    ),
]
NoModelsOption = Annotated[
    bool,
    typer.Option("--no-models", help="Do not draw model-based common objects"),
]
ModelStyleOption = Annotated[
    Literal["icons", "geometry"],
    typer.Option(
        "--model-style",
        help="icons (OBJECTS.GR, default) or geometry (the program's 3D models)",
    ),
]
ModelIconScaleOption = Annotated[
    float,
    typer.Option(
        "--model-icon-scale",
        min=0.01,
        help="Scale for OBJECTS.GR furniture icons at 64-pixel tiles",
    ),
]
ModelScaleOption = Annotated[
    float,
    typer.Option("--model-scale", min=0.01, help="Scale for executable model geometry"),
]
SolidFillOption = Annotated[
    Literal["none", "between", "adjacent", "interior", "bbox"],
    typer.Option("--solid-fill", help="none, between, adjacent, interior, or bbox"),
]
SolidFillTextureOption = Annotated[
    Literal["wall", "floor"],
    typer.Option("--solid-fill-texture", help="wall or floor"),
]
SolidFillBrightnessOption = Annotated[
    float,
    typer.Option("--solid-fill-brightness", help="How bright the filled rock is"),
]
DebugGridOption = Annotated[
    bool, typer.Option("--debug-grid", help="Draw the tiles' coordinates over the map")
]
GridLabelStepOption = Annotated[
    int, typer.Option("--grid-label-step", help="Label every Nth tile")
]
GridCoordinateModeOption = Annotated[
    Literal["display", "raw", "both"],
    typer.Option("--grid-coordinate-mode", help="display, raw, or both"),
]

RENDER_ALTERNATIVES = {
    "no_objects": ("tick", "object_scale"),
    "no_models": ("model_style", "model_icon_scale", "model_scale"),
}
"""``@meta`` of ``map-render``: drawn only while the matching "no ..." switch is off."""
RENDER_GROUPS = {
    "debug_grid": ("grid_label_step", "grid_coordinate_mode"),
    "solid_fill": ("solid_fill_texture", "solid_fill_brightness"),
}
RENDER_GEOMETRY = (
    "tile_size",
    "lift_pixels",
    "floor_height_per_lift",
    "wall_height_scale",
    "max_wall_height",
    "no_obstruction_clip",
    "margin",
    "background",
    "orientation",
    "floor_texture_transform",
)

# map-3d-render, map-3d-export and map-stack
RegionOption = Annotated[
    Optional[str],
    typer.Option("--region", help="Inclusive tile bounds: x1,y1,x2,y2"),
]
ViewsOption = Annotated[
    Optional[list[str]],
    typer.Option(
        "--view",
        help="iso-ne/nw/se/sw, low-ne, low-nw, south, low-s, top, or plan",
    ),
]
SizeOption = Annotated[int, typer.Option("--size", help="Square PNG size")]
WidthOption = Annotated[
    Optional[int], typer.Option("--width", help="Override --size horizontally")
]
HeightOption = Annotated[
    Optional[int], typer.Option("--height", help="Override --size vertically")
]
PlanScaleOption = Annotated[
    int,
    typer.Option(
        "--plan-scale",
        help="Tile size for self-sizing views, in multiples of 64 pixels",
    ),
]
NativeOption = Annotated[
    bool,
    typer.Option(
        "--native",
        help="Size every view so no floor tile falls below native resolution",
    ),
]
IncludeCeilingsOption = Annotated[
    bool, typer.Option("--include-ceilings", help="Also draw the ceilings")
]
NoSpritesOption = Annotated[
    bool, typer.Option("--no-sprites", help="Do not place things that are pictures")
]
IncludeSpritesOption = Annotated[
    bool, typer.Option("--include-sprites", help="Also place object billboards")
]
SceneModelScaleOption = Annotated[
    float, typer.Option("--model-scale", help="Scale for 3D models")
]
SpriteScaleOption = Annotated[
    float, typer.Option("--sprite-scale", help="Scale for things that are pictures")
]
ZoomOption = Annotated[float, typer.Option("--zoom", help="Above 1.0 crops closer in")]
FitMarginOption = Annotated[
    float, typer.Option("--fit-margin", help="Extra framing around the map")
]
SupersampleOption = Annotated[
    int, typer.Option("--supersample", help="Render at N x, then downsample")
]
DownsampleFilterOption = Annotated[
    str, typer.Option("--downsample-filter", help="lanczos, nearest, or box")
]
TextureFilterOption = Annotated[
    str,
    typer.Option("--texture-filter", help="linear, or nearest for crisp pixels"),
]
TextureScaleOption = Annotated[
    int, typer.Option("--texture-scale", help="Nearest pre-scale for textures")
]
BackendOption = Annotated[
    str, typer.Option("--backend", help="pyvista, software, or auto")
]
StackGapOption = Annotated[
    float, typer.Option("--stack-gap", help="Vertical distance between levels")
]
StaggerXOption = Annotated[
    float, typer.Option("--stagger-x", help="Tiles each level is moved east")
]
StaggerYOption = Annotated[
    float, typer.Option("--stagger-y", help="Tiles each level is moved north")
]

# map-grid
CoordinateModeOption = Annotated[
    Literal["display", "raw", "both"],
    typer.Option("--coordinate-mode", help="display, raw, or both"),
]
NoSolidLabelsOption = Annotated[
    bool, typer.Option("--no-solid-labels", help="Label only non-solid tiles")
]


def validate_view_options(
    *,
    downsample_filter: str | None = None,
    texture_filter: str | None = None,
    backend: str | None = None,
    ceiling_source: str | None = None,
    views: Iterable[str] = (),
) -> None:
    """Reject bad choices as usage errors rather than runtime failures."""
    checks = (
        ("--downsample-filter", downsample_filter, tuple(DOWNSAMPLE_FILTERS)),
        ("--texture-filter", texture_filter, TEXTURE_FILTERS),
        ("--backend", backend, BACKENDS),
        ("--ceiling-source", ceiling_source, CEILING_SOURCES),
        *(("--view", view, tuple(sorted(VIEWS))) for view in views),
    )
    for hint, value, allowed in checks:
        if value is not None and value not in allowed:
            raise typer.BadParameter(
                f"must be one of {', '.join(allowed)}", param_hint=hint
            )


def options_of(arguments: Mapping[str, object], *others: str) -> dict[str, object]:
    """A command's arguments but for those named, for the function that takes the rest."""
    return {name: value for name, value in arguments.items() if name not in others}


def report_maps(written: Iterable[Path], label: str, resolution: str = "full") -> None:
    """Shrink finished maps to *resolution*, and say where they are. The folder may be
    titan's own, so each file is a result of the command."""
    factor = resolution_factor(resolution)
    for path in written:
        scale_file(path, factor)
        typer.echo(f"{label}: {path}")
        record_output(path)
