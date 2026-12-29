"""Small file helpers shared across games: lookups, digests and CSV output."""

from __future__ import annotations

__all__ = [
    "GOG_SAVES",
    "case_insensitive_child",
    "game_file",
    "numbered_name",
    "rows_to_csv",
    "sha256_file",
    "write_csv",
]

import csv
import hashlib
import io
import os
import re
import unicodedata
from pathlib import Path


def case_insensitive_child(directory: Path, filename: str) -> Path | None:
    """Find *filename* in *directory* without assuming the host's filename casing."""
    wanted = filename.casefold()
    try:
        return next(
            (child for child in directory.iterdir() if child.name.casefold() == wanted),
            None,
        )
    except OSError:
        return None


GOG_SAVES = "cloud_saves"
"""Where a DOS game from GOG has what it writes: its DOSBox lays this folder over the game's own,
so a save there has only the files that were written since."""


def game_file(folder: str | os.PathLike[str], name: str) -> Path:
    """The file *name* in *folder* as a DOS game sees it: one missing from a folder in
    :data:`GOG_SAVES` is the one in the game's own folder."""
    folder = Path(folder)
    found = folder / name
    for above in folder.parents:
        if above.name.casefold() == GOG_SAVES and not found.is_file():
            below = above.parent / folder.relative_to(above) / name
            return below if below.is_file() else found
    return found


def numbered_name(number: int, name: str, digits: int = 4) -> str:
    """What to call the file of the thing *number*, without the extension: its number and the
    first words of its *name*, in letters every system takes."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    words = re.sub(r"[^A-Za-z0-9-]+", "_", plain.replace("'", "")).strip("_-")
    if len(words) > 40:
        words = words[:41].rpartition("_")[0] or words[:40]
    return f"{number:0{digits}d}" + (f"_{words}" if words else "")


def sha256_file(path: str | os.PathLike[str]) -> str:
    """Hash a file in one-megabyte blocks."""
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def rows_to_csv(rows: list[dict[str, object]]) -> str:
    """Render rows as CSV text using the first row's keys as the header."""
    buf = io.StringIO()
    if not rows:
        return ""
    writer = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()


def write_csv(path: Path, records: list[dict]) -> None:
    """Write records to a UTF-8 CSV file; no records writes an empty file."""
    if not records:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
