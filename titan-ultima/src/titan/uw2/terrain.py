"""UU2 texture and palette helpers."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import struct

import numpy as np
from PIL import Image
from titan.errors import InvalidDataError


@dataclass(frozen=True)
class TRTexture:
    index: int
    offset: int
    width: int
    height: int
    pixels: bytes

    def to_image(self, palette_rgb: bytes | list[int]) -> Image.Image:
        array = np.frombuffer(self.pixels, dtype=np.uint8).reshape(
            (self.height, self.width)
        )
        image = Image.fromarray(array, mode="P")
        image.putpalette(palette_rgb)
        return image.convert("RGBA")


@dataclass(frozen=True)
class TRArchive:
    path: Path
    format_byte: int
    resolution: int
    textures: list[TRTexture]

    @classmethod
    def from_file(cls, path: str | Path) -> "TRArchive":
        path = Path(path)
        data = path.read_bytes()
        if len(data) < 4:
            raise InvalidDataError(f"{path} is too small to be a TR texture archive")

        format_byte = data[0]
        resolution = data[1]
        entries = struct.unpack_from("<H", data, 2)[0]
        table_end = 4 + entries * 4
        if format_byte != 2:
            raise InvalidDataError(
                f"{path} has unexpected TR format byte {format_byte:#x}"
            )
        if table_end > len(data):
            raise InvalidDataError(f"{path} offset table extends past EOF")

        offsets = list(struct.unpack_from(f"<{entries}I", data, 4))
        size = resolution * resolution
        textures: list[TRTexture] = []
        for index, offset in enumerate(offsets):
            if offset >= len(data) or offset + size > len(data):
                continue
            textures.append(
                TRTexture(
                    index=index,
                    offset=offset,
                    width=resolution,
                    height=resolution,
                    pixels=data[offset : offset + size],
                )
            )
        return cls(
            path=path, format_byte=format_byte, resolution=resolution, textures=textures
        )

    def summary(self) -> dict:
        return {
            "path": str(self.path),
            "format_byte": self.format_byte,
            "resolution": self.resolution,
            "texture_count": len(self.textures),
            "textures": [
                {
                    "index": texture.index,
                    "offset": texture.offset,
                    "width": texture.width,
                    "height": texture.height,
                }
                for texture in self.textures
            ],
        }


def load_palette_rgb(pals_dat: str | Path, palette_index: int = 0) -> list[int]:
    data = Path(pals_dat).read_bytes()
    offset = palette_index * 256 * 3
    end = offset + 256 * 3
    if end > len(data):
        raise ValueError(f"palette {palette_index} is outside {pals_dat}")

    # Underworld palettes are 6-bit VGA RGB values. Scale to the full 8 bits, as
    # UW2Palette and the other games' palettes do.
    raw = data[offset:end]
    return [min(component * 255 // 63, 255) for component in raw]


def make_contact_sheet(
    images: list[Image.Image], columns: int = 16, padding: int = 2
) -> Image.Image:
    """Tile images into a grid, one cell per image.

    Cells are sized to the largest image and smaller ones are centred, so
    ragged archives such as ``TMOBJ.GR`` stay aligned. Uniform input (every
    ``T64.TR`` texture is 64x64) lays out exactly as a fixed-cell grid would.
    """
    if not images:
        raise ValueError("cannot make a contact sheet without images")
    if columns < 1:
        raise ValueError("contact sheet needs at least one column")

    width = max(image.width for image in images)
    height = max(image.height for image in images)
    rows = (len(images) + columns - 1) // columns
    sheet = Image.new(
        "RGBA",
        (
            columns * width + (columns + 1) * padding,
            rows * height + (rows + 1) * padding,
        ),
        (20, 20, 20, 255),
    )

    for index, image in enumerate(images):
        cell_x = padding + (index % columns) * (width + padding)
        cell_y = padding + (index // columns) * (height + padding)
        sheet.alpha_composite(
            image.convert("RGBA"),
            (
                cell_x + (width - image.width) // 2,
                cell_y + (height - image.height) // 2,
            ),
        )

    return sheet
