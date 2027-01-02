"""The archive an Akalabeth install has (``titan._meta.list_archives`` provider)."""

from __future__ import annotations

__all__ = ["list_archives"]

from titan._archive_list import files, install_of, listed
from titan._meta import ArchiveInfo, Flavor

_ABOUT = {"AK.DAT": "Instructions, Lord British's speeches, and two unused fonts"}


def list_archives(flavor: Flavor, config: dict) -> list[ArchiveInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    return listed(files(install.root, *_ABOUT), install.root, _ABOUT)
