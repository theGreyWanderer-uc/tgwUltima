"""Remaster a Dungeon Siege bitmap font at a whole-number scale, keeping its layout.

A Siege engine font is one RAW texture: rows of character cells, ``height``
pixels tall, each cell ending in a transparent magenta marker pixel on its top
row (the engine scans for it to measure the advance). The remaster keeps every
cell at the same place and advance, scaled by ``scale``, keeps the stock row
shading, and replaces the ink with new artwork: drafted from an outline font,
then edited as black and white PNG masks.

Use a fonts.gas declaration or explicit stock measurements when the marker
spacing or the available glyphs cannot identify the metrics unambiguously.
"""

from __future__ import annotations

__all__ = [
    "RemasterResult",
    "StockFont",
    "cut_stock_font",
    "read_stock_font",
    "remaster_font",
]

import struct
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import freetype
import numpy as np
from PIL import Image

from titan.dungeon_siege.gas import parse_gas
from titan.dungeon_siege.raw import decode_raw
from titan.errors import InvalidDataError
from titan.fonts.renderer import find_pixel_size_for_cap, render_glyph_mono

_MARKER = (255, 0, 255)
_PREVIEW = [
    "RESUME GAME    SAVE GAME    OPTIONS    EXIT GAME",
    "Strength 20   Dexterity 18   Intelligence 14",
    "Are you sure you wish to delete this save game file?",
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ   0123456789",
    "abcdefghijklmnopqrstuvwxyz   !?.,:;()-/",
]
_Cell = tuple[int, int, np.ndarray]  # x, y, RGBA rows of the cell


@dataclass
class StockFont:
    """The original texture, cut into cells by its markers."""

    rgba: np.ndarray  # visual order, top row first
    height: int
    cells: dict[int, _Cell]
    background: tuple[int, int, int]
    cap_height: int
    small_height: int
    baseline: int  # first row below the capital H
    small_caps: bool
    texture_height: int  # physical height, before padding a partial final band
    visible_markers: list[int]
    notes: list[str] = field(default_factory=list)


@dataclass
class RemasterResult:
    target: Path
    size: tuple[int, int]
    line_height: int
    glyphs: Path | None = None
    fallback: list[int] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def _ink_rows(cell: np.ndarray) -> np.ndarray:
    return np.flatnonzero(cell[:, :, 3].any(axis=1))


def _gas_layout(path: Path, stock: Path) -> tuple[int, int, int | None]:
    """Resolve the texture, which can have a different name from the font."""
    matches = [
        section
        for section in parse_gas(path.read_bytes()).sections(type="font")
        if Path(section.get("texture").replace("\\", "/")).stem.lower()
        == stock.stem.lower()
    ]
    if not matches:
        raise InvalidDataError(f"{path.name}: no font using texture {stock.stem}")
    try:
        layouts = {
            (
                int(s.get("height")),
                int(s.get("startrange", "32")),
                int(s.get("endrange")) if s.get("endrange") else None,
            )
            for s in matches
        }
    except ValueError as exc:
        raise InvalidDataError(
            f"{path.name}: invalid font dimensions or byte range"
        ) from exc
    if len(layouts) != 1:
        raise InvalidDataError(f"{path.name}: conflicting layouts for {stock.stem}")
    height, start, end = layouts.pop()
    if (
        height < 1
        or not 0 <= start <= 255
        or (end is not None and not start < end <= 256)
    ):
        raise InvalidDataError(f"{path.name}: invalid font dimensions or byte range")
    return height, start, end


def _scan_height(marker: np.ndarray, name: str, height: int | None) -> int:
    rows = np.flatnonzero(marker.any(axis=1))
    if not len(rows) or rows[0] != 0:
        raise InvalidDataError(f"{name}: no font markers on the first row")
    if height is not None:
        if not 1 <= height <= len(marker):
            raise InvalidDataError(f"{name}: line height must fit the texture")
        return height
    if len(rows) == 1:
        return len(marker)
    # Some textures contain isolated magenta pixels between real bands.
    # Only accept a regular sequence from row zero with isolated outliers.
    counts = marker.sum(axis=1)
    dense = rows[counts[rows] > 1]
    if np.all(np.diff(rows) == rows[1]):
        return int(rows[1])
    if len(dense) >= 2 and dense[0] == 0:
        height = int(dense[1])
    else:
        height = int(rows[1])
    off_grid = rows[rows % height != 0]
    if (
        np.any(counts[off_grid] > 1)
        or (len(off_grid) and len(dense) < 2)
        or not np.all(counts[: rows[-1] + 1 : height])
    ):
        raise InvalidDataError(
            f"{name}: font marker rows are not evenly spaced. Specify --line-height"
        )
    return height


def read_stock_font(
    stock: Path,
    *,
    first_char: int | None = None,
    line_height: int | None = None,
    fonts_gas: Path | None = None,
    cap_height: int | None = None,
    baseline: int | None = None,
) -> StockFont:
    """Read DS1 scan rows. All supplied metrics are in original texture pixels."""
    end = None
    if fonts_gas is not None:
        gas_height, start, end = _gas_layout(fonts_gas, stock)
        if first_char is None:
            first_char = start
        if line_height is None:
            line_height = gas_height
    if first_char is None:
        first_char = 32
    return cut_stock_font(
        stock.read_bytes(),
        stock.name,
        first_char=first_char,
        line_height=line_height,
        end=end,
        cap_height=cap_height,
        baseline=baseline,
    )


def cut_stock_font(
    texture: bytes,
    name: str,
    *,
    first_char: int = 32,
    line_height: int | None = None,
    end: int | None = None,
    cap_height: int | None = None,
    baseline: int | None = None,
) -> StockFont:
    """:func:`read_stock_font` for a RAW *texture* already read; *name* is for messages, and
    *end* the first character after the last, as ``fonts.gas`` has it."""
    if not 0 <= first_char <= 255:
        raise InvalidDataError("First character must be a byte from 0 to 255")
    rgba = np.asarray(decode_raw(texture, name))[::-1].copy()
    marker = np.all(rgba[:, :, :3] == _MARKER, axis=2)
    height = _scan_height(marker, name, line_height)
    rows = np.flatnonzero(marker[::height].any(axis=1)) * height
    notes: list[str] = []
    if len(rows) == 1 and line_height is None:
        notes.append(
            "Single band. Using the texture height. Set --line-height if it contains padding."
        )
    if int(rows[-1]) + height > len(rgba):
        # A few shipped textures contain markers for a truncated final band.
        # Extend it downwards in visual order to retain the original positions.
        extra = int(rows[-1]) + height - len(rgba)
        rgba = np.pad(rgba, ((0, extra), (0, 0), (0, 0)))
        notes.append(f"Padded the last band by {extra} stock rows to fit its glyphs.")
    cells: dict[int, _Cell] = {}
    visible_markers: list[int] = []
    count = int(marker[::height].sum())
    if first_char + count > 256:
        raise InvalidDataError(
            f"{name}: {count} cells from character {first_char} run past 255"
        )
    for y in rows:
        left = 0
        for x in np.flatnonzero(marker[y]):
            right = int(x) + 1
            # DS1 uses RGB alone. Opaque markers must never become ink.
            if rgba[y, x, 3]:
                visible_markers.append(first_char + len(cells))
            rgba[y, x, 3] = 0
            cells[first_char + len(cells)] = (
                left,
                int(y),
                rgba[y : y + height, left:right],
            )
            left = right
    if end is not None and first_char + len(cells) != end:
        notes.append(
            f"Scanned {len(cells)} cells starting at {first_char}. GAS endrange is {end}. Check the character mapping."
        )
    original = rgba[: len(marker)]
    clear = original[(original[:, :, 3] == 0) & ~marker][:, :3]
    red, green, blue = (
        Counter(map(tuple, clear.tolist())).most_common(1)[0][0]
        if len(clear)
        else (0, 0, 0)
    )

    ink = {code: r for code, (_, _, cell) in cells.items() if len(r := _ink_rows(cell))}
    capital = next(
        (ink[ord(c)] for c in "HEAMX0123456789" if ord(c) in ink),
        next(iter(ink.values()), None),
    )
    small, tall = ink.get(ord("a")), ink.get(ord("b"))
    if baseline is None:
        baseline = int(capital[-1]) + 1 if capital is not None else height
    if cap_height is None:
        cap_height = (
            int(capital[-1] - capital[0]) + 1 if capital is not None else baseline
        )
    if not 1 <= cap_height <= baseline <= height:
        raise InvalidDataError(
            "Expected 1 <= cap height <= baseline <= line height in stock pixels"
        )
    small_height = int(small[-1] - small[0] + 1) if small is not None else cap_height
    return StockFont(
        rgba=rgba,
        height=height,
        cells=cells,
        background=(int(red), int(green), int(blue)),
        cap_height=cap_height,
        small_height=small_height,
        baseline=baseline,
        small_caps=bool(small is not None and tall is not None and tall[0] >= small[0]),
        texture_height=len(marker),
        visible_markers=visible_markers,
        notes=notes,
    )


def _draft_mask(
    face: freetype.Face, char: str, width: int, height: int, baseline: int
) -> np.ndarray | None:
    """Fit the outline before rasterization, leaving two columns for spacing."""
    if not face.get_char_index(ord(char)):
        return None
    for percent in range(90, 0, -1):
        face.set_transform(
            freetype.Matrix(percent * 65536 // 100, 0, 0, 65536), freetype.Vector(0, 0)
        )
        bits = render_glyph_mono(face, char, height, baseline)
        if bits is None:
            return None
        cols = np.flatnonzero(bits.any(axis=0))
        ink = bits[:, cols[0] : cols[-1] + 1]
        if ink.shape[1] <= width - 2:
            mask = np.zeros((height, width), np.uint8)
            left = (width - 1 - ink.shape[1]) // 2
            mask[:, left : left + ink.shape[1]] = ink * 255
            return mask
    return None


def _size_for_letter(face: freetype.Face, char: str, target: int, default: int) -> int:
    """Match a hinted letter's own height, including real lowercase and figures."""
    if not face.get_char_index(ord(char)):
        return default
    best = default
    error = target + 1
    for size in range(1, max(default, target * 3) + 1):
        try:
            face.set_pixel_sizes(0, size)
            face.load_char(char, freetype.FT_LOAD_RENDER | freetype.FT_LOAD_TARGET_MONO)
        except freetype.FT_Exception:
            continue
        rows = face.glyph.bitmap.rows
        if rows and abs(rows - target) < error:
            error = abs(rows - target)
            best = size
        if rows >= target:
            break
    return best


def _draft_glyphs(
    font: Path, stock: StockFont, scale: int
) -> tuple[dict[int, np.ndarray], list[int]]:
    try:
        face = freetype.Face(str(font))
    except freetype.FT_Exception as exc:
        raise InvalidDataError(f"Cannot open outline font {font}: {exc}") from exc
    cap = scale * stock.cap_height
    small = scale * stock.small_height
    regular_size = find_pixel_size_for_cap(str(font), cap)
    if ord("H") not in stock.cells and ord("0") in stock.cells:
        regular_size = _size_for_letter(face, "0", cap, regular_size)
    small_size = (
        find_pixel_size_for_cap(str(font), small)
        if stock.small_caps
        else _size_for_letter(face, "a", small, regular_size)
    )
    masks = {}
    fallback = []
    for code, (_, _, cell) in stock.cells.items():
        char = bytes([code]).decode("cp1252", errors="ignore")
        mask = None
        if char and char.isprintable() and not char.isspace():
            upper = char.upper()
            as_small = (
                stock.small_caps
                and upper != char
                and len(upper) == 1
                and face.get_char_index(ord(upper))
            )
            # Retain full-height ascenders. Size the x-height letters from
            # lowercase a, even when the replacement maps a to a full capital.
            letter = unicodedata.normalize("NFD", char)[0]
            lower = not stock.small_caps and letter in "acegmnopqrsuvwxyzæœø"
            face.set_pixel_sizes(0, small_size if as_small or lower else regular_size)
            mask = _draft_mask(
                face,
                upper if as_small else char,
                scale * cell.shape[1],
                scale * stock.height,
                scale * stock.baseline,
            )
            if mask is None:
                fallback.append(code)
        if mask is None:
            alpha = cell[:, :, 3]
            # The editable mask contract is binary, including antialiased
            # fallback symbols. Keep the strongest pixels of faint glyphs.
            threshold = max(1, min(128, int(alpha.max())))
            bits = (alpha >= threshold).astype(np.uint8) * 255
            mask = bits.repeat(scale, axis=0).repeat(scale, axis=1)
        masks[code] = mask
    return masks, fallback


def _read_mask(path: Path, width: int, height: int) -> np.ndarray:
    try:
        with Image.open(path) as image:
            if image.size != (width, height):
                raise InvalidDataError(f"{path.name} must be {width}x{height}")
            pixels = np.asarray(image.convert("RGBA"))
    except OSError as exc:
        raise InvalidDataError(f"Cannot read glyph {path}: {exc}") from exc
    mask = pixels[:, :, 0]
    if (
        not np.all(pixels[:, :, 3] == 255)
        or not np.all(pixels[:, :, :3] == mask[:, :, None])
        or not np.all((mask == 0) | (mask == 255))
    ):
        raise InvalidDataError(
            f"{path.name} must contain only opaque black and white pixels"
        )
    if mask[0, -1]:
        raise InvalidDataError(
            f"{path.name} needs a black top-right pixel for the marker"
        )
    return mask


def _preview(masks: dict[int, np.ndarray], shading: np.ndarray) -> Image.Image:
    height = len(shading)
    pitch = height + 6
    lines = [bytes(c for c in line.encode("cp1252") if c in masks) for line in _PREVIEW]
    lines = [line for line in lines if line] or [bytes(masks)]
    # Limit the sample for very large fonts. Repeated wide glyphs in the UI
    # strings can otherwise need much more memory than the atlas itself.
    max_width = min(8192, 16_777_216 // (pitch * len(lines) + 10))
    rows = []
    for line in lines:
        parts = []
        width = 0
        for code in line:
            cell = masks[code]
            parts.append(cell[:, : max_width - width])
            width += cell.shape[1]
            if width >= max_width:
                break
        rows.append(np.hstack(parts))
    preview = np.full(
        (pitch * len(rows) + 10, max(row.shape[1] for row in rows) + 20, 3),
        (40, 36, 32),
        np.uint8,
    )
    for i, row in enumerate(rows):
        y = 8 + i * pitch
        preview[y : y + len(row), 10 : 10 + row.shape[1]] = np.where(
            row[:, :, None] > 0, shading[:, None], np.array((40, 36, 32), np.uint8)
        )
    return Image.fromarray(preview)


def remaster_font(
    stock: Path,
    output: Path,
    *,
    scale: int = 2,
    font: Path | None = None,
    glyph_dir: Path | None = None,
    first_char: int | None = None,
    line_height: int | None = None,
    fonts_gas: Path | None = None,
    cap_height: int | None = None,
    baseline: int | None = None,
) -> RemasterResult:
    """Draft glyphs from an outline (``font``) or rebuild from edited masks (``glyph_dir``)."""
    if not isinstance(scale, int) or scale < 2:
        raise InvalidDataError("Scale must be an integer of 2 or more")
    target = output / stock.name
    if target.resolve() == stock.resolve() or stock.suffix.lower() != ".raw":
        raise InvalidDataError("Use a stock .raw file and a separate output folder")
    base = read_stock_font(
        stock,
        first_char=first_char,
        line_height=line_height,
        fonts_gas=fonts_gas,
        cap_height=cap_height,
        baseline=baseline,
    )
    line_height = scale * base.height
    height, width = (scale * n for n in base.rgba.shape[:2])
    if max(height, width) > 65535 or height * width > 16_777_216 or line_height > 1024:
        raise InvalidDataError(
            "Scale exceeds the RAW dimension limit (65535), 16 megapixel atlas budget or 1024-pixel line height"
        )
    fallback: list[int] = []
    editable = None
    if font is not None and glyph_dir is None:
        editable = output / "glyphs"
        if editable.exists():
            raise InvalidDataError(
                f"Preserving {editable}. Rebuild with --glyph-dir or choose a new output folder"
            )
        masks, fallback = _draft_glyphs(font, base, scale)
        editable.mkdir(parents=True)
        for code, mask in masks.items():
            Image.fromarray(mask).save(editable / f"{code:02X}.png")
    elif glyph_dir is not None and font is None:
        masks = {
            code: _read_mask(
                glyph_dir / f"{code:02X}.png", scale * cell.shape[1], line_height
            )
            for code, (_, _, cell) in base.cells.items()
        }
    else:
        raise ValueError("Supply one outline font or glyph directory")

    # Average the original ink only, excluding transparent RGB and scan markers.
    strip = np.hstack([cell for _, _, cell in base.cells.values()])
    shading = np.full((base.height, 3), 255, np.uint8)
    for y, row in enumerate(strip):
        ink = row[row[:, 3] != 0, :3]
        if ink.size:
            shading[y] = ink.mean(axis=0)
    shading = shading.repeat(scale, axis=0)
    atlas = np.full((height, width, 4), (*base.background, 0), np.uint8)
    for code, (x, y, cell) in base.cells.items():
        dest = atlas[
            scale * y : scale * y + line_height, scale * x : scale * (x + cell.shape[1])
        ]
        dest[:, :, :3] = shading[:, None]
        dest[:, :, 3] = masks[code]
        dest[0, -1] = (*_MARKER, 0)
    header = struct.pack("<8s4H", b"ipaR8888", 0, 1, width, height)
    output.mkdir(parents=True, exist_ok=True)
    target.write_bytes(header + atlas[::-1, :, [2, 1, 0, 3]].tobytes())
    _preview(masks, shading).save(output / "preview.png")
    return RemasterResult(
        target, (width, height), line_height, editable, fallback, base.notes
    )
