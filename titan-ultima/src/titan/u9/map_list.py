"""The maps an Ultima IX flavor has (``titan._meta.list_maps`` provider).

Each region is a ``static/terrain.N`` height map, with its ``fixed.N`` objects.
"""

from __future__ import annotations

__all__ = ["MAP_COMMAND", "MAP_OPTIONS", "list_maps", "region_name"]

from titan._meta import Flavor, MapInfo, configured_install, flavor_config

MAP_COMMAND = ("u9", "map-render")
MAP_OPTIONS = ("resolution", "hillshade", "water", "objects")


def region_name(region_id: int) -> tuple[str, tuple[str, ...]]:
    """A region's title and notes, from titan's catalogue of the shipped maps."""
    from titan.u9.save_wording import describe_u9_browser_map

    known = describe_u9_browser_map(region_id)
    number = f"Region {region_id}"
    title = str(known.get("player_name", known["name"])).strip()
    notes = [number]  # what the files, commands and other titan output call it
    if title == f"Map {region_id}":  # the catalogue has no name for it either
        title, notes = number, []
    if known["development"]:
        notes.append("Development/test map")
    elif known["category"] == "unresolved":
        notes.append("Unclear if the game uses it")
    return title, tuple(notes)


def list_maps(flavor: Flavor, config: dict) -> list[MapInfo]:
    """Every region with a terrain file in the flavor's STATIC folder."""
    from titan.u9.map_atlas import U9MapAtlasError, discover_region_files

    install = configured_install("u9", flavor_config(flavor, config))
    static = install.resources.get("static") if install else None
    if static is None or not static.is_dir():
        return []
    try:
        regions = discover_region_files(static)
    except (OSError, U9MapAtlasError):
        return []
    maps = []
    for region in regions:
        args = {"terrain": str(region.terrain_path)}
        if region.fixed_path is not None:
            args["fixed"] = str(region.fixed_path)
        title, notes = region_name(region.region_id)
        maps.append(MapInfo(f"region:{region.region_id}", title, args, notes))
    return maps
