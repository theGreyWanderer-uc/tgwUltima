"""The archives an Underworld II flavor has (``titan._meta.list_archives``
provider): the ARK files in its ``DATA`` folder."""

from __future__ import annotations

__all__ = ["list_archives"]

from titan._archive_list import child, files, install_of, listed
from titan._meta import ArchiveInfo, Flavor

_ABOUT = {
    "LEV.ARK": "Levels",
    "CNV.ARK": "Conversations",
    "SCD.ARK": "Scheduled events",
    "BYT.ARK": "Full-screen pictures",
}


def list_archives(flavor: Flavor, config: dict) -> list[ArchiveInfo]:
    install = install_of(flavor, config)
    if install is None:
        return []
    return listed(files(child(install.root, "DATA"), "*.ark"), install.root, _ABOUT)
