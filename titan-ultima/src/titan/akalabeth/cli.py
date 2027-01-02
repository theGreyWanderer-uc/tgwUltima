"""Akalabeth for DOS: ``titan akalabeth``."""

from __future__ import annotations

__all__ = ["akalabeth_app"]

import typer

from titan._cli_aliases import alias_group
from titan._cli_archives import add_archive_commands
from titan._cli_early import add_early_commands
from titan._cli_pictures import add_picture_commands
from titan._cli_placed import add_placed_commands
from titan._cli_sounds import add_sound_commands
from titan._cli_texts import add_text_commands

akalabeth_app = typer.Typer(
    cls=alias_group({}),
    name="akalabeth",
    help="Akalabeth: World of Doom (DOS) — maps, pictures, monsters, texts and saves.",
    no_args_is_help=True,
    pretty_exceptions_enable=False,
)

add_early_commands(akalabeth_app, "akalabeth", graphics=("vga",), lucky=True)
add_archive_commands(akalabeth_app, "akalabeth")
add_picture_commands(akalabeth_app, "akalabeth")
add_sound_commands(akalabeth_app, "akalabeth")
add_placed_commands(akalabeth_app, "akalabeth")
add_text_commands(akalabeth_app, "akalabeth")
