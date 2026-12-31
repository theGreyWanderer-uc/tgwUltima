"""How Savage Empire stores what Ultima VI's readers take, and which tiles it never shows.

The game has Ultima VI's engine and Martian Dreams' files: tiles, map and new game are each the
only entry of a library. What its program does is from the public project ``u6se-decompiled``;
no code or text is from there.
"""

from __future__ import annotations

from pathlib import Path

from titan.u6.game_profile import U6GameProfile

__all__ = ["SE_PROFILE", "resolve_savage_directory"]

_EGG_TILE = 0x3B8

SE_PROFILE = U6GameProfile(
    game_id="se",
    palette_filename="SEPAL",
    library_resources=frozenset(
        {"MASKTYPE.VGA", "MAPTILES.VGA", "LZOBJBLK", "LZDNGBLK", "LZMAP", "LOOK.LZC"}
    ),
    hidden_marker_tiles=frozenset({_EGG_TILE}),
)


def resolve_savage_directory(gamedir: str | Path) -> Path:
    """The folder with the game's files: *gamedir* or the ``SAVAGE`` in it, whichever has the
    game's own palette."""
    directory = Path(gamedir).expanduser()
    for folder in (directory, directory / "SAVAGE"):
        if (folder / "SEPAL").is_file():
            return folder
    raise ValueError(f"Savage Empire game directory must contain SEPAL: {directory}")
