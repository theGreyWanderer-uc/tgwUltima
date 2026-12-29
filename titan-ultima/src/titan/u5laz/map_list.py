"""The maps an Ultima V: Lazarus flavor has (``titan._meta.list_maps`` provider)."""

from __future__ import annotations

__all__ = ["MAP_COMMAND", "MAP_OPTIONS", "list_maps"]

from titan._meta import Flavor, MapInfo, configured_install, flavor_config
from titan.errors import TitanError

MAP_COMMAND = ("u5laz", "map-render")
MAP_OPTIONS = ("resolution", "view", "objects")
_NOTES = {"underworld": ("Separate caves, placed side by side",)}


def list_maps(flavor: Flavor, config: dict) -> list[MapInfo]:
    """The overworld and the Underworld whole, then every region. Each map leaves out the
    option that chooses the other kind (a region wins over a layer)."""
    from titan.u5laz.maps import LAYERS, LazarusMap

    install = configured_install("u5laz", flavor_config(flavor, config))
    if install is None:
        return []
    try:
        with LazarusMap(install) as lazarus:
            regions = lazarus.regions()
    except (OSError, TitanError):
        return []
    maps = [
        MapInfo(
            layer,
            layer.capitalize(),
            {"layer": layer, "region": ""},
            _NOTES.get(layer, ()),
        )
        for layer in LAYERS
        if any(region.layer == layer for region in regions)
    ]
    maps += [
        MapInfo(
            f"region:{region.name}",
            f"{region.name}: {region.title}" if region.title else region.name,
            {"region": region.name, "layer": ""},
        )
        for region in regions
    ]
    return maps
