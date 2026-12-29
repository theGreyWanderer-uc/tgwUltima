"""The archives an Ultima VI flavor has (``titan._meta.list_archives`` provider):
its libraries. The VGA pictures are libraries too, compressed as a whole."""

from __future__ import annotations

__all__ = ["list_archives"]

from pathlib import Path

from titan._archive_list import files, install_of, listed
from titan._meta import ArchiveInfo, Flavor

_LIBRARIES = {
    "CONVERSE.A": "Conversations",
    "CONVERSE.B": "Conversations",
    "PORTRAIT.A": "Portraits",
    "PORTRAIT.B": "Portraits",
    "PORTRAIT.Z": "Portraits",
    "BOOK.DAT": "Books and signs",
}
"""Libraries without a mark of their own, so their format is given."""


def _about(path: Path) -> str:
    if path.suffix.upper() == ".SHP":
        return "Pictures"
    if path.suffix.upper() == ".PTR":
        return "Mouse pointers"
    return _LIBRARIES.get(path.name.upper(), "")


def list_archives(flavor: Flavor, config: dict) -> list[ArchiveInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    formats = {
        name: "library16" if name == "BOOK.DAT" else "library" for name in _LIBRARIES
    }
    found = [*files(install.root, *_LIBRARIES), *files(install.root, "*.shp", "*.ptr")]
    return listed(found, install.root, _about, formats=formats)
