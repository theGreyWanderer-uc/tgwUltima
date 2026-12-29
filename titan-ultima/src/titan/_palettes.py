"""What the games' palette lists and palette exports share.

Each game's ``palette_list`` module (a ``titan._meta.list_palettes`` provider)
says which palettes it has and what titan knows about their entries; these
helpers find the file, turn read errors into listed ones and write exports.
"""

from __future__ import annotations

__all__ = ["cycle_frames", "listed", "palette_file", "write_palette"]

from pathlib import Path
from typing import Callable, Iterable, Mapping, Optional, Sequence

from titan._meta import Flavor, PaletteInfo, configured_install, flavor_config
from titan.protocols import Palette

RGB = tuple[int, int, int]


def palette_file(
    flavor: Flavor, config: dict, resource: str = "palette"
) -> Optional[Path]:
    """The flavor's install file *resource*, or ``None`` when it isn't there."""
    install = configured_install(flavor.game_id, flavor_config(flavor, config))
    path = install.resources.get(resource) if install else None
    return path if path is not None and path.is_file() else None


def listed(
    key: str,
    title: str,
    read: Callable[[], Sequence[RGB]],
    args: Mapping[str, str],
    notes: tuple[str, ...] = (),
    **known,
) -> PaletteInfo:
    """A palette with the colours *read* gives, or with why it can't be read."""
    try:
        colors = tuple(tuple(color) for color in read())
    except (OSError, ValueError) as error:
        return PaletteInfo(key, title, args=args, notes=notes, error=str(error))
    return PaletteInfo(key, title, colors, args, notes, **known)  # type: ignore[arg-type]


def cycle_frames(
    colors: Sequence[RGB], steps: Iterable[Sequence[RGB]]
) -> tuple[dict[int, RGB], ...]:
    """:attr:`PaletteInfo.frames`: what each of *steps* changes in *colors*."""
    return tuple(
        {
            index: tuple(color)  # type: ignore[misc]
            for index, color in enumerate(step)
            if tuple(color) != tuple(colors[index])
        }
        for step in steps
    )


def write_palette(
    palette: Palette, folder: Path, stem: str, swatch_size: int = 16
) -> tuple[Path, Path]:
    """Write *palette* as ``<stem>.png`` (a 16x16 grid of colour squares) and
    ``<stem>.txt`` (index, RGB and hex); returns both paths."""
    folder.mkdir(parents=True, exist_ok=True)
    image, table = folder / f"{stem}.png", folder / f"{stem}.txt"
    palette.to_pil_image(swatch_size).save(image)
    rows = "".join(
        f"{index:3d}    {red:3d}  {green:3d}  {blue:3d}  #{red:02X}{green:02X}{blue:02X}\n"
        for index, (red, green, blue) in enumerate(palette.colors)
    )
    table.write_text("# Index  R    G    B    Hex\n" + rows, encoding="utf-8")
    return image, table
