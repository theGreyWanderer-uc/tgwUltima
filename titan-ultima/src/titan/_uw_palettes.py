"""The palettes of both Ultima Underworld games: ``DATA/PALS.DAT``, 256 colours each."""

from __future__ import annotations

__all__ = [
    "all_uw_palettes_args",
    "export_uw_palettes",
    "list_uw_palettes",
    "palette_count",
]

from pathlib import Path
from typing import Callable, Iterable, Sequence

from titan._meta import Flavor, PaletteInfo
from titan._palettes import listed, palette_file, write_palette
from titan.protocols import Palette

PALETTE_BYTES = 768


def palette_count(path: Path) -> int:
    """How many whole palettes ``PALS.DAT`` holds."""
    return path.stat().st_size // PALETTE_BYTES


def list_uw_palettes(
    flavor: Flavor,
    config: dict,
    read: Callable[[Path, int], Sequence[tuple[int, int, int]]],
) -> list[PaletteInfo]:
    """Every palette in the flavor's ``PALS.DAT``, decoded by *read*."""
    path = palette_file(flavor, config)
    if path is None:
        return []
    return [
        listed(
            f"index:{index}",
            f"Palette {index}",
            lambda index=index: read(path, index),  # type: ignore[misc]
            {"index": str(index), "all_palettes": ""},
            (path.name,),
            roles={0: "transparent in object art"},
        )
        for index in range(palette_count(path))
    ]


def all_uw_palettes_args(flavor: Flavor, config: dict) -> dict[str, str] | None:
    """The ``--all`` flag of both games' ``palette-export``."""
    return (
        {"all_palettes": "true", "index": ""} if palette_file(flavor, config) else None
    )


def export_uw_palettes(
    path: Path,
    indices: Iterable[int],
    folder: Path,
    swatch_size: int,
    read: Callable[[Path, int], Palette],
) -> list[tuple[int, Path, Path]]:
    """Write each palette as ``pals_NN.png`` and ``.txt``: ``(index, image, table)``."""
    return [
        (
            index,
            *write_palette(
                read(path, index),
                folder,
                f"{path.stem.lower()}_{index:02d}",
                swatch_size,
            ),
        )
        for index in indices
    ]
