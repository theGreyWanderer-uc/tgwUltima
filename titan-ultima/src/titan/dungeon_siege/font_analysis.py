"""Inspect Siege bitmap fonts and test whether two textures can share glyph UVs."""

from __future__ import annotations

__all__ = ["compare_fonts", "font_report", "sampling_preview"]

from typing import Any

import numpy as np
from PIL import Image, ImageDraw

from titan.dungeon_siege.font_remaster import StockFont


def _components(mask: np.ndarray) -> int:
    """Count islands of ink, treating diagonally touching pixels as connected."""
    ink = set(zip(*np.nonzero(mask), strict=True))
    count = 0
    while ink:
        count += 1
        todo = [ink.pop()]
        while todo:
            y, x = todo.pop()
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    point = (y + dy, x + dx)
                    if point in ink:
                        ink.remove(point)
                        todo.append(point)
    return count


def _glyph(x: int, y: int, cell: np.ndarray) -> dict[str, int]:
    mask = cell[:, :, 3] > 0
    blocks = mask[:-1, :-1] & mask[1:, :-1] & mask[:-1, 1:] & mask[1:, 1:]
    return {
        "x": x,
        "y": y,
        "advance": cell.shape[1],
        "ink": int(mask.sum()),
        "solid_2x2": int(blocks.sum()),
        "components": _components(mask),
    }


def font_report(font: StockFont) -> dict[str, Any]:
    """Report visual coordinates, with byte keys independent of the code page."""
    glyphs = {f"{c:02X}": _glyph(*cell) for c, cell in font.cells.items()}
    return {
        "size": [font.rgba.shape[1], font.texture_height],
        "line_height": font.height,
        "cap_height": font.cap_height,
        "baseline": font.baseline,
        "small_caps": font.small_caps,
        "first": min(font.cells),
        "last": max(font.cells),
        "count": len(glyphs),
        "blank": [k for k, g in glyphs.items() if not g["ink"]],
        "visible_markers": [f"{c:02X}" for c in font.visible_markers],
        "ink": sum(g["ink"] for g in glyphs.values()),
        "solid_2x2": sum(g["solid_2x2"] for g in glyphs.values()),
        "multiple_components": [k for k, g in glyphs.items() if g["components"] > 1],
        "notes": font.notes,
        "glyphs": glyphs,
    }


def compare_fonts(stock: StockFont, candidate: StockFont, scale: int) -> dict[str, Any]:
    """Require identical normalized positions and advances. Report ink separately."""
    a, b = font_report(stock), font_report(candidate)
    errors = []
    if [n * scale for n in a["size"]] != b["size"]:
        errors.append("Texture dimensions do not scale exactly")
    if stock.height * scale != candidate.height:
        errors.append("Line height does not scale exactly")
    if stock.cells.keys() != candidate.cells.keys():
        errors.append("Character coverage differs")
    if b["visible_markers"]:
        errors.append("Candidate has visible scan markers")
    for key, before in a["glyphs"].items():
        after = b["glyphs"].get(key)
        if after is None:
            continue
        for field in ("x", "y", "advance"):
            if before[field] * scale != after[field]:
                errors.append(
                    f"0x{key} {field} expected {before[field] * scale}, got {after[field]}"
                )
        if before["ink"] and not after["ink"]:
            errors.append(f"0x{key} lost all ink")
    return {
        "scale": scale,
        "compatible": not errors,
        "errors": errors,
        "stock": a,
        "candidate": b,
    }


def _sample(font: StockFont, codes: list[int]) -> Image.Image:
    pixels = np.hstack([font.cells[c][2] for c in codes])
    return Image.fromarray(pixels)


def sampling_preview(stock: StockFont, candidate: StockFont) -> Image.Image:
    """Simulate sampling a line at three screen scales on a dark menu background."""
    common = stock.cells.keys() & candidate.cells.keys()
    codes = [c for c in b"Load Game  [Auto-Save]  Ultima V  0123456789" if c in common]
    if len(set(codes)) < 5:
        codes = sorted(common)[:32]
    if not codes:
        codes = [min(stock.cells)]
    original = _sample(stock, codes)
    other = _sample(candidate, codes) if common else None
    width = min(1600, original.width * 2)
    height = max(14, min(256, stock.height * 2))
    sheet = Image.new("RGB", (width + 160, (height + 10) * 12), (42, 31, 22))
    draw = ImageDraw.Draw(sheet)
    y = 4
    for factor in (1.0, 1.5, 2.0):
        size = (
            max(1, round(original.width * factor)),
            max(1, round(stock.height * factor)),
        )
        for name, line in (("stock", original), ("candidate", other)):
            if line is None:
                continue
            for mode, sampling in (
                ("point", Image.Resampling.NEAREST),
                ("linear", Image.Resampling.BILINEAR),
            ):
                sample = line.resize(size, sampling).crop(
                    (0, 0, min(width, size[0]), min(height, size[1]))
                )
                draw.text((6, y), f"{factor:g}x {name} {mode}", fill="#e0bd86")
                sheet.paste(sample, (152, y), sample)
                y += max(14, min(height, size[1])) + 6
    return sheet.crop((0, 0, sheet.width, y))
