"""Ultima V CLI, registered as ``titan u5laz``."""

from __future__ import annotations

__all__ = ["u5laz_app"]

import json
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Literal, Optional

import typer

from titan._cli_archives import add_archive_commands
from titan._cli_models import add_model_commands
from titan._cli_pictures import add_picture_commands
from titan._cli_placed import add_placed_commands
from titan._cli_sounds import add_sound_commands
from titan._cli_texts import add_text_commands
from titan._cli_animations import add_animation_commands
from titan._cli_aliases import TextOrJson, alias_group
from titan._meta import Installation, configured_install, inspect_install, meta
from titan._config import DEFAULT_OUTPUT, export_output
from titan._resolution import RESOLUTION_HELP, Resolution, resolution_factor, size_tag
from titan.errors import EXIT_CODES, InstallNotFoundError
from titan.u5laz.lazarus import (
    ENGINE_BUILD,
    LAZARUS_FILES,
    LazarusReport,
    user_data_folder,
    verify_install,
)

if TYPE_CHECKING:
    from titan.dungeon_siege.scene_glb import GlbExport
    from titan.u5laz.maps import LazarusMap

u5laz_app = typer.Typer(
    cls=alias_group({}),
    name="u5laz",
    help="Ultima V: Lazarus (the Dungeon Siege remake) — install check, fonts and maps.",
    no_args_is_help=True,
    pretty_exceptions_enable=False,
)


StockRaw = Annotated[
    Path,
    typer.Argument(
        exists=True, dir_okay=False, help="Original marked Dungeon Siege RAW"
    ),
]
FontGas = Annotated[
    Optional[Path],
    typer.Option(
        "--fonts-gas",
        exists=True,
        dir_okay=False,
        help="Read the stock layout by texture name",
    ),
]
LineHeight = Annotated[
    Optional[int],
    typer.Option(
        "--line-height", min=1, help="Stock scan row spacing in pixels (overrides GAS)"
    ),
]
FirstChar = Annotated[
    Optional[int],
    typer.Option(
        "--first-char",
        min=0,
        max=255,
        help="First stock byte (overrides GAS startrange, default 32)",
    ),
]
FontScale = Annotated[
    int, typer.Option("--scale", min=2, help="Whole-number enlargement")
]


@u5laz_app.command("font-inspect")
@meta(
    subject="fonts",
    action="view",
    results=("text", "json"),
    params={
        "stock": "input-file",
        "fonts_gas": "input-file",
        "output_format": "format",
    },
)
def font_inspect_cmd(
    stock: StockRaw,
    fonts_gas: FontGas = None,
    line_height: LineHeight = None,
    first_char: FirstChar = None,
    output_format: Annotated[
        TextOrJson, typer.Option("--format", help="Include per-byte metrics with json")
    ] = TextOrJson.text,
) -> None:
    """Read a marked Siege bitmap font and measure its layout and ink."""
    from titan.dungeon_siege.font_analysis import font_report
    from titan.dungeon_siege.font_remaster import read_stock_font

    info = font_report(
        read_stock_font(
            stock, fonts_gas=fonts_gas, line_height=line_height, first_char=first_char
        )
    )
    if output_format is TextOrJson.json:
        typer.echo(json.dumps(info, indent=2))
        return
    width, height = info["size"]
    typer.echo(
        f"{stock.name}  {width}x{height}  line {info['line_height']}  cap {info['cap_height']}  baseline {info['baseline']}"
    )
    typer.echo(
        f"{info['count']} cells  0x{info['first']:02X}-0x{info['last']:02X}  {info['ink']} ink pixels  {info['solid_2x2']} solid 2x2 blocks"
    )
    for field in ("blank", "visible_markers", "multiple_components"):
        typer.echo(f"{field}: {' '.join(info[field]) or 'none'}")
    for note in info["notes"]:
        typer.echo(note, err=True)


@u5laz_app.command("font-compare")
@meta(
    subject="fonts",
    action="compare",
    results=("files",),
    params={
        "stock": "input-file",
        "candidate": "input-file",
        "fonts_gas": "input-file",
        "output_dir": "output-dir",
    },
)
def font_compare_cmd(
    stock: StockRaw,
    candidate: Annotated[
        Path, typer.Argument(exists=True, dir_okay=False, help="Remastered font RAW")
    ],
    scale: FontScale = 2,
    fonts_gas: FontGas = None,
    line_height: LineHeight = None,
    first_char: FirstChar = None,
    output_dir: Annotated[
        Optional[str],
        typer.Option(
            "-o",
            "--output-dir",
            help="Folder for comparison JSON and sampling preview" + DEFAULT_OUTPUT,
        ),
    ] = None,
) -> None:
    """Check scaled cells against stock and preview point and linear filtering."""
    from titan.dungeon_siege.font_analysis import compare_fonts, sampling_preview
    from titan.dungeon_siege.font_remaster import read_stock_font

    base = read_stock_font(
        stock, fonts_gas=fonts_gas, line_height=line_height, first_char=first_char
    )
    other = read_stock_font(
        candidate, first_char=min(base.cells), line_height=base.height * scale
    )
    report = compare_fonts(base, other, scale)
    target = Path(export_output(output_dir, "u5laz", "font-compare"))
    target.mkdir(parents=True, exist_ok=True)
    (target / "comparison.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    sampling_preview(base, other).save(target / "sampling.png")
    typer.echo(f"Report: {target / 'comparison.json'}")
    typer.echo(f"Preview: {target / 'sampling.png'}")
    for note in base.notes + other.notes:
        typer.echo(note, err=True)
    if report["errors"]:
        for error in report["errors"][:10]:
            typer.echo(error, err=True)
        raise typer.Exit(EXIT_CODES["invalid-data"])
    typer.echo(f"Verified {len(base.cells)} cells at {scale}x")


@u5laz_app.command("font-remaster")
@meta(
    subject="fonts",
    action="convert",
    results=("files",),
    params={
        "stock": "input-file",
        "fonts_gas": "input-file",
        "font": "input-file",
        "glyph_dir": "input-dir",
        "output_dir": "output-dir",
    },
)
def font_remaster_cmd(
    stock: StockRaw,
    scale: FontScale = 2,
    fonts_gas: FontGas = None,
    line_height: LineHeight = None,
    cap_height: Annotated[
        Optional[int],
        typer.Option(
            "--cap-height", min=1, help="Stock capital or figure height in pixels"
        ),
    ] = None,
    baseline: Annotated[
        Optional[int],
        typer.Option(
            "--baseline",
            min=1,
            help="Stock pixels from cell top to just below the capitals",
        ),
    ] = None,
    first_char: FirstChar = None,
    font: Annotated[
        Optional[Path],
        typer.Option(
            "--font",
            exists=True,
            dir_okay=False,
            help="Draft editable glyphs from a TTF or OTF",
        ),
    ] = None,
    glyph_dir: Annotated[
        Optional[Path],
        typer.Option(
            "--glyph-dir",
            exists=True,
            file_okay=False,
            help="Rebuild from edited black and white PNGs",
        ),
    ] = None,
    output_dir: Annotated[
        Optional[str],
        typer.Option(
            "-o",
            "--output-dir",
            help="Folder for the remastered RAW and preview" + DEFAULT_OUTPUT,
        ),
    ] = None,
) -> None:
    """Remaster a Dungeon Siege bitmap font with sharper art at --scale.

    Use a magenta-marked Siege RAW. Supply --fonts-gas for the original
    measurements or let Titan infer them. Use --font once, edit the glyphs
    folder, then use --glyph-dir with the same stock layout.
    """
    from titan.dungeon_siege.font_remaster import remaster_font

    if (font is None) == (glyph_dir is None):
        raise typer.BadParameter("Give exactly one of --font or --glyph-dir")
    target = Path(export_output(output_dir, "u5laz", "font-remaster"))
    result = remaster_font(
        stock,
        target,
        scale=scale,
        font=font,
        glyph_dir=glyph_dir,
        first_char=first_char,
        fonts_gas=fonts_gas,
        line_height=line_height,
        cap_height=cap_height,
        baseline=baseline,
    )
    for note in result.notes:
        typer.echo(note, err=True)
    if result.fallback:
        typer.echo(
            f"Used {scale}x stock ink for: "
            + " ".join(f"{code:02X}" for code in result.fallback)
        )
    if result.glyphs:
        typer.echo(f"Editable glyphs: {result.glyphs}")
    width, height = result.size
    typer.echo(
        f"Remastered font: {result.target} ({width}x{height}, "
        f"line height {result.line_height})"
    )
    typer.echo(f"Preview: {target / 'preview.png'}")


def _install(game_dir: Optional[str]) -> Installation:
    if game_dir:
        install = inspect_install("u5laz", Path(game_dir))
        if install is None:
            raise InstallNotFoundError(
                f"No Ultima V: Lazarus at {game_dir}; give the Dungeon Siege folder "
                "or the Lazarus folder"
            )
        return install
    install = configured_install("u5laz")
    if install is None:
        raise InstallNotFoundError(
            "provide --game-dir, or run `titan setup` to set [u5laz.game] base"
        )
    return install


def _as_json(report: LazarusReport, user_data: Path) -> dict:
    return {
        "game_dir": str(report.root),
        "lazarus_dir": str(report.lazarus) if report.lazarus else None,
        "complete": report.complete,
        "engine_build": report.engine_build or None,
        "lazarus_release": report.release or None,
        "lazarus_version": report.version or None,
        "files": [
            {
                "key": item.key,
                "path": str(item.path) if item.path else None,
                "required": item.required,
                "status": item.status,
                "sha256": item.sha256 or None,
            }
            for item in report.files
        ],
        "user_data": {"path": str(user_data), "exists": user_data.is_dir()},
    }


def _print_report(report: LazarusReport, user_data: Path) -> None:
    typer.echo(f"Dungeon Siege: {report.root}")
    typer.echo(f"Lazarus:       {report.lazarus or 'not found'}")
    for title, ours in (("Dungeon Siege", False), ("Lazarus", True)):
        typer.echo(f"\n{title} files:")
        for item in report.files:
            if (item.key in LAZARUS_FILES) is ours:
                optional = "" if item.required else " (optional)"
                name = item.path.name if item.path else ""
                typer.echo(f"  {item.key:<16}{item.status:<14}{name}{optional}")
    typer.echo("")
    if report.engine_build:
        typer.echo(f"Engine:   build {report.engine_build}")
    else:
        typer.echo(
            f"Engine:   not the known {ENGINE_BUILD} build; patches made for that "
            "build must not be applied"
        )
    if report.release:
        typer.echo(f"Release:  Lazarus {report.release}, all files verified")
    else:
        version = f" (the map says version {report.version})" if report.version else ""
        typer.echo(f"Release:  not a verified Lazarus 1.20{version}")
    started = "" if user_data.is_dir() else " (not there: the game hasn't been started)"
    typer.echo(f"Settings: {user_data}{started}")
    typer.echo(f"Result:   {'complete' if report.complete else 'INCOMPLETE'}")


@u5laz_app.command("lazarus-check")
@meta(
    subject="setup",
    action="check",
    params={"output_format": "format"},
    results=("json", "text"),
)
def lazarus_check_cmd(
    game_dir: Annotated[
        Optional[str],
        typer.Option(
            "--game-dir",
            "-g",
            help="Dungeon Siege folder, or the Lazarus folder "
            "(default: the configured install)",
        ),
    ] = None,
    output_format: Annotated[
        TextOrJson,
        typer.Option("--format", help="Output format: text (default) or json"),
    ] = TextOrJson.text,
) -> None:
    """Check an Ultima V: Lazarus install and the Dungeon Siege under it.

    Hashes the Lazarus files, DungeonSiege.exe and Logic.dsres against the known
    releases. Only a missing or unreadable file makes the check fail; a file from
    another build is reported as unrecognized.
    """
    report = verify_install(_install(game_dir))
    user_data = user_data_folder()
    if output_format is TextOrJson.json:
        typer.echo(json.dumps(_as_json(report, user_data), indent=2))
    else:
        _print_report(report, user_data)
    if not report.complete:
        raise typer.Exit(EXIT_CODES["invalid-data"])


GameDir = Annotated[
    Optional[str],
    typer.Option(
        "--game-dir",
        "-g",
        help="Dungeon Siege folder, or the Lazarus folder "
        "(default: the configured install)",
    ),
]
Region = Annotated[
    Optional[str],
    typer.Option(
        "--region",
        "-r",
        help="One region, e.g. ow-20, or several joined ones: uw-4,uw-5 "
        "(see region-list)",
    ),
]
Layer = Annotated[
    Literal["overworld", "underworld"],
    typer.Option("--layer", help="Whole layer, when no --region is given"),
]
Objects = Annotated[
    bool,
    typer.Option(
        "--objects/--no-objects", help="Trees, furniture, signs and other scenery"
    ),
]


@u5laz_app.command("region-list")
@meta(
    subject="maps",
    action="view",
    params={"output_format": "format"},
    results=("json", "text"),
)
def region_list_cmd(
    game_dir: GameDir = None,
    output_format: Annotated[
        TextOrJson,
        typer.Option("--format", help="Output format: text (default) or json"),
    ] = TextOrJson.text,
) -> None:
    """List the regions of the Lazarus map, with their designers' titles."""
    from titan.u5laz.maps import LazarusMap

    with LazarusMap(_install(game_dir)) as lazarus:
        regions = lazarus.regions()
    if output_format is TextOrJson.json:
        typer.echo(json.dumps([vars(region) for region in regions], indent=2))
        return
    for region in regions:
        typer.echo(f"{region.name:<14} {region.layer:<11} {region.title}".rstrip())


@u5laz_app.command("map-render")
@meta(
    subject="maps",
    action="render",
    results=("image",),
    params={"output": "output-file"},
)
def map_render_cmd(
    region: Region = None,
    layer: Layer = "overworld",
    view: Annotated[
        Literal["top", "south"],
        typer.Option(
            "--view", help="Plan view from above, or from the south at an angle"
        ),
    ] = "top",
    resolution: Annotated[
        Optional[Resolution], typer.Option("--resolution", help=RESOLUTION_HELP)
    ] = None,
    objects: Objects = True,
    output: Annotated[
        Optional[str],
        typer.Option("-o", "--output", help="PNG to write" + DEFAULT_OUTPUT),
    ] = None,
    game_dir: GameDir = None,
) -> None:
    """Render the Lazarus overworld, Underworld or one region.

    North is up. People and monsters aren't drawn. Needs the optional trimesh,
    pyvista and vtk packages.
    """
    from titan.u5laz.maps import LazarusMap, render_map

    factor = resolution_factor(resolution, whole_map=not region)
    name = f"{_name(region, layer)}_{view}{size_tag(factor)}.png"
    target = export_output(output, "u5laz", "map-render", name)
    with LazarusMap(_install(game_dir)) as lazarus:
        _check_region(lazarus, region)
        scene, width, height = render_map(
            lazarus,
            target,
            region=region or "",
            layer=layer,
            view=view,
            factor=factor,
            objects=objects,
        )
    typer.echo(
        f"Drew {scene.nodes} terrain nodes and {scene.objects} objects, "
        f"{scene.triangles} triangles"
    )
    _notes(scene)
    typer.echo(f"Map: {target} ({width}x{height})")


@u5laz_app.command("map-export-glb")
@meta(
    subject="maps", action="export", results=("file",), params={"output": "output-file"}
)
def map_export_glb_cmd(
    region: Region = None,
    layer: Layer = "overworld",
    objects: Objects = True,
    output: Annotated[
        Optional[str],
        typer.Option("-o", "--output", help="GLB to write" + DEFAULT_OUTPUT),
    ] = None,
    game_dir: GameDir = None,
) -> None:
    """Export the map as a textured 3D scene (GLB), for Blender and other viewers.

    One unit is a metre, Y is up and north is -Z. A whole layer is a large file
    (the overworld is about 760 MB). Needs the optional trimesh package.
    """
    from titan.u5laz.maps import LazarusMap

    name = f"{_name(region, layer)}.glb"
    target = export_output(output, "u5laz", "map-export-glb", name)
    with LazarusMap(_install(game_dir)) as lazarus:
        _check_region(lazarus, region)
        scene = lazarus.export_glb(
            target, region=region or "", layer=layer, objects=objects
        )
    _notes(scene)
    typer.echo(
        f"Scene: {target} ({scene.nodes} terrain nodes, {scene.objects} objects, "
        f"{scene.triangles} triangles, {scene.materials} textures)"
    )


def _name(region: Optional[str], layer: str) -> str:
    """What to call the output: ``"overworld"``, ``"ow-20"``, ``"uw-4+uw-5"``."""
    from titan.u5laz.maps import region_names

    return "+".join(region_names(region)) if region else layer


def _check_region(lazarus: LazarusMap, region: Optional[str]) -> None:
    from titan.u5laz.maps import region_names

    if not region:
        return
    names = region_names(region)
    wrong = [name for name in names if name not in lazarus.map.region_names()]
    if wrong or not names:
        raise typer.BadParameter(
            f"no region {', '.join(wrong) or region!r}; "
            "`titan u5laz region-list` lists them",
            param_hint="--region",
        )


def _notes(scene: GlbExport) -> None:
    if scene.parts > 1:
        typer.echo(
            f"{scene.parts} areas that don't connect are placed side by side; "
            "the distances between them mean nothing"
        )
    if scene.skipped_objects:
        typer.echo(
            f"Left out {scene.skipped_objects} objects whose terrain or model is missing",
            err=True,
        )
    if scene.missing_textures:
        names = ", ".join(scene.missing_textures)
        typer.echo(f"Missing textures, drawn magenta: {names}", err=True)


add_archive_commands(u5laz_app, "u5laz")
add_picture_commands(u5laz_app, "u5laz")
add_sound_commands(u5laz_app, "u5laz")
add_placed_commands(u5laz_app, "u5laz")
add_text_commands(u5laz_app, "u5laz")
add_animation_commands(u5laz_app, "u5laz")
add_model_commands(u5laz_app, "u5laz")
