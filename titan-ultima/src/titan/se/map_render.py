"""Draw the maps of Savage Empire: the ground, and the things and people on it.

The game stacks what is on a square as Ultima VI does (:mod:`titan.u6.map_layers`), with people
on top of the other things there. Everything is drawn as if it were lit and seen from everywhere:
the game's darkness and what walls hide aren't.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, Optional

from PIL import Image

from titan.se.actor import SavageActor, parse_savage_actors
from titan.se.game_profile import SE_PROFILE, resolve_savage_directory
from titan.se.palette import build_savage_palette
from titan.se.placed_list import EGG_OBJ_N
from titan.u6.map import DUNGEON_LEVELS, U6Chunks, U6Map, render_tile_grid
from titan.u6.map_layers import build_u6_object_stacks
from titan.u6.object import U6Object, U6WorldObjects, read_basetile
from titan.u6.palette import U6Palette
from titan.u6.tile import TILE_DIM, U6AnimData, U6Tiles
from titan.u6.tileflag import U6TileFlags

__all__ = ["SavageMapRenderer"]

Region = tuple[int, int, int, int]
_DRAGGED_UNDER = 0x10
"""Among an actor's movement flags: it's out of sight, below the ground."""


def _standing(actors: list[SavageActor]) -> Iterator[U6Object]:
    """Those on the map as things to draw."""
    for actor in actors:
        hidden = actor.is_dead or actor.movement_flags & _DRAGGED_UNDER
        if actor.is_active and not hidden:
            yield U6Object(
                0, actor.x, actor.y, actor.z, actor.obj_n, actor.frame_n, 0, 0
            )


@dataclass
class SavageMapRenderer:
    """The files a map is drawn with."""

    folder: Path
    tiles: U6Tiles
    palette: U6Palette
    chunks: U6Chunks
    world_map: U6Map
    animdata: U6AnimData

    @classmethod
    def from_directory(
        cls, gamedir: str | Path, *, palette: Optional[str | Path] = None
    ) -> SavageMapRenderer:
        """From ``SAVAGE`` or the folder it's in."""
        folder = resolve_savage_directory(gamedir)
        stored = folder / "MAP"
        return cls(
            folder,
            U6Tiles.from_directory(folder, profile=SE_PROFILE),
            U6Palette.from_file(
                Path(palette).expanduser()
                if palette
                else folder / SE_PROFILE.palette_filename
            ),
            U6Chunks.from_file(folder / "CHUNKS"),
            U6Map.parse(
                stored.read_bytes()
                if stored.is_file()
                else SE_PROFILE.read_resource(folder, "LZMAP")
            ),
            U6AnimData.from_file(folder / "ANIMDATA"),
        )

    def _things(
        self, dungeon: Optional[int], objects: bool, actors: bool, save: Optional[Path]
    ) -> list[U6Object]:
        if not (objects or actors):
            return []
        if save is not None:
            world = U6WorldObjects.from_savegame(save.expanduser())
        else:
            world = U6WorldObjects.from_directory(self.folder, profile=SE_PROFILE)
        level = 0 if dungeon is None else dungeon + 1
        found: list[U6Object] = []
        if actors:  # the first on a square is on top
            people = _standing(parse_savage_actors(world.objlist_tail))
            found += [person for person in people if person.z == level]
        if objects:
            found += (
                world.iter_surface() if dungeon is None else world.iter_dungeon(dungeon)
            )
        return found

    def render_map(
        self,
        *,
        region: Optional[Region] = None,
        dungeon: Optional[int] = None,
        tick: int = 0,
        palette_tick: int = 0,
        objects: bool = False,
        actors: bool = False,
        save: Optional[Path] = None,
        show_invisible: bool = False,
    ) -> Image.Image:
        """The surface or an underground level, or *region* of it: x, y, width and height in
        tiles. Things and people are a new game's, or those of *save*. *show_invisible* also
        draws eggs, and what else the game hides."""
        if dungeon is not None and not 0 <= dungeon < DUNGEON_LEVELS:
            raise ValueError(
                f"Savage Empire's underground levels are 0 to {DUNGEON_LEVELS - 1}"
            )
        grid = (
            self.world_map.build_surface_grid(self.chunks)
            if dungeon is None
            else self.world_map.build_dungeon_grid(dungeon, self.chunks)
        )
        height, width = grid.shape
        left, top, wide, high = area = region or (0, 0, width, height)
        if min(left, top) < 0 or min(wide, high) <= 0:
            raise ValueError("a region needs a place on the map and a size")
        if left + wide > width or top + high > height:
            raise ValueError(f"the region goes beyond the {width}x{height} map")
        palette = build_savage_palette(self.palette, palette_tick)
        image = render_tile_grid(
            grid, self.tiles, palette, region=area, animdata=self.animdata, tick=tick
        )
        things = self._things(dungeon, objects, actors, save)
        if not things:
            return image
        stacks = build_u6_object_stacks(
            things,
            read_basetile(self.folder / "BASETILE"),
            U6TileFlags.from_file(self.folder / "TILEFLAG"),
            bounds=area,
            show_invisible=show_invisible,
            num_tiles=self.tiles.num_tiles,
            egg=EGG_OBJ_N,
        )
        drawn: dict[tuple[int, bool], Image.Image] = {}

        def picture(tile: int, masked: bool) -> Image.Image:
            shown = self.animdata.resolve_tile(tile, tick)
            key = shown, masked
            if key not in drawn:
                drawn[key] = self.tiles.to_pil_image(shown, palette, transparent=masked)
            return drawn[key]

        for (x, y, _level), stack in stacks.items():
            place = (x - left) * TILE_DIM, (y - top) * TILE_DIM
            if stack.background is not None:  # instead of the ground
                image.paste(picture(stack.background.tile_num, False), place)
            for cell in stack.overlays:
                tile = picture(cell.tile_num, True)
                image.paste(tile, place, tile)
        return image
