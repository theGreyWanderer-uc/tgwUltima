"""The archives an Ultima V: Lazarus flavor has (``titan._meta.list_archives``
provider): Lazarus's tanks, then those of the Dungeon Siege it runs on."""

from __future__ import annotations

__all__ = ["list_archives"]

from titan._archive_list import child, files, install_of, listed
from titan._meta import ArchiveInfo, Flavor

_TANKS = ("*.dsres", "*.dsmap")


def list_archives(flavor: Flavor, config: dict) -> list[ArchiveInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    lazarus = child(install.resources.get("lazarus"), "resources")
    found = listed(files(lazarus, *_TANKS), install.root, notes=("Lazarus",))
    for name in ("resources", "maps"):
        folder = child(install.root, name)
        found += listed(files(folder, *_TANKS), install.root, notes=("Dungeon Siege",))
    return found
