"""Ultima III: ``titan u3``, for the DOS version and for making maps of the NES one."""

from __future__ import annotations

__all__ = ["u3_app"]

import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Annotated, Literal, Optional

import typer

from titan.u3.u3_nes_map_create import create_u3_nes_map
from titan._config import DEFAULT_OUTPUT, export_output
from titan._meta import meta
from titan._resolution import RESOLUTIONS
from titan._cli_aliases import alias_group
from titan._cli_early import add_early_commands
from titan._cli_pictures import add_picture_commands
from titan.errors import TitanError, exit_code


u3_app = typer.Typer(
    cls=alias_group({"--output-root": "--output-dir"}),
    name="u3",
    help="Ultima III — maps, tiles, pictures and font (DOS), and maps of the NES version.",
    no_args_is_help=True,
    pretty_exceptions_enable=False,
)

add_early_commands(u3_app, "u3", graphics=("cga",))
add_picture_commands(u3_app, "u3")


def _is_interactive_terminal() -> bool:
    """Return whether asking a post-create question is safe."""
    return bool(sys.stdin.isatty())


def _render_created_map(args: SimpleNamespace) -> int:
    """Render a newly created native map through Titan's U7 renderer."""
    from titan.u7.cli.maps import cmd_map_render

    output = args.render_output or str(
        Path(args.output_root).resolve()
        / f"u3_{args.land}_map{args.map_num:02x}_classic.png"
    )
    return cmd_map_render(
        SimpleNamespace(
            game="si",
            static=args.static,
            map_root=args.output_root,
            superchunk=None,
            chunk_x0=0,
            chunk_y0=0,
            chunk_x1=191,
            chunk_y1=191,
            palette=args.palette,
            output=output,
            view="classic",
            gamedat=args.gamedat_root,
            grid=False,
            grid_size=1,
            exclude_flags=None,
            max_lift=None,
            map_num=args.map_num,
            highlight_rects=[],
            highlight_width=3,
            highlight_lift=0,
            highlight_fill_alpha=128,
            highlight_labels=True,
            resolution=RESOLUTIONS[args.resolution],
        )
    )


def cmd_map_create(args: SimpleNamespace) -> int:
    """Generate a land of U3, materialize native U7 data, then offer a render."""
    from titan.u7.install import resolve_u7_static_and_palette

    if args.render is True and (args.json_only or args.dry_run):
        print(
            "ERROR: --render requires native map creation; "
            "remove --json-only/--dry-run",
            file=sys.stderr,
        )
        return 1

    try:
        result = create_u3_nes_map(
            args.si_source_json,
            args.output_root,
            land=args.land,
            si_static=args.static or resolve_u7_static_and_palette("SI")[0],
            map_number=args.map_num,
            seed=args.seed,
            json_output=args.json_output,
            json_only=args.json_only,
            pretty_json=args.pretty,
            gamedat_root=args.gamedat_root,
            overwrite_map=args.overwrite_map,
            update_chunks=args.update_chunks,
            dry_run=args.dry_run,
        )
    except (OSError, TitanError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return exit_code(exc)

    if result.json_path is not None:
        print(f"Universal JSON: {result.json_path}")
    if result.json_only:
        print(
            f"Built the JSON of U3's {args.land.title()} at seed {result.seed}; "
            "native map creation skipped."
        )
        return 0

    native = result.native_map
    if native is None:
        print("ERROR: U3 map create produced no native-map result", file=sys.stderr)
        return 1
    action = "Would create" if native.dry_run else "Created"
    print(f"{action} native U7 map {native.map_number:02x}: {native.map_directory}")
    print(
        f"U7MAP: {native.u7map_bytes} bytes; "
        f"IFIX: {native.ifix_files} files / {native.fixed_objects} objects"
    )
    print(
        f"U7CHUNKS: {native.chunks_action}; "
        f"{native.definitions_written} definitions "
        f"({native.definitions_appended} appended)"
    )
    if native.dry_run:
        return 0

    render = args.render
    if render is None and _is_interactive_terminal():
        side = round(24704 * RESOLUTIONS[args.resolution])
        print(f"The picture would be about {side}x{side} pixels (see --resolution).")
        render = typer.confirm(
            "Would you also like to render it in classic isometric format?",
            default=False,
        )
    if not render:
        return 0
    args.map_num = result.map_number
    return _render_created_map(args)


@u3_app.command("map-create")
@meta(
    subject="maps",
    action="create",
    game="u3nes",
    results=("files", "image"),
    params={
        "palette": "palette",
        "si_source_json": "input-file",
        "output_root": "output-dir",
        "json_output": "output-file",
        "gamedat_root": "input-dir",
        "static": "install-dir",
        "render_output": "output-file",
    },
    option_groups={
        "render": ("render_output",),
        "output_root": ("overwrite_map", "update_chunks"),
        "json_output": ("json_only", "pretty"),
    },
    labels={
        "si_source_json": "Exported Serpent Isle map",
        "static": "Serpent Isle's STATIC folder",
        "map_num": "Map number",
    },
)
def map_create_cmd(
    si_source_json: Annotated[
        Optional[str],
        typer.Argument(
            help="A universal JSON export of Serpent Isle's map to take the terrain from "
            "(titan u7 map-export-json --game si); default: the game's own files"
        ),
    ] = None,
    output_root: Annotated[
        Optional[str],
        typer.Option(
            "-o",
            "--output-dir",
            help="PATCH-like root where mapNN and shared u7chunks are written"
            + DEFAULT_OUTPUT
            + ". There a map of the same number is replaced",
        ),
    ] = None,
    land: Annotated[
        Literal["sosaria", "ambrosia"],
        typer.Option("--land", help="Which of the game's two lands to make"),
    ] = "sosaria",
    map_num: Annotated[
        Optional[int],
        typer.Option(
            "--map-num",
            help="Number of the new Ultima VII map; 4 becomes map04 "
            "(default: 4 for Sosaria, 5 for Ambrosia)",
        ),
    ] = None,
    seed: Annotated[
        int,
        typer.Option(
            "--seed",
            help="Number the details of the terrain are made from: the same number "
            "always gives the same map",
        ),
    ] = 42,
    json_output: Annotated[
        Optional[str],
        typer.Option(
            "--json-output",
            help="Also write the new map as universal JSON to this file",
        ),
    ] = None,
    json_only: Annotated[
        bool,
        typer.Option(
            "--json-only",
            help="Write only that file, and no Ultima VII map files",
        ),
    ] = False,
    pretty: Annotated[
        bool,
        typer.Option(
            "--pretty/--compact", help="Indent that file's lines, or keep it small"
        ),
    ] = False,
    gamedat_root: Annotated[
        Optional[str],
        typer.Option(
            "--gamedat-root",
            help="GAMEDAT folder that gets an empty mapNN folder for the new map",
        ),
    ] = None,
    overwrite_map: Annotated[
        bool,
        typer.Option(
            "--overwrite-map",
            help="Replace the map of that number if --output-dir has one already",
        ),
    ] = False,
    update_chunks: Annotated[
        bool,
        typer.Option(
            "--update-chunks",
            help="Add the terrain that the u7chunks file in --output-dir lacks",
        ),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option(
            "--dry-run",
            help="Only check everything and say what would be written",
        ),
    ] = False,
    render: Annotated[
        Optional[bool],
        typer.Option(
            "--render/--no-render",
            help="Draw the new map too, or don't (default: ask in a terminal)",
        ),
    ] = None,
    resolution: Annotated[
        Literal["full", "75", "50", "25"],
        typer.Option(
            "--resolution", help="Size of the picture in percent of full size"
        ),
    ] = "25",
    static: Annotated[
        Optional[str],
        typer.Option(
            "--static",
            help="Serpent Isle's STATIC folder, for the terrain and the picture "
            "(default: the configured install)",
        ),
    ] = None,
    palette: Annotated[
        Optional[str],
        typer.Option(
            "-p",
            "--palette",
            help="PALETTES.FLX for the picture (default: Serpent Isle's)",
        ),
    ] = None,
    render_output: Annotated[
        Optional[str],
        typer.Option(
            "--render-output",
            help="File for the picture (default: beside mapNN)",
        ),
    ] = None,
) -> None:
    """Make an Ultima VII map of the NES version's Sosaria or Ambrosia, from Serpent Isle's terrain."""
    own_folder = not output_root
    output_root = export_output(output_root, "u3", "map-create")
    raise SystemExit(
        cmd_map_create(
            SimpleNamespace(
                si_source_json=si_source_json,
                output_root=output_root,
                land=land,
                map_num=map_num,
                seed=seed,
                json_output=json_output,
                json_only=json_only,
                pretty=pretty,
                gamedat_root=gamedat_root,
                overwrite_map=overwrite_map or own_folder,
                update_chunks=update_chunks or own_folder,
                dry_run=dry_run,
                render=render,
                resolution=resolution,
                static=static,
                palette=palette,
                render_output=render_output,
            )
        )
    )
