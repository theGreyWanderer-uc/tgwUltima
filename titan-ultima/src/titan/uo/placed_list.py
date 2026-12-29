"""The statics of an Ultima Online client's facets (``titan._meta.list_placed`` provider): what
the map files have standing on the ground. Everything else, chests and spawners included, is
the server's, and the client has no file of it.
"""

from __future__ import annotations

__all__ = ["list_placed"]

from pathlib import Path
from typing import Optional, Sequence, Union, overload

import numpy as np

from titan._archive_list import files, install_of
from titan._meta import Flavor, PlacedSetInfo
from titan.placed import PlacedEntry, PlacedSet, Thing
from titan.uo.map import UOMap
from titan.uo.map_list import list_maps
from titan.uo.tiledata import UOTileData


class _Statics(Sequence[Thing]):
    """The statics of one kind, made one by one: a facet has up to millions."""

    def __init__(self, records: np.ndarray, rows: np.ndarray, name: str) -> None:
        self._records, self._rows, self._name = records, rows, name

    def __len__(self) -> int:
        return len(self._rows)

    @overload
    def __getitem__(self, index: int) -> Thing: ...
    @overload
    def __getitem__(self, index: slice) -> Sequence[Thing]: ...
    def __getitem__(self, index: Union[int, slice]) -> Union[Thing, Sequence[Thing]]:
        if isinstance(index, slice):
            return _Statics(self._records, self._rows[index], self._name)
        kind, x, y, z, hue, _block = self._records[self._rows[index]].tolist()
        return Thing(
            kind,
            self._name,
            (x, y, z),
            details={"hue": hue} if hue else {},
            picture=(kind, 0),
        )


def _open(client: Path, facet: int, tiledata: Optional[Path]) -> PlacedSet:
    records = UOMap.from_client(client, facet).static_records()
    order = np.argsort(records["tile_id"], kind="stable")
    kinds, firsts, counts = np.unique(
        records["tile_id"][order], return_index=True, return_counts=True
    )
    tiles = UOTileData.from_file(tiledata).statics if tiledata else []
    rows = {
        kind: order[first : first + count]
        for kind, first, count in zip(kinds.tolist(), firsts.tolist(), counts.tolist())
    }
    names = {kind: tiles[kind].singular if kind < len(tiles) else "" for kind in rows}
    lines = sorted(
        (PlacedEntry(kind, names[kind], len(rows[kind])) for kind in rows),
        key=lambda entry: (not entry.name, entry.name.casefold(), entry.index),
    )
    return PlacedSet(
        lines,
        lambda kind: _Statics(records, rows[kind], names[kind]),
        details=("hue",),
    )


def list_placed(
    flavor: Flavor, config: dict, save: Optional[Path] = None
) -> list[PlacedSetInfo]:
    """Every facet."""
    install = install_of(flavor, config)
    if install is None:
        return []
    tiledata = next(iter(files(install.root, "tiledata.mul")), None)
    found = []
    for info in list_maps(flavor, config):
        facet = int(info.args["facet"])
        statics = files(install.root, f"statics{facet}.mul")
        if statics:
            found.append(
                PlacedSetInfo(
                    info.key,
                    info.title,
                    statics[0],
                    lambda facet=facet: _open(install.root, facet, tiledata),  # type: ignore[misc]
                    pictures="objects",
                    args={"placed_map": info.key, "numbers": ""},
                    notes=(statics[0].name,),
                )
            )
    return found
