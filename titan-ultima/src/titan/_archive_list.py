"""What the games' archive lists share.

Each game's ``archive_list`` module (a ``titan._meta.list_archives`` provider) says
which files of an install are archives and what is in them; these helpers find the
files and turn them into :class:`~titan._meta.ArchiveInfo`.
"""

from __future__ import annotations

__all__ = ["child", "files", "install_of", "listed"]

import fnmatch
from pathlib import Path
from typing import Callable, Iterable, Mapping, Optional

from titan._meta import (
    ArchiveInfo,
    Flavor,
    Installation,
    configured_install,
    flavor_config,
)
from titan.archives import identify

About = Mapping[str, str] | Callable[[Path], str]


def install_of(flavor: Flavor, config: dict) -> Optional[Installation]:
    """The install *flavor* works on, as commands run with it would find it."""
    install = configured_install(flavor.game_id, flavor_config(flavor, config))
    return install if install is not None and install.root.is_dir() else None


def files(folder: Optional[Path], *patterns: str) -> list[Path]:
    """The files in *folder* whose names match a pattern, whatever their case, by name.
    None for a folder that isn't there."""
    if folder is None or not folder.is_dir():
        return []
    wanted = [pattern.casefold() for pattern in patterns] or ["*"]
    return sorted(
        (
            path
            for path in folder.iterdir()
            if any(fnmatch.fnmatchcase(path.name.casefold(), name) for name in wanted)
            and path.is_file()
        ),
        key=lambda path: path.name.casefold(),
    )


def child(folder: Optional[Path], name: str) -> Optional[Path]:
    """The folder *name* inside *folder*, whatever its case."""
    if folder is None or not folder.is_dir():
        return None
    return next(
        (
            path
            for path in folder.iterdir()
            if path.name.casefold() == name.casefold() and path.is_dir()
        ),
        None,
    )


def listed(
    paths: Iterable[Path],
    root: Path,
    about: About = {},
    *,
    formats: Mapping[str, str] = {},
    title: Callable[[Path], str] = lambda path: path.name,
    notes: tuple[str, ...] = (),
) -> list[ArchiveInfo]:
    """The archives among *paths*. *about* says what a file holds, by its upper-case
    name; *formats* names the format of files that don't show it themselves."""
    found = []
    for path in paths:
        given = formats.get(path.name.upper())
        error = ""
        try:
            size = path.stat().st_size
            known = identify(path) if given is None else (given, 0)
        except OSError as problem:
            size, known, error = 0, ("", 0), str(problem)
        if known is None:
            continue  # not an archive, or not the kind the name promised
        # Libraries whose format is given are the only ones whose slots aren't known here.
        empty = "Empty" if not (known[1] or given or error) else ""
        inside = path.is_relative_to(root)
        what = about(path) if callable(about) else about.get(path.name.upper(), "")
        found.append(
            ArchiveInfo(
                (path.relative_to(root) if inside else path).as_posix(),
                title(path),
                path,
                known[0],
                slots=known[1],
                size=size,
                args={
                    "file": str(path),
                    "archive_format": given or "",
                    "entries": "",
                },
                notes=tuple(filter(None, (what, *notes, empty))),
                error=error,
            )
        )
    return found
