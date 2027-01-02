"""
TITAN command-line interface.

Root commands (game-agnostic):
    flex-info, flex-list, flex-extract, flex-create, flex-update,
    music-export, music-batch, setup, config.

Sub-apps:
    akalabeth — Akalabeth commands (DOS: maps, pictures, monsters, texts, saves)
    u1  — Ultima I commands (DOS: maps, tiles, pictures)
    u2  — Ultima II commands (DOS: maps, tiles, pictures)
    u3  — Ultima III commands (DOS: maps, tiles, pictures; NES: map conversion)
    u4  — Ultima IV commands (DOS: maps, tiles, pictures)
    u5  — Ultima V commands (DOS: maps, tiles, pictures)
    u5laz — Ultima V: Lazarus commands (install check, maps, models, texts)
    uw1 — Ultima Underworld I commands (texture archives)
    uw2 — Ultima Underworld II commands (palette, GR shapes, object metadata)
    u8  — Ultima 8: Pagan commands (shape, map, sound, save, etc.)
    u7  — Ultima 7: The Black Gate / Serpent Isle commands
    u6  — Ultima 6: The False Prophet commands (tile, map, library, data)
    u9  — Ultima 9: Ascension commands (FLX archive, sound, model data)
    uo  — Ultima Online Classic Client commands (2D asset/data export)

Old root-level U8 commands (e.g. ``titan shape-export``) are still
accepted as hidden deprecated aliases that forward to ``titan u8 …``.

Entry point (pyproject.toml)::

    [project.scripts]
    titan = "titan.cli:main"
"""

from __future__ import annotations

__all__ = ["app", "main"]

import os
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Annotated, Literal, Optional, Sequence

import typer

from titan._cli_aliases import root_group
from titan._results import record_output
from titan._version import TITAN_VERSION
from titan import _wizard_ui as ui
from titan._config import (
    DATA_ENV,
    config_search_paths,
    data_dir,
    find_config,
    load_config,
    resolve_config_path,
)
from titan.flex import (
    FlexArchive,
    FLEX_HEADER_SIZE,
    get_extension_for_flex,
)
from titan.music import XMIDIConverter
from titan._meta import Installation, meta
from titan.errors import exit_code


# ============================================================================
# Typer App
# ============================================================================

app = typer.Typer(
    cls=root_group({"--output": "--output-dir"}),
    name="titan",
    help=(
        "TITAN \u2013 Tool for Interpreting and Transforming Archival Nodes.\n"
        "Work with Ultima file formats (Akalabeth, U1 to U9, UW1, UW2, SE, MD, U3 NES, UO)."
    ),
    no_args_is_help=True,
    rich_markup_mode=None,
    pretty_exceptions_enable=False,
)


def _version_callback(value: bool) -> None:
    if value:
        from titan._version import is_dev_build, is_newer, latest_release

        dev = is_dev_build()
        print(f"TITAN v{TITAN_VERSION}" + (" (development build)" if dev else ""))
        latest = latest_release()
        if is_newer(latest):
            if dev:
                print(f"Newer release on PyPI: {latest}")
            else:
                print(
                    f"A newer release is available: {latest}. "
                    "Update with: pip install -U titan-ultima"
                )
        raise typer.Exit()


@app.callback()
def _global_options(
    ctx: typer.Context,
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            callback=_version_callback,
            is_eager=True,
            help="Print version and exit.",
        ),
    ] = False,
    config: Annotated[
        Optional[str],
        typer.Option("--config", "-c", help="Path to titan.toml config file."),
    ] = None,
) -> None:
    """TITAN \u2013 Tool for Interpreting and Transforming Archival Nodes."""
    import titan._config as _config_mod

    _config_mod.explicit_config_path = config
    _config_mod.load_config(config)
    if config is None and ctx.invoked_subcommand not in (None, "config", "setup"):
        from titan._config_health import shadowing_config

        shadow = shadowing_config()
        if shadow is not None:
            print(
                f"titan: reading {shadow}, not your main config; "
                "`titan config` says why and `titan config --fix` sets it aside.",
                file=sys.stderr,
            )


# ============================================================================
# CLI COMMANDS — FLEX
# ============================================================================


def cmd_flex_info(args: SimpleNamespace) -> int:
    """Show detailed information about a Flex archive."""
    filepath = args.file
    if not os.path.isfile(filepath):
        raise FileNotFoundError(f"File not found: {filepath}")

    if not FlexArchive.is_flex(filepath):
        print(f"ERROR: Not a valid Flex archive: {filepath}", file=sys.stderr)
        return 1

    archive = FlexArchive.from_file(filepath)
    print(archive.summary())
    print()

    # Show raw header bytes for inspection
    with open(filepath, "rb") as f:
        raw_header = f.read(FLEX_HEADER_SIZE)

    print("Raw header (first 128 bytes):")
    for row_start in range(0, FLEX_HEADER_SIZE, 16):
        row = raw_header[row_start : row_start + 16]
        hex_part = " ".join(f"{b:02X}" for b in row)
        ascii_part = "".join(chr(b) if 32 <= b < 127 else "." for b in row)
        print(f"  {row_start:04X}: {hex_part:<48s}  {ascii_part}")

    return 0


def cmd_flex_list(args: SimpleNamespace) -> int:
    """List contents of a Flex archive."""
    filepath = args.file
    if not os.path.isfile(filepath):
        raise FileNotFoundError(f"File not found: {filepath}")

    if not FlexArchive.is_flex(filepath):
        print(f"ERROR: Not a valid Flex archive: {filepath}", file=sys.stderr)
        return 1

    archive = FlexArchive.from_file(filepath)
    print(archive.summary())
    print()
    print(archive.record_table())
    return 0


def cmd_flex_extract(args: SimpleNamespace) -> int:
    """Extract all objects from a Flex archive into a directory."""
    filepath = args.file
    outdir = args.output

    if not os.path.isfile(filepath):
        raise FileNotFoundError(f"File not found: {filepath}")

    if not FlexArchive.is_flex(filepath):
        print(f"ERROR: Not a valid Flex archive: {filepath}", file=sys.stderr)
        return 1

    archive = FlexArchive.from_file(filepath)

    # Determine output directory
    if outdir is None:
        from titan._config import get_config
        from titan.u8.install import u8_working_dir_for_archive

        working = u8_working_dir_for_archive(filepath, get_config())
        if working is not None:
            # U8SHAPES.FLX / GLOB.FLX feed the map commands: extract where they read.
            outdir = str(working)
            print(f"Extracting to titan's working folder: {outdir}")
        else:
            # Default: create a subfolder named after the flex file (minus extension)
            outdir = os.path.join(".", Path(filepath).stem)

    os.makedirs(outdir, exist_ok=True)

    flex_name = os.path.basename(filepath)
    extracted = 0
    skipped = 0

    for i, record in enumerate(archive.records):
        if not record:
            skipped += 1
            continue

        ext = get_extension_for_flex(flex_name, record)
        name = archive.get_record_name(i)
        safe = FlexArchive._safe_filename(name) if name else ""

        if safe:
            stem = f"{i:04d}_{safe}"
        else:
            stem = f"{i:04d}"

        out_path = os.path.join(outdir, f"{stem}{ext}")
        with open(out_path, "wb") as f:
            f.write(record)

        # Write companion metadata file
        archive._write_record_metadata(outdir, stem, i, name, record, flex_name)

        extracted += 1

    outdir_display = outdir.rstrip("/\\") + "/"
    record_output(outdir)
    print(f"Extracted {extracted} records from {flex_name} -> {outdir_display}")
    if skipped > 0:
        print(f"  ({skipped} empty records skipped)")
    named_count = sum(1 for n in archive.record_names if n)
    if named_count > 0:
        print(f"  ({named_count} records have names from embedded name table)")

    # Write a manifest file for reconstruction
    manifest_path = os.path.join(outdir, "_manifest.txt")
    archive.write_manifest(manifest_path, filepath)

    print(f"  Manifest written: {manifest_path}")
    return 0


def cmd_flex_create(args: SimpleNamespace) -> int:
    """Create a Flex archive from files in a directory."""
    source_dir = args.directory
    output_file = args.output
    comment = args.comment

    if not os.path.isdir(source_dir):
        raise FileNotFoundError(f"Directory not found: {source_dir}")

    # Check if a manifest exists for guided reconstruction
    manifest_path = os.path.join(source_dir, "_manifest.txt")
    if os.path.isfile(manifest_path):
        archive = _create_from_manifest(source_dir, manifest_path, comment)
    else:
        archive = FlexArchive.from_directory(source_dir, comment)

    requested_format = getattr(args, "archive_format", None)
    if requested_format is None and not os.path.isfile(manifest_path):
        requested_format = (
            "u7" if output_file and Path(output_file).suffix.lower() == ".vga" else "u8"
        )
    if requested_format and requested_format != archive.archive_format:
        archive.archive_format = requested_format
        archive._source_header = None
        archive.unknown_field = 0xCC if requested_format == "u7" else 1

    if output_file is None:
        # Default output name: directory name + .flx
        output_file = Path(source_dir).stem + ".flx"

    metadata = []
    if archive.archive_format == "u7":
        from titan.u7.shape_animation_flag import (
            prepare_u7_flex_animation_import,
            write_u7_animation_payloads,
        )
        from titan.u7.shape_animation_ui import ask_record_animation

        input_paths = {}
        for path in Path(source_dir).iterdir():
            if not path.is_file() or path.name.endswith(
                (".meta.txt", ".animation.json")
            ):
                continue
            prefix = path.stem.split("_", 1)[0]
            if prefix.isdecimal():
                input_paths[int(prefix)] = path
        try:
            metadata = prepare_u7_flex_animation_import(
                dict(enumerate(archive.records)),
                Path(output_file),
                sources=(Path(source_dir),),
                input_paths=input_paths,
                animated=getattr(args, "animated", None),
                choose=ask_record_animation,
            )
        except (ui.PromptCancelled, KeyboardInterrupt):
            return ui.cancelled()
    archive.save(output_file)
    if metadata:
        write_u7_animation_payloads(metadata)
    return 0


def _create_from_manifest(
    source_dir: str, manifest_path: str, comment_override: str = ""
) -> FlexArchive:
    """Reconstruct a Flex archive guided by a _manifest.txt file."""
    archive = FlexArchive()

    original_comment = ""
    unknown_field = 1
    format_recorded = False
    entries: list[tuple[int, int, str]] = []  # (index, size, filename)

    with open(manifest_path, "r") as mf:
        for line in mf:
            line = line.strip()
            if line.startswith("# Comment:"):
                original_comment = line[len("# Comment:") :].strip()
            elif line.startswith("# Unknown field:"):
                try:
                    unknown_field = int(line.split(":")[-1].strip(), 0)
                except ValueError:
                    pass
            elif line.startswith("# Format:"):
                format_recorded = True
                archive_format = line.split(":", 1)[1].strip()
                if archive_format not in {"u7", "u8"}:
                    raise ValueError(
                        f"Unsupported Flex manifest format: {archive_format}"
                    )
                archive.archive_format = "u7" if archive_format == "u7" else "u8"
            elif line.startswith("# Header:"):
                format_recorded = True
                header = bytes.fromhex(line.split(":", 1)[1].strip())
                if len(header) != FLEX_HEADER_SIZE or not FlexArchive._validate_header(
                    header
                ):
                    raise ValueError("Invalid Flex manifest header")
                archive._source_header = header
                archive.archive_format = (
                    "u7"
                    if int.from_bytes(header[0x50:0x54], "little") == 0xFFFF1A00
                    else "u8"
                )
            elif line.startswith("# Source:"):
                # Legacy manifests lacked a format field. VGA is a U7 archive;
                # new manifests also identify ambiguous .FLX inputs explicitly.
                if Path(line.split(":", 1)[1].strip()).suffix.lower() == ".vga":
                    archive.archive_format = "u7"
            elif line.startswith("#") or not line:
                continue
            else:
                parts = line.split("|")
                if len(parts) >= 3:
                    idx = int(parts[0])
                    size = int(parts[1])
                    fname = parts[2].strip()
                    entries.append((idx, size, fname))

    if not format_recorded and (
        unknown_field == 0xCC or (unknown_field & 0xFFFFFF00) == 0xCC00
    ):
        archive.archive_format = "u7"

    archive.comment = comment_override or (
        FlexArchive._decode_comment(archive._source_header)
        if archive._source_header is not None
        else original_comment or f"Rebuilt by TITAN v{TITAN_VERSION}"
    )
    archive.unknown_field = unknown_field

    if not entries:
        return archive

    max_index = max(e[0] for e in entries)
    archive.records = [b""] * (max_index + 1)

    for idx, expected_size, fname in entries:
        if not fname:
            continue  # Empty record
        fpath = os.path.join(source_dir, fname)
        if not os.path.isfile(fpath):
            print(f"  WARNING: Missing file for record {idx}: {fpath}", file=sys.stderr)
            continue
        data = Path(fpath).read_bytes()
        if len(data) != expected_size:
            print(
                f"  WARNING: Record {idx} size mismatch "
                f"(expected {expected_size}, got {len(data)})",
                file=sys.stderr,
            )
        archive.records[idx] = data

    return archive


def cmd_flex_update(args: SimpleNamespace) -> int:
    """Replace a single record inside a Flex archive."""
    flex_path = args.file
    if not os.path.isfile(flex_path):
        raise FileNotFoundError(f"File not found: {flex_path}")

    data_path = args.data
    if not os.path.isfile(data_path):
        raise FileNotFoundError(f"Replacement data file not found: {data_path}")

    index = args.index
    if index < 0:
        print(f"ERROR: Invalid index: {index}", file=sys.stderr)
        return 1

    try:
        archive = FlexArchive.from_file(flex_path, strict=True)
    except (OSError, ValueError) as error:
        print(f"ERROR: Cannot update Flex archive: {error}", file=sys.stderr)
        return exit_code(error)

    if index >= len(archive.records):
        print(
            f"ERROR: Index {index} out of range "
            f"(archive has {len(archive.records)} records)",
            file=sys.stderr,
        )
        return 1

    old_size = len(archive.records[index]) if archive.records[index] else 0
    new_data = Path(data_path).read_bytes()
    archive.records[index] = new_data

    output_path = args.output or flex_path
    metadata = []
    if archive.archive_format == "u7":
        from titan.u7.shape_animation_flag import (
            prepare_u7_flex_animation_import,
            write_u7_animation_payloads,
        )
        from titan.u7.shape_animation_ui import ask_record_animation

        try:
            metadata = prepare_u7_flex_animation_import(
                {index: new_data},
                Path(output_path),
                sources=(Path(flex_path),),
                input_paths={index: Path(data_path)},
                animated=getattr(args, "animated", None),
                choose=ask_record_animation,
            )
        except (ui.PromptCancelled, KeyboardInterrupt):
            return ui.cancelled()
    archive.save(output_path)
    if metadata:
        write_u7_animation_payloads(metadata)

    print(
        f"Flex updated: record {index} replaced "
        f"({old_size:,} -> {len(new_data):,} bytes) -> {output_path}"
    )
    return 0


# ============================================================================
# CLI COMMANDS — MUSIC (XMIDI)
# ============================================================================


def cmd_music_export(args: SimpleNamespace) -> int:
    """Convert a single XMIDI file to standard MIDI."""
    filepath = args.file
    if not os.path.isfile(filepath):
        raise FileNotFoundError(f"File not found: {filepath}")

    with open(filepath, "rb") as f:
        data = f.read()

    midi_data = XMIDIConverter.convert(data)
    if midi_data is None:
        print(f"ERROR: Failed to convert XMIDI: {filepath}", file=sys.stderr)
        return 1

    outdir = args.output or "."
    os.makedirs(outdir, exist_ok=True)

    base = Path(filepath).stem
    out_path = os.path.join(outdir, f"{base}.mid")
    with open(out_path, "wb") as f:
        f.write(midi_data)

    print(f"Converted: {out_path}  ({len(data)} -> {len(midi_data)} bytes)")
    return 0


def cmd_music_batch(args: SimpleNamespace) -> int:
    """Batch-convert all XMIDI .xmi files in a directory to standard MIDI."""
    srcdir = args.directory
    if not os.path.isdir(srcdir):
        raise FileNotFoundError(f"Directory not found: {srcdir}")

    outdir = args.output or os.path.join(srcdir, "midi")
    os.makedirs(outdir, exist_ok=True)

    xmi_files = sorted(f for f in os.listdir(srcdir) if f.lower().endswith(".xmi"))
    if not xmi_files:
        print(f"No .xmi files found in {srcdir}")
        return 0

    converted = 0
    failed = 0

    for xmi_file in xmi_files:
        xmi_path = os.path.join(srcdir, xmi_file)
        try:
            with open(xmi_path, "rb") as f:
                data = f.read()

            midi_data = XMIDIConverter.convert(data)
            if midi_data is None:
                print(f"  SKIP: {xmi_file} (conversion failed)")
                failed += 1
                continue

            base = Path(xmi_file).stem
            out_path = os.path.join(outdir, f"{base}.mid")
            with open(out_path, "wb") as f:
                f.write(midi_data)
            converted += 1
        except Exception as e:
            print(f"  WARNING: Failed {xmi_file}: {e}", file=sys.stderr)
            failed += 1

        outdir_display = outdir.rstrip("/\\") + "/"
        print(
            f"Batch convert complete: {converted} MIDIs created, "
            f"{failed} skipped -> {outdir_display}"
        )
    return 0


# ============================================================================
# CONFIG COMMANDS — setup wizard + inspector
# ============================================================================


def _file_has_legacy_u8_tables(path: Path) -> bool:
    """Whether the TOML file at *path* still has top-level ``[game]``/``[paths]``."""
    from titan._config import has_legacy_u8_tables

    try:
        import tomllib
    except ImportError:  # Python 3.10
        import tomli as tomllib  # type: ignore[no-redef]
    try:
        return has_legacy_u8_tables(tomllib.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return False


def cmd_config(args: SimpleNamespace) -> int:
    """Show the active titan.toml configuration (or open it for editing)."""
    import titan._config as _config_mod

    explicit = getattr(args, "config", None) or _config_mod.explicit_config_path
    path = Path(explicit).expanduser() if explicit else find_config()

    if getattr(args, "fix", False):
        return _fix_config(explicit)

    if getattr(args, "edit", False):
        if path is None:
            print("No titan.toml found. Run `titan setup` to create one.")
            return 1
        editor = (
            os.getenv("VISUAL")
            or os.getenv("EDITOR")
            or ("notepad" if sys.platform == "win32" else "nano")
        )
        os.system(f'{editor} "{path}"')
        return 0

    if path is None or not path.exists():
        if explicit:
            raise FileNotFoundError(f"Config file not found: {explicit}")
        print("No titan.toml found.")
        print("  Locations checked:")
        for candidate in config_search_paths():
            print(f"    {candidate}")
        print("\nRun `titan setup` to create one.")
        return 0

    config = load_config(str(path))

    def _print_kv_section(
        title: str,
        section: dict,
        check_exists: bool = False,
        base: Optional[str] = None,
        u7_resources: bool = False,
        u9_resources: bool = False,
        kinds: Optional[str] = None,
    ) -> None:
        if not section:
            return
        from titan._meta import path_kind

        print()
        print(title)
        for k, v in section.items():
            if check_exists:
                from titan.u7.install import existing_path

                value_path = resolve_config_path(v, base)
                if value_path is not None:
                    value_path = existing_path(value_path)
                exists = value_path.exists() if value_path is not None else False
                flag = "OK" if exists else "NOT FOUND"
                if (
                    u7_resources
                    and value_path is not None
                    and k in {"shapes", "palette", "text"}
                ):
                    from titan.u7.install import check_resource

                    flag = check_resource(k, value_path)
                if u9_resources and value_path is not None:
                    from titan.u9.install import U9_RESOURCE_NAMES, check_u9_resource

                    if k in U9_RESOURCE_NAMES:
                        flag = check_u9_resource(k, value_path)
                if not exists and kinds and path_kind(kinds, k) == "working-dir":
                    flag = "not extracted yet"
                resolved = f" -> {value_path.absolute()}" if value_path else ""
                print(f"  {k:<12} = {v!r}  [{flag}]{resolved}")
            else:
                print(f"  {k:<12} = {v!r}")

    print(f"Active config: {path.absolute()}")
    print(f"Data folder:   {data_dir()}  (working data; {DATA_ENV} moves it)")
    if _file_has_legacy_u8_tables(path):
        print(
            "Note: top-level [game]/[paths] are titan's old U8-only layout and are read"
            " as [u8]; `titan setup` moves them under [u8] (keeping a .bak)."
        )

    u8 = config.get("u8", {})
    uw1 = config.get("uw1", {})
    uw2 = config.get("uw2", {})
    u7bg = config.get("u7bg", {})
    u7si = config.get("u7si", {})
    uo = config.get("uo", {})
    early_ids = ("akalabeth", *(f"u{number}" for number in range(1, 6)))
    early = {game_id: config.get(game_id, {}) for game_id in early_ids}
    u5laz = config.get("u5laz", {})
    u9 = config.get("u9", {})
    se = config.get("se", {})
    md = config.get("md", {})
    u6 = config.get("u6", {})
    exult = config.get("exult", {})
    if any(
        (*early.values(), u5laz, u8, uw1, uw2, u7bg, u7si, uo, u9, se, md, u6, exult)
    ):
        _print_kv_section("[u8.game]", u8.get("game", {}))
        _print_kv_section(
            "[u8.paths]",
            u8.get("paths", {}),
            check_exists=True,
            kinds="u8",
        )
        for game_id, section in early.items():
            _print_kv_section(
                f"[{game_id}.game]", section.get("game", {}), check_exists=True
            )
        _print_kv_section("[u5laz.game]", u5laz.get("game", {}), check_exists=True)
        _print_kv_section(
            "[u5laz.paths]",
            u5laz.get("paths", {}),
            check_exists=True,
            base=u5laz.get("game", {}).get("base"),
            kinds="u5laz",
        )
        _print_kv_section("[uw1.game]", uw1.get("game", {}), check_exists=True)
        _print_kv_section("[uw2.game]", uw2.get("game", {}), check_exists=True)
        _print_kv_section("[u6.game]", u6.get("game", {}), check_exists=True)
        _print_kv_section(
            "[u6.paths]",
            u6.get("paths", {}),
            check_exists=True,
            base=u6.get("game", {}).get("base"),
            kinds="u6",
        )
        _print_kv_section("[se.game]", se.get("game", {}), check_exists=True)
        _print_kv_section(
            "[se.paths]",
            se.get("paths", {}),
            check_exists=True,
            base=se.get("game", {}).get("base"),
            kinds="se",
        )
        _print_kv_section("[md.game]", md.get("game", {}), check_exists=True)
        _print_kv_section(
            "[md.paths]",
            md.get("paths", {}),
            check_exists=True,
            base=md.get("game", {}).get("base"),
            kinds="md",
        )
        _print_kv_section("[u9.game]", u9.get("game", {}), check_exists=True)
        _print_kv_section(
            "[u9.paths]",
            u9.get("paths", {}),
            check_exists=True,
            base=u9.get("game", {}).get("base"),
            kinds="u9",
            u9_resources=True,
        )
        _print_kv_section("[u7bg.game]", u7bg.get("game", {}))
        bg_base = u7bg.get("game", {}).get("base")
        _print_kv_section(
            "[u7bg.paths]",
            u7bg.get("paths", {}),
            check_exists=True,
            base=bg_base,
            u7_resources=True,
            kinds="u7bg",
        )
        for mod_name, mod in u7bg.get("mods", {}).items():
            _print_kv_section(
                f'[u7bg.mods."{mod_name}".paths]',
                mod.get("paths", {}),
                check_exists=True,
                base=bg_base,
                kinds="u7bg",
            )
        _print_kv_section("[u7si.game]", u7si.get("game", {}))
        si_base = u7si.get("game", {}).get("base")
        _print_kv_section(
            "[u7si.paths]",
            u7si.get("paths", {}),
            check_exists=True,
            base=si_base,
            u7_resources=True,
            kinds="u7si",
        )
        for mod_name, mod in u7si.get("mods", {}).items():
            _print_kv_section(
                f'[u7si.mods."{mod_name}".paths]',
                mod.get("paths", {}),
                check_exists=True,
                base=si_base,
                kinds="u7si",
            )
        uo_path_keys = {"base", "path", "output"}
        uo_sections = [("[uo.game]", uo.get("game", {}))] + [
            (f"[uo.installs.{name}]", entry)
            for name, entry in uo.get("installs", {}).items()
            if isinstance(entry, dict)
        ]
        for title, section in uo_sections:
            _print_kv_section(
                title,
                {k: v for k, v in section.items() if k in uo_path_keys},
                check_exists=True,
            )
            settings = {k: v for k, v in section.items() if k not in uo_path_keys}
            if settings:
                if not any(k in uo_path_keys for k in section):
                    print()
                    print(title)
                for key, value in settings.items():
                    print(f"  {key:<12} = {value!r}")
        _print_kv_section("[exult.paths]", exult.get("paths", {}), check_exists=True)
    else:
        print("No game settings in this file; `titan setup` finds your installs.")
    _print_config_issues(explicit)  # last, where a terminal leaves them in view
    return 0


def _setup_default(previous: object, holds_game: bool, detected: Optional[Path]) -> str:
    """The folder setup offers for a game: the configured one (*previous*), unless the
    game isn't there and titan found it somewhere else. Empty when there is neither."""
    if previous and (holds_game or detected is None):
        return str(previous)
    return str(detected or "")


def _configured_folder(game_id: str, config: dict) -> Optional[str]:
    """The folder *config* names for a game; for UO the client in use, which may be a
    named one."""
    from titan._meta import get_game
    from titan.errors import InstallNotFoundError

    if game_id == "uo":
        from titan.uo.installs import default_client

        try:
            return default_client(config)
        except InstallNotFoundError:  # the name isn't configured
            pass
    section = get_game(game_id).config_section  # type: ignore[union-attr]
    return config.get(section, {}).get("game", {}).get("base")


def _setup_detect_install(
    game_id: str,
    label: str,
    prompt: str,
    existing_config: dict,
    setup_updates: dict,
    *,
    rejected: str,
):
    """Find, report and prompt for one game's install through the install protocol.

    Returns the chosen valid :class:`~titan._meta.Installation`, or ``None``.
    A chosen root that differs from the configured base becomes a base
    correction in *setup_updates*.
    """
    from titan._meta import find_installs, inspect_install

    print(f"\nSearching for {label} installations...")
    found = find_installs(game_id, existing_config)
    for install in found:
        where = f" ({install.source.label})" if install.source else ""
        if install.valid:
            print(f"  Found {label}{where}: {install.root}")
            continue
        print(f"  Incomplete or damaged {label} installation: {install.root}")
        for key, status in install.problems.items():
            print(f"    {install.resources.get(key, key)} [{status}]")
    previous = _configured_folder(game_id, existing_config)
    detected = next((item for item in found if item.valid), None)
    folder = Path(str(previous or "")).expanduser()
    default = _setup_default(
        previous,
        bool(previous) and inspect_install(game_id, folder) is not None,
        detected.root if detected else None,
    )
    value = (
        ui.path(f"{prompt} [{default or 'optional'}]: ", default).strip().strip('"')
    ) or default
    return _setup_select_install(
        game_id, value, existing_config, setup_updates, rejected=rejected, known=found
    )


def _setup_select_install(
    game_id: str,
    value: str,
    existing_config: dict,
    setup_updates: dict,
    *,
    rejected: str,
    known: Sequence[Installation] = (),
):
    """The valid install at *value* (or ``None``), recording a base correction.

    *known* installs count too: a Lazarus folder configured by hand can't be
    found again from its Dungeon Siege folder alone.
    """
    from titan._meta import discover_installs, get_game
    from titan._setup_config import base_correction

    if not value:
        return None
    section = get_game(game_id).config_section  # type: ignore[union-attr]
    root = Path(value).expanduser().absolute()
    found = [*discover_installs(game_id, root), *(i for i in known if i.root == root)]
    selected = next((item for item in found if item.valid), None)
    if selected is None:
        print(f"  {rejected}; existing settings kept.")
        return None
    update, messages = base_correction(selected, existing_config)
    for message in messages:
        print(message)
    if update:
        setup_updates[section] = update
    return selected


def cmd_setup(args: SimpleNamespace) -> int:
    """Interactive first-time setup wizard \u2014 creates titan.toml."""
    import titan._config as _config_mod
    from titan.u7.install import (
        U7Installation,
        discover_u7_mod_sources,
        detect_game,
        exult_profile_dir,
        find_exult_flx,
        holds_other_game,
        inspect_install,
        install_roots,
        preferred_u7_gamedat,
        relative_install_paths,
        select_u7_install,
        u7_base_correction,
        u7_install_candidates,
        u7_manual_setup_lines,
        u7_setup_lines,
    )
    from titan.u8.install import (
        U8_GAME_SAVE_DIR,
        discover_u8_installs,
        find_u8_engine_save,
        prune_stale_u8_save_default,
        u8_detected_paths,
        u8_install_candidates,
        u8_setup_lines,
    )
    from titan._meta import find_installs, install_config
    from titan._setup_config import base_correction, follow_moved_bases, section_lines
    from titan.md.install import inspect_martian_install, martian_installation

    explicit = getattr(args, "config", None) or _config_mod.explicit_config_path
    toml_path = Path(explicit).expanduser() if explicit else Path.cwd() / "titan.toml"
    existing_config = load_config(str(toml_path)) if toml_path.is_file() else {}
    from titan.u8.install import u8_section

    existing_u8_game = u8_section(existing_config).get("game", {})
    print("TITAN Setup Wizard")
    print("=" * 55)
    print(
        "This will create titan.toml for Akalabeth, Ultima 1 to 9, Savage Empire, Martian Dreams,\n"
        "Ultima Underworld I and II, Ultima V: Lazarus, and UO installs.\n"
    )
    if toml_path.exists():
        print(f"Existing config: {toml_path}")
        print("Setup keeps custom settings and adds missing entries.")
        print("Verified U7 base corrections will be shown before saving.\n")

    # -- Auto-detect standard install locations --------------------
    candidates = u8_install_candidates(existing_config)
    # Existing settings and Exult support nonstandard U7 install locations too.
    u7_candidates, exult_hints, exult_statics = u7_install_candidates(existing_config)

    detected_base: Optional[Path] = None
    detected_lang = "ENGLISH"

    print("Searching for Ultima 8 installation...")
    detected_u8 = discover_u8_installs(candidates)

    if detected_u8:
        detected_base, detected_lang = detected_u8[0]
        for found_base, lang_name in detected_u8:
            print(f"  Found: {found_base}  (language: {lang_name})")

    if not detected_base:
        print("  No standard installation found.")

    def _u8_language(folder: str) -> Optional[str]:
        """The language folder of the U8 install in *folder* ("" for a flat one)."""
        installs = discover_u8_installs([Path(folder).expanduser()]) if folder else []
        return installs[0][1] if installs else None

    previous_u8_base = existing_u8_game.get("base")
    default_base = _setup_default(
        previous_u8_base,
        _u8_language(previous_u8_base or "") is not None,
        detected_base,
    )
    base = (
        ui.path(f"\nGame base path [{default_base or 'optional'}]: ", default_base)
        .strip()
        .strip('"')
    ) or default_base

    lang = ""
    if base:
        default_lang = _u8_language(base) or ""
        if base == previous_u8_base or not previous_u8_base:
            default_lang = existing_u8_game.get("language", default_lang)
        lang_prompt = (
            f"Language folder (ENGLISH/FRENCH/GERMAN) "
            f"[{default_lang or 'leave empty for flat mode'}]: "
        )
        # Empty keeps what was detected; it means flat mode only if nothing was.
        lang = ui.text(lang_prompt, default_lang).strip() or default_lang

    # -- U7 install detection (BG + SI) ---------------------------
    detected_u7bg: Optional[Path] = None
    detected_u7si: Optional[Path] = None
    inspected_u7: dict[Path, U7Installation] = {}
    print("\nSearching for Ultima 7 installations...")
    for u7_base in u7_candidates:
        discovered_roots = install_roots(u7_base)
        if u7_base.absolute() in exult_statics and not discovered_roots:
            discovered_roots = [u7_base]
        for root in discovered_roots:
            root = root.absolute()
            if root in inspected_u7:
                continue
            static = exult_statics.get(root)
            # The files decide; what the config or Exult says is only a hint.
            installation = inspect_install(
                root, detect_game(root, exult_hints.get(root), static), static=static
            )
            inspected_u7[root] = installation
            label = "Serpent Isle" if installation.game == "SI" else "Black Gate"
            if not installation.valid:
                print(f"  Incomplete or damaged {label} installation: {root}")
                for key, status in installation.checks.items():
                    if status != "OK":
                        print(f"    {installation.paths[key]} [{status}]")
                continue
            if installation.game == "SI" and detected_u7si is None:
                detected_u7si = root
                print(f"  Verified Serpent Isle: {root}")
            elif installation.game == "BG" and detected_u7bg is None:
                detected_u7bg = root
                print(f"  Verified Black Gate:   {root}")

    u7_names = {"BG": "Black Gate", "SI": "Serpent Isle"}

    def _u7_select(value: str, game: str) -> Optional[U7Installation]:
        selected = select_u7_install(value, game, exult_hints, exult_statics)
        if value and selected is None:
            other = u7_names["SI" if game == "BG" else "BG"]
            print(f"  Not a {u7_names[game]} folder, it holds {other}: {value}")
        return selected

    def _u7_default(section_key: str, game: str, detected: Optional[Path]) -> str:
        previous = existing_config.get(section_key, {}).get("game", {}).get("base")
        # Keep custom selections; normalize nested roots after the user's prompt.
        if previous and _u7_select(str(previous), game) is None:
            previous = None  # recorded by an older setup that mixed up the games
        folder = Path(str(previous or "")).expanduser().absolute()
        holds_game = folder in exult_statics or bool(install_roots(folder))
        return _setup_default(previous, bool(previous) and holds_game, detected)

    bg_default = _u7_default("u7bg", "BG", detected_u7bg)
    si_default = _u7_default("u7si", "SI", detected_u7si)

    u7bg_input = ui.path(
        f"Ultima VII Black Gate base [{bg_default or 'optional'}]: ", bg_default
    ).strip()
    u7si_input = ui.path(
        f"Ultima VII Serpent Isle base [{si_default or 'optional'}]: ", si_default
    ).strip()

    u7bg_base = (u7bg_input or bg_default).replace("\\", "/")
    u7si_base = (u7si_input or si_default).replace("\\", "/")

    selected_bg = _u7_select(u7bg_base, "BG")
    selected_si = _u7_select(u7si_base, "SI")
    u7bg_base = selected_bg.root.as_posix() if selected_bg else ""
    u7si_base = selected_si.root.as_posix() if selected_si else ""

    bg_paths = relative_install_paths(selected_bg)
    si_paths = relative_install_paths(selected_si)
    setup_updates: dict = {}
    if previous_u8_base and _u8_language(base) is not None:
        chosen_u8 = Installation(
            "u8", Path(base).expanduser(), settings={"language": lang}
        )
        update, messages = base_correction(chosen_u8, existing_config)
        for message in messages:
            print(message)
        if update:
            setup_updates["u8"] = update
    for section_key, selected in (("u7bg", selected_bg), ("u7si", selected_si)):
        correction, messages = u7_base_correction(
            section_key, selected, existing_config
        )
        for message in messages:
            print(message)
        if correction:
            setup_updates[section_key] = correction

    # -- U9, Akalabeth, U1 to U6, Savage Empire, UW1, UW2 and U5 Lazarus -----
    simple_games = (
        # game id, label, prompt, what a rejected path lacks
        (
            "u9",
            "Ultima 9",
            "Ultima IX base",
            "No valid U9 bitmap installation at that path",
        ),
        (
            "akalabeth",
            "Akalabeth",
            "Akalabeth base",
            "No Akalabeth for DOS at that path",
        ),
        *(
            (
                f"u{number}",
                f"Ultima {number}",
                f"Ultima {roman} base",
                f"No Ultima {roman} for DOS at that path",
            )
            for number, roman in enumerate(("I", "II", "III", "IV", "V"), 1)
        ),
        ("u6", "Ultima 6", "Ultima VI base", "No Ultima VI map data at that path"),
        (
            "se",
            "Savage Empire",
            "Savage Empire base",
            "No Savage Empire map data at that path",
        ),
        (
            "uw1",
            "Ultima Underworld",
            "Ultima Underworld base",
            "No Ultima Underworld data at that path",
        ),
        (
            "uw2",
            "Ultima Underworld II",
            "Ultima Underworld II base",
            "No Ultima Underworld II data at that path",
        ),
        (
            "u5laz",
            "Ultima V: Lazarus",
            "Dungeon Siege folder for Ultima V: Lazarus (or its Lazarus folder)",
            "No Dungeon Siege with Ultima V: Lazarus at that path",
        ),
    )
    selected_installs = {
        game_id: _setup_detect_install(
            game_id, label, prompt, existing_config, setup_updates, rejected=rejected
        )
        for game_id, label, prompt, rejected in simple_games
    }

    # -- Martian Dreams install detection -------------------------
    print("\nSearching for Martian Dreams installations...")
    found_md = [install.root for install in find_installs("md", existing_config)]
    for root in found_md:
        print(f"  Found Martian Dreams: {root}")
    previous_md_base = existing_config.get("md", {}).get("game", {}).get("base")
    md_default = _setup_default(
        previous_md_base,
        bool(previous_md_base)
        and inspect_martian_install(Path(previous_md_base).expanduser()) is not None,
        found_md[0] if found_md else None,
    )
    md_value = (
        ui.path(f"Martian Dreams base [{md_default or 'optional'}]: ", md_default)
        .strip()
        .strip('"')
    ) or md_default
    selected_md = inspect_martian_install(Path(md_value)) if md_value else None
    # Retain an existing parent base so custom relative paths keep their meaning.
    md_base = Path(md_value).expanduser().absolute() if selected_md else None
    if md_value and selected_md is None:
        print("  No Martian Dreams map data at that path; existing settings kept.")
    elif (
        previous_md_base
        and md_base is not None
        and md_base != Path(previous_md_base).expanduser().absolute()
    ):
        setup_updates["md"] = {"game": {"base": md_base.as_posix()}}

    # -- UO install detection -------------------------------------
    uo_rejected = "No Ultima Online Classic Client at that path"
    selected_installs["uo"] = _setup_detect_install(
        "uo",
        "Ultima Online Classic Client",
        "Ultima Online Classic Client base",
        existing_config,
        setup_updates,
        rejected=uo_rejected,
    )

    for message in follow_moved_bases(toml_path, setup_updates):
        print(message)

    # -- Third-party engine save detection -------------------------
    engine_save_file = find_u8_engine_save() if base else None

    # Setup records the save folder only; choosing a save is the user's call.
    savegame_value = U8_GAME_SAVE_DIR if lang else ""
    if engine_save_file:
        engine_save_dir = engine_save_file.parent
        print(f"\nThird-party engine saves detected: {engine_save_dir}")
        ans = ui.choice(
            "Use this save folder instead of the game's? [Y/n] ",
            ["y", "Y", "n", "N"],
            "Y",
        ).lower()
        if ans not in ("n", "no"):
            savegame_value = engine_save_dir.as_posix()

    # -- Detection summary + confirmation -------------------------
    u8_static_detected, u8_usecode_detected = u8_detected_paths(base, lang)
    u7bg_static_detected = selected_bg.paths["static"] if selected_bg else None
    u7si_static_detected = selected_si.paths["static"] if selected_si else None
    exult_profile = exult_profile_dir()

    u7bg_gamedat = (
        preferred_u7_gamedat(u7bg_base, "blackgate", exult_profile) if u7bg_base else ""
    )
    u7si_gamedat = (
        preferred_u7_gamedat(u7si_base, "serpentisle", exult_profile)
        if u7si_base
        else ""
    )
    u7bg_mod_sources = discover_u7_mod_sources(u7bg_base, "blackgate", exult_profile)
    u7si_mod_sources = discover_u7_mod_sources(u7si_base, "serpentisle", exult_profile)

    # -- Exult install detection (for exult_bg.flx / exult_si.flx) --------
    detected_exult_bg_flx = find_exult_flx("exult_bg.flx")
    detected_exult_si_flx = find_exult_flx("exult_si.flx")

    print("\nSearching for Exult installation (exult_bg.flx / exult_si.flx)...")
    if detected_exult_bg_flx or detected_exult_si_flx:
        if detected_exult_bg_flx:
            print(f"  Found BG data: {detected_exult_bg_flx}")
        if detected_exult_si_flx:
            print(f"  Found SI data: {detected_exult_si_flx}")
    else:
        print("  Not found in standard locations.")

    exult_bg_flx_default = str(detected_exult_bg_flx) if detected_exult_bg_flx else ""
    exult_si_flx_default = str(detected_exult_si_flx) if detected_exult_si_flx else ""

    exult_bg_flx_input = ui.path(
        f"Exult BG FLX path [{exult_bg_flx_default or 'optional'}]: ",
        exult_bg_flx_default,
    ).strip()
    exult_si_flx_input = ui.path(
        f"Exult SI FLX path [{exult_si_flx_default or 'optional'}]: ",
        exult_si_flx_default,
    ).strip()

    exult_bg_flx = (exult_bg_flx_input or exult_bg_flx_default).replace("\\", "/")
    exult_si_flx = (exult_si_flx_input or exult_si_flx_default).replace("\\", "/")

    print("\nDetected folders to write to titan.toml:")
    print(f"  U8 base:      {base or '(empty)'}")
    if base:
        print(f"  U8 language:  {lang or '(flat mode)'}")
        print(f"  U8 STATIC:    {u8_static_detected}")
        print(f"  U8 USECODE:   {u8_usecode_detected}")
        u8_save_shown = (
            Path(savegame_value)
            if Path(savegame_value).is_absolute()
            else Path(base) / savegame_value
        )
        print(f"  U8 saves:     {u8_save_shown}")
    print(f"  U7 BG base:   {u7bg_base or '(empty)'}")
    print(f"  U7 BG STATIC: {u7bg_static_detected or '(empty)'}")
    print(f"  U7 BG GAMEDAT:{u7bg_gamedat or '(empty)'}")
    print(f"  U7 SI base:   {u7si_base or '(empty)'}")
    print(f"  U7 SI STATIC: {u7si_static_detected or '(empty)'}")
    print(f"  U7 SI GAMEDAT:{u7si_gamedat or '(empty)'}")
    print(f"  MD base:      {md_base or '(empty)'}")
    for game_id, selected in selected_installs.items():
        label = f"{game_id.upper()} base:"
        print(f"  {label:<13} {selected.root if selected else '(empty)'}")
    if selected_md:
        for key, resource in martian_installation(selected_md).resources.items():
            print(f"  MD {key}: {resource} [OK]")
    for game_id, selected in selected_installs.items():
        if selected is None:
            continue
        shown = dict(selected.resources)
        if game_id == "u9":
            from titan.u9.install import U9_RESOURCE_NAMES

            shown = {key: shown[key] for key in U9_RESOURCE_NAMES}
        for key, resource in shown.items():
            status = selected.problems.get(key, "OK")
            print(f"  {game_id.upper()} {key}: {resource} [{status}]")
    print(f"  Exult BG FLX: {exult_bg_flx or '(empty)'}")
    print(f"  Exult SI FLX: {exult_si_flx or '(empty)'}")
    for label, selected in (("BG", selected_bg), ("SI", selected_si)):
        if selected:
            section_key = "u7bg" if label == "BG" else "u7si"
            effective_paths = {
                **existing_config.get(section_key, {}).get("paths", {}),
                **setup_updates.get(section_key, {}).get("paths", {}),
            }
            resource_paths = {
                key: resolved_resource
                for key in ("shapes", "palette", "text")
                if (
                    resolved_resource := resolve_config_path(
                        effective_paths.get(key), selected.root
                    )
                )
                is not None
            }
            verified = inspect_install(
                selected.root,
                label,
                static=resolve_config_path(effective_paths.get("static"), selected.root)
                or selected.paths["static"],
                resources=resource_paths,
            )
            for key, status in verified.checks.items():
                print(f"  U7 {label} {key}: {verified.paths[key]} [{status}]")
    for item in u7bg_mod_sources:
        print(
            f"  U7 BG mod:    {item['name']} "
            f"root={item.get('root', '(none)')} "
            f"gamedat={item.get('gamedat', '(none)')} "
            f"saves={item.get('saves', '(none)')} "
            f"archive={item.get('archive', '(none)')}"
        )
    for item in u7si_mod_sources:
        print(
            f"  U7 SI mod:    {item['name']} "
            f"root={item.get('root', '(none)')} "
            f"gamedat={item.get('gamedat', '(none)')} "
            f"saves={item.get('saves', '(none)')} "
            f"archive={item.get('archive', '(none)')}"
        )

    confirm = ui.choice(
        "Are these paths correct? [Y/n] ", ["y", "Y", "n", "N"], "Y"
    ).lower()

    manual_u8_static = ""
    manual_u8_usecode = ""
    manual_u7bg_static = ""
    manual_u7si_static = ""

    if confirm in ("n", "no"):
        print("\nClearing detected values and switching to manual STATIC path entry.")
        base = ""
        lang = ""
        u7bg_base = ""
        u7si_base = ""
        u7bg_gamedat = ""
        u7si_gamedat = ""
        u7bg_mod_sources = []
        u7si_mod_sources = []
        setup_updates = {}
        selected_installs = dict.fromkeys(selected_installs)
        selected_md = None
        md_base = None

        manual_u8_static = (
            ui.path("U8 STATIC path [optional]: ").strip().replace("\\", "/")
        )
        manual_u8_usecode = (
            ui.path("U8 EUSECODE.FLX path [optional]: ").strip().replace("\\", "/")
        )
        manual_u7bg_static = (
            ui.path("U7 BG STATIC path [optional]: ").strip().replace("\\", "/")
        )
        manual_u7si_static = (
            ui.path("U7 SI STATIC path [optional]: ").strip().replace("\\", "/")
        )
        manual_prompts = {
            "u9": "U9 installation base",
            "akalabeth": "Akalabeth game directory",
            **{f"u{number}": f"U{number} game directory" for number in range(1, 6)},
            "u6": "U6 game directory",
            "se": "SE SAVAGE directory or installation parent",
            "uw1": "UW1 installation base",
            "uw2": "UW2 installation base",
            "u5laz": "U5 Lazarus: Dungeon Siege or Lazarus folder",
        }
        for game_id, _, _, rejected in simple_games:
            manual = (
                ui.path(f"{manual_prompts[game_id]} [optional]: ").strip().strip('"')
            )
            selected_installs[game_id] = _setup_select_install(
                game_id,
                manual,
                existing_config,
                setup_updates,
                rejected=rejected,
            )
        manual_md = (
            ui.path("MD MARTIAN directory or installation parent [optional]: ")
            .strip()
            .strip('"')
        )
        if manual_md:
            selected_md = inspect_martian_install(Path(manual_md))
            if selected_md:
                md_base = Path(manual_md).expanduser().absolute()
                if previous_md_base:
                    setup_updates["md"] = {"game": {"base": md_base.as_posix()}}
            else:
                print(
                    "  No Martian Dreams map data at that path; existing settings kept."
                )
        selected_installs["uo"] = _setup_select_install(
            "uo",
            ui.path("UO Classic Client base [optional]: ").strip().strip('"'),
            existing_config,
            setup_updates,
            rejected=uo_rejected,
        )
        exult_bg_flx = (
            ui.path("Exult BG FLX path [optional]: ").strip().replace("\\", "/")
        )
        exult_si_flx = (
            ui.path("Exult SI FLX path [optional]: ").strip().replace("\\", "/")
        )

        for section_key, game, value in (
            ("u7bg", "BG", manual_u7bg_static),
            ("u7si", "SI", manual_u7si_static),
        ):
            if not value:
                continue
            static_path = Path(value).expanduser().absolute()
            if holds_other_game(static_path.parent, game, static_path):
                other = u7_names["SI" if game == "BG" else "BG"]
                print(f"  Not {u7_names[game]} data, it is {other}'s: {value}")
                if game == "BG":
                    manual_u7bg_static = ""
                else:
                    manual_u7si_static = ""
                continue
            selected = inspect_install(static_path.parent, game, static=static_path)
            for key, status in selected.checks.items():
                print(f"  U7 {game} {key}: {selected.paths[key]} [{status}]")
            setup_updates[section_key] = {
                "game": {"base": selected.root.as_posix()},
                "paths": {key: path.as_posix() for key, path in selected.paths.items()},
            }
        if ui.choice(
            "Save these manually selected paths? [Y/n] ", ["y", "Y", "n", "N"], "Y"
        ).lower() in (
            "n",
            "no",
        ):
            print("Cancelled; configuration was not changed.")
            return 0

    # -- Build and write titan.toml --------------------------------
    lines = ["# titan.toml — created by `titan setup`"]
    if base or manual_u8_static or manual_u8_usecode:
        lines += u8_setup_lines(
            base,
            lang,
            savegame_value,
            u8_usecode_detected,
            manual_static=manual_u8_static,
            manual_usecode=manual_u8_usecode,
        )

    if manual_u7bg_static:
        lines += u7_manual_setup_lines(manual_u7bg_static, "blackgate")
    elif u7bg_base:
        lines += u7_setup_lines(
            "u7bg", "blackgate", u7bg_base, bg_paths, u7bg_gamedat, u7bg_mod_sources
        )

    if manual_u7si_static:
        lines += u7_manual_setup_lines(manual_u7si_static, "serpentisle")
    elif u7si_base:
        lines += u7_setup_lines(
            "u7si", "serpentisle", u7si_base, si_paths, u7si_gamedat, u7si_mod_sources
        )

    for selected in selected_installs.values():
        if selected is not None:
            lines += section_lines(install_config(selected))

    if selected_md and md_base:
        lines += section_lines(
            install_config(martian_installation(selected_md, md_base))
        )

    exult_paths = {
        key: value
        for key, value in (("bg_flx", exult_bg_flx), ("si_flx", exult_si_flx))
        if value
    }
    if exult_paths:
        lines += section_lines({"exult": {"paths": exult_paths}})

    from titan._setup_config import write_setup_config

    try:
        backup = write_setup_config(
            toml_path,
            "\n".join(lines) + "\n",
            updates=setup_updates,
            cleanup=prune_stale_u8_save_default,
        )
    except (OSError, ValueError) as exc:
        print(f"ERROR: Could not write setup config: {exc}", file=sys.stderr)
        return exit_code(exc)
    if backup is not None:
        print(f"\n  Updated: {toml_path.absolute()} (custom settings kept)")
        print(f"  Backup:  {backup.absolute()}")
    else:
        print(f"\n  Created: {toml_path.absolute()}")

    _prepare_u8_working_data(toml_path)
    return 0


def _prepare_u8_working_data(toml_path: Path) -> None:
    """Extract what U8's maps read (its shapes and globs) into titan's working folders
    now, so neither the CLI nor a front end has to on the first render."""
    from titan._config import load_config
    from titan.u8.install import prepare_working_dirs

    try:
        done = prepare_working_dirs(load_config(str(toml_path)))
    except (OSError, ValueError) as exc:
        print(
            f"  Could not extract U8's map data yet ({exc}); map commands will on first use."
        )
        return
    for working_dir, folder, written in done:
        print(f"  Extracted U8 {working_dir}: {written} files -> {folder}")


# ============================================================================
# Typer command wrappers — shared / game-agnostic
# ============================================================================


@app.command("flex-info")
@meta(
    subject="archives", action="view", results=("text",), params={"file": "input-file"}
)
def flex_info_cmd(
    file: Annotated[str, typer.Argument(help="Path to the .flx file")],
) -> None:
    """Show detailed header info of a Flex archive."""
    raise SystemExit(cmd_flex_info(SimpleNamespace(file=file)))


@app.command("flex-list")
@meta(
    subject="archives", action="view", results=("text",), params={"file": "input-file"}
)
def flex_list_cmd(
    file: Annotated[str, typer.Argument(help="Path to the .flx file")],
) -> None:
    """List contents of a Flex archive."""
    raise SystemExit(cmd_flex_list(SimpleNamespace(file=file)))


@app.command("flex-extract")
@meta(
    subject="archives",
    action="export",
    results=("files",),
    params={"output": "output-dir", "file": "input-file"},
)
def flex_extract_cmd(
    file: Annotated[str, typer.Argument(help="Path to the .flx file")],
    output: Annotated[
        Optional[str],
        typer.Option(
            "-o",
            "--output-dir",
            help="Output directory (default: ./<flexname>/; U8SHAPES.FLX and "
            "GLOB.FLX from the configured U8 go to titan's working folders)",
        ),
    ] = None,
) -> None:
    """Extract all objects from a Flex archive."""
    raise SystemExit(cmd_flex_extract(SimpleNamespace(file=file, output=output)))


@app.command("flex-create")
@meta(
    subject="archives",
    action="create",
    results=("file",),
    params={"output": "output-file", "directory": "input-dir"},
)
def flex_create_cmd(
    directory: Annotated[
        str,
        typer.Argument(
            help="Source directory with numbered files (e.g., 0000.bin, 0001.shp)"
        ),
    ],
    animated: Annotated[
        Optional[bool],
        typer.Option(
            "--animate/--no-animate",
            help="U7 multi-frame shape animation; otherwise ask per imported shape",
        ),
    ] = None,
    output: Annotated[
        Optional[str],
        typer.Option(
            "-o", "--output", help="Output .flx file path (default: <dirname>.flx)"
        ),
    ] = None,
    comment: Annotated[
        str,
        typer.Option(
            "-C", "--comment", help="Comment string to embed in the Flex header"
        ),
    ] = "",
    archive_format: Annotated[
        Optional[Literal["u7", "u8"]],
        typer.Option(
            "--archive-format",
            help="Fresh archive format (default: manifest, U7 for .VGA, otherwise U8)",
        ),
    ] = None,
) -> None:
    """Create a Flex archive from files in a directory."""
    raise SystemExit(
        cmd_flex_create(
            SimpleNamespace(
                directory=directory,
                output=output,
                comment=comment,
                archive_format=archive_format,
                animated=animated,
            )
        )
    )


@app.command("flex-update")
@meta(
    subject="archives",
    action="edit",
    results=("file",),
    params={"output": "output-file", "file": "input-file", "data": "input-file"},
)
def flex_update_cmd(
    file: Annotated[str, typer.Argument(help="Path to .flx archive")],
    index: Annotated[
        int, typer.Option("--index", help="Record index to replace (0-based)")
    ],
    data: Annotated[str, typer.Option("--data", help="Path to the replacement file")],
    animated: Annotated[
        Optional[bool],
        typer.Option(
            "--animate/--no-animate",
            help="U7 multi-frame shape animation; otherwise ask when importing a shape",
        ),
    ] = None,
    output: Annotated[
        Optional[str],
        typer.Option(
            "-o", "--output", help="Output .flx path (default: overwrite input)"
        ),
    ] = None,
) -> None:
    """Replace a single record inside a Flex archive."""
    raise SystemExit(
        cmd_flex_update(
            SimpleNamespace(
                file=file,
                index=index,
                data=data,
                output=output,
                animated=animated,
            )
        )
    )


@app.command("music-export")
@meta(
    subject="music",
    action="export",
    results=("files",),
    params={"output": "output-dir", "file": "input-file"},
)
def music_export_cmd(
    file: Annotated[str, typer.Argument(help="Path to .xmi XMIDI file")],
    output: Annotated[
        Optional[str],
        typer.Option("-o", "--output-dir", help="Output directory"),
    ] = None,
) -> None:
    """Convert an XMIDI (.xmi) file to standard MIDI."""
    raise SystemExit(cmd_music_export(SimpleNamespace(file=file, output=output)))


@app.command("music-batch")
@meta(
    subject="music",
    action="export",
    results=("files",),
    params={"output": "output-dir", "directory": "input-dir"},
)
def music_batch_cmd(
    directory: Annotated[str, typer.Argument(help="Directory containing .xmi files")],
    output: Annotated[
        Optional[str],
        typer.Option(
            "-o", "--output-dir", help="Output directory (default: <dir>/midi/)"
        ),
    ] = None,
) -> None:
    """Batch-convert all XMIDI .xmi files to standard MIDI."""
    raise SystemExit(
        cmd_music_batch(
            SimpleNamespace(
                directory=directory,
                output=output,
            )
        )
    )


@app.command("setup")
@meta(subject="setup", action="setup", interactive=True)
def setup_cmd() -> None:
    """Create titan.toml by detecting Akalabeth, Ultima, Martian Dreams, Savage Empire and UO
    installs."""
    try:
        raise SystemExit(cmd_setup(SimpleNamespace(config=None)))
    except (ui.PromptCancelled, KeyboardInterrupt, EOFError):
        raise SystemExit(ui.cancelled("Setup cancelled.")) from None


def _print_config_issues(explicit: Optional[str]) -> None:
    """Config drift (titan._config_health), before the settings themselves."""
    from titan._config_health import config_report

    issues = config_report(explicit)
    if not issues:
        return
    print()
    print("Problems with titan's config:")
    for issue in issues:
        print(f"  [{issue.severity}] {issue.title}")
        print(f"      {issue.message}")
        if issue.fix:
            how = " (titan config --fix)" if issue.fixable else ""
            print(f"      Fix: {issue.fix}{how}")


def _fix_config(explicit: Optional[str]) -> int:
    """Apply the automatic fixes for titan's config drift and say what changed."""
    from titan._config_health import config_report, fix_config

    issues = config_report(explicit)
    done = fix_config(issues, explicit)
    for line in done:
        print(f"  {line}")
    left = [issue for issue in config_report(explicit) if issue.severity == "warning"]
    if not done and not left:
        print("titan's config has nothing to fix.")
    for issue in left:
        print(f"  Still to do: {issue.title}: {issue.fix or issue.message}")
    return 0


@app.command("config")
@meta(subject="setup", action="setup", results=("text",))
def config_cmd(
    edit: Annotated[
        bool,
        typer.Option("--edit", help="Open titan.toml in the system default editor"),
    ] = False,
    fix: Annotated[
        bool,
        typer.Option(
            "--fix",
            help="Fix config drift titan knows how to: set aside a copy that shadows the "
            "main config (renamed .old), drop or correct entries only an older setup wrote "
            "(backed up .bak), extract U8 map data",
        ),
    ] = False,
) -> None:
    """Show or edit the active titan.toml settings, and any problems with them."""
    import titan._config as _config_mod

    raise SystemExit(
        cmd_config(
            SimpleNamespace(
                config=_config_mod.explicit_config_path,
                edit=edit,
                fix=fix,
            )
        )
    )


# ============================================================================
# Sub-app registration
# ============================================================================

from titan.u8.cli import u8_app  # noqa: E402
from titan.u7.cli import u7_app  # noqa: E402
from titan.akalabeth.cli import akalabeth_app  # noqa: E402
from titan.u1.cli import u1_app  # noqa: E402
from titan.u2.cli import u2_app  # noqa: E402
from titan.u3.cli import u3_app  # noqa: E402
from titan.u4.cli import u4_app  # noqa: E402
from titan.u5.cli import u5_app  # noqa: E402
from titan.u5laz.cli import u5laz_app  # noqa: E402
from titan.u6.cli import u6_app  # noqa: E402
from titan.se.cli import se_app  # noqa: E402
from titan.md.cli import md_app  # noqa: E402
from titan.u9.cli import u9_app  # noqa: E402
from titan.uo.cli import uo_app  # noqa: E402
from titan.uw1.cli import uw1_app  # noqa: E402
from titan.uw2.cli import uw2_app  # noqa: E402
from titan.dialogue.cli import dialogue_app  # noqa: E402

app.add_typer(u8_app)
app.add_typer(u7_app)
app.add_typer(akalabeth_app)
app.add_typer(u1_app)
app.add_typer(u2_app)
app.add_typer(u3_app)
app.add_typer(u4_app)
app.add_typer(u5_app)
app.add_typer(u5laz_app)
app.add_typer(u6_app)
app.add_typer(se_app)
app.add_typer(md_app)
app.add_typer(u9_app)
app.add_typer(uo_app)
app.add_typer(uw1_app)
app.add_typer(uw2_app)
app.add_typer(dialogue_app)


# ============================================================================
# Deprecated backward-compat aliases for old root-level U8 commands
#
# These are hidden (not shown in ``titan --help``) and marked deprecated.
# When invoked, Typer prints a deprecation warning automatically.
# They reuse the *exact same* Typer-annotated wrapper functions from
# titan.u8.cli so no parameter definitions are duplicated.
# ============================================================================

from titan.u8 import cli as _u8_cli  # noqa: E402

_U8_COMPAT_COMMANDS: list[tuple[str, object]] = [
    ("palette-export", _u8_cli.palettes.palette_export_cmd),
    ("shape-export", _u8_cli.shapes.shape_export_cmd),
    ("shape-batch", _u8_cli.shapes.shape_batch_cmd),
    ("shape-import", _u8_cli.shapes.shape_import_cmd),
    ("sound-export", _u8_cli.audio.sound_export_cmd),
    ("sound-batch", _u8_cli.audio.sound_batch_cmd),
    ("credits-decrypt", _u8_cli.gamedata.credits_decrypt_cmd),
    ("xformpal-export", _u8_cli.palettes.xformpal_export_cmd),
    ("typeflag-dump", _u8_cli.gamedata.typeflag_dump_cmd),
    ("gumpinfo-dump", _u8_cli.gamedata.gumpinfo_dump_cmd),
    ("save-list", _u8_cli.saves.save_list_cmd),
    ("save-extract", _u8_cli.saves.save_extract_cmd),
    ("unkcoff-dump", _u8_cli.gamedata.unkcoff_dump_cmd),
    ("map-render", _u8_cli.maps.map_render_cmd),
    ("map-render-all", _u8_cli.maps.map_render_all_cmd),
    ("map-sample", _u8_cli.maps.map_sample_cmd),
    ("map-sample-all", _u8_cli.maps.map_sample_all_cmd),
]

for _compat_name, _compat_fn in _U8_COMPAT_COMMANDS:
    app.command(_compat_name, hidden=True, deprecated=True)(_compat_fn)


# ============================================================================
# CLI ENTRY POINT
# ============================================================================


def _tolerate_unencodable_output() -> None:
    """Replace characters the output encoding can't represent instead of crashing.

    Piped or captured output on Windows uses the ANSI code page (cp1252), which
    has no box-drawing characters, so a wizard's ``─`` separator raised
    ``UnicodeEncodeError``. The encoding itself is left alone; set
    ``PYTHONIOENCODING=utf-8`` to get the real characters.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(errors="replace")
        except (ValueError, OSError):
            pass


def main() -> int:
    """CLI entry point.

    titan's own errors exit with their category's status inside the app (see
    :data:`titan.errors.EXIT_CODES`). Anything else is a bug: print the
    traceback and exit 70, so a front end can say "please report this".
    """
    _tolerate_unencodable_output()
    try:
        app()
    except Exception:
        import traceback

        traceback.print_exc()
        return 70
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
