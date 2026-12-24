"""Rebuild where everything is in a Dungeon Siege map.

A map stores no world coordinates. Each region lists terrain nodes and which door
of one meets which door of another (``terrain_nodes/nodes.gas``); pairs across a
region border are in both regions' ``editor/stitch_helper.gas``. Starting from one
node, each door pair fixes the next node's position, until the whole map is placed.

Every pair not needed for that is a check: the two doors should meet where they
were placed. :class:`WorldLayout` reports how far apart they are.

Coordinates are right-handed and Y-up, in metres, turned so that north (each
region's ``editor/hotpoints.gas`` says which way that is) is -Z and east is +X.
"""

from __future__ import annotations

__all__ = [
    "DoorLink",
    "MapRegion",
    "SiegeMap",
    "TerrainNode",
    "WorldLayout",
    "repeat_edges",
    "solve_layout",
    "spread_groups",
]

from collections import defaultdict, deque
from dataclasses import dataclass, field, replace
from typing import Iterable, Optional

import numpy as np

from titan.dungeon_siege.asp import AspMesh, parse_asp
from titan.dungeon_siege.gas import GasSection, parse_gas
from titan.dungeon_siege.objects import PlacedObject, TemplateSet, read_objects
from titan.dungeon_siege.sno import SnoMesh, parse_sno
from titan.dungeon_siege.tank import TankSet
from titan.errors import InvalidDataError

_TURN = np.diag([-1.0, 1.0, -1.0, 1.0])
"""Half a turn about Y: two doors that meet face opposite ways."""
_BOX = [(i, j, k) for i in (0, 1) for j in (0, 1) for k in (0, 1)]


@dataclass(frozen=True)
class TerrainNode:
    """One placed terrain piece."""

    guid: int
    region: str
    mesh: str
    """SNO name without folder or extension."""
    texture_set: str
    """What ``_xxx_`` in the mesh's texture names stands for (``"grs01"``)."""


@dataclass(frozen=True)
class DoorLink:
    """Door *door* of node *node* meets door *far_door* of node *far_node*."""

    node: int
    door: int
    far_node: int
    far_door: int


@dataclass
class MapRegion:
    """One region as its files give it."""

    name: str
    description: str = ""
    anchor: int = 0
    """The node :attr:`north` is relative to."""
    north: Optional[tuple[float, float, float]] = None
    nodes: dict[int, TerrainNode] = field(default_factory=dict)
    links: list[DoorLink] = field(default_factory=list)
    stitches: dict[str, dict[int, tuple[int, int]]] = field(default_factory=dict)
    """Neighbour region -> pair id -> this side's ``(node, door)``."""


def _number(text: str) -> int:
    """A GAS integer: ``0x1F`` or decimal."""
    try:
        return int(text.strip(), 0)
    except ValueError as error:
        raise InvalidDataError(f"GAS: expected a number, got {text!r}") from error


class SiegeMap:
    """A map and the resources it draws on, read from a :class:`TankSet`."""

    def __init__(self, files: TankSet, name: str) -> None:
        self.files = files
        self.name = name.lower()
        self.root = f"world/maps/{self.name}/"
        if self.root + "main.gas" not in files:
            raise InvalidDataError(f"no map called {name!r} in these tanks")
        self._meshes: dict[str, Optional[SnoMesh]] = {}
        self._models: dict[str, Optional[AspMesh]] = {}
        self._paths = {
            path.rsplit("/", 1)[-1]: path
            for path in files
            if path.endswith((".sno", ".asp"))
        }

    def region_names(self) -> list[str]:
        prefix = self.root + "regions/"
        return sorted(
            path[len(prefix) : -len("/main.gas")]
            for path in self.files
            if path.startswith(prefix)
            and path.endswith("/main.gas")
            and path.count("/") == prefix.count("/") + 1
        )

    def description(self, region: str) -> str:
        """What the region's designers called it, without reading its terrain."""
        about = self._gas(f"{self.root}regions/{region}/main.gas").section("region")
        return about.get("description") if about else ""

    def _gas(self, path: str) -> GasSection:
        return parse_gas(self.files.read(path)) if path in self.files else GasSection()

    def region(self, name: str) -> MapRegion:
        """Read one region's terrain; :class:`InvalidDataError` if there is none."""
        folder = f"{self.root}regions/{name.lower()}/"
        node_list = self._gas(folder + "terrain_nodes/nodes.gas").section(
            "siege_node_list"
        )
        if node_list is None:
            raise InvalidDataError(f"map {self.name}: no region {name!r} with terrain")
        region = MapRegion(
            name.lower(),
            self.description(name.lower()),
            _number(node_list.get("targetnode", "0")),
        )

        index = self._gas(folder + "index/node_mesh_index.gas").section(
            "node_mesh_index"
        )
        meshes = {
            _number(key): value.strip().lower()
            for key, value in (index.attributes if index else ())
        }
        for item in node_list.sections(type="snode"):
            guid = _number(item.get("guid"))
            mesh_id = _number(item.get("mesh_guid"))
            region.nodes[guid] = TerrainNode(
                guid,
                region.name,
                meshes.get(mesh_id, f"0x{mesh_id:08x}"),
                item.get("texsetabbr").lower(),
            )
            for door in item.sections("door*"):
                far = _number(door.get("farguid", "0"))
                if far:
                    region.links.append(
                        DoorLink(
                            guid,
                            _number(door.get("id")),
                            far,
                            _number(door.get("fardoor")),
                        )
                    )

        stitching = self._gas(folder + "editor/stitch_helper.gas").section(
            "stitch_helper_data"
        )
        for item in stitching.sections(type="stitch_editor") if stitching else ():
            ids = item.section("node_ids")
            side = region.stitches.setdefault(item.get("dest_region").lower(), {})
            for pair, value in ids.attributes if ids else ():
                node, _, door = value.partition(",")
                side[_number(pair)] = (_number(node), _number(door))

        region.north = self._north(folder)
        return region

    def _north(self, folder: str) -> Optional[tuple[float, float, float]]:
        names = self._gas(self.root + "info/hotpoints.gas").section("hotpoints")
        north = names.section("north") if names else None
        points = self._gas(folder + "editor/hotpoints.gas").section("hotpoints")
        if north is None or points is None:
            return None
        wanted = _number(north.get("id"))
        for item in points.sections(type="hotpoint_directional"):
            if _number(item.get("id", "0")) == wanted:
                x, y, z = (float(part) for part in item.get("direction").split(","))
                return x, y, z
        return None

    def mesh(self, name: str) -> Optional[SnoMesh]:
        """The terrain mesh called *name*, or ``None`` when no tank has it."""
        if name not in self._meshes:
            path = self._paths.get(name + ".sno")
            self._meshes[name] = (
                parse_sno(self.files.read(path), path) if path else None
            )
        return self._meshes[name]

    def model(self, name: str) -> Optional[AspMesh]:
        """The object model called *name*, or ``None`` when no tank has it."""
        if name not in self._models:
            path = self._paths.get(name + ".asp")
            self._models[name] = (
                parse_asp(self.files.read(path), path) if path else None
            )
        return self._models[name]

    def objects(self, region: str, templates: TemplateSet) -> list[PlacedObject]:
        """The scenery standing in *region*."""
        folder = f"{self.root}regions/{region.lower()}"
        return read_objects(self.files, folder, templates)


@dataclass(frozen=True)
class WorldLayout:
    """Where :func:`solve_layout` put the nodes."""

    transforms: dict[int, np.ndarray]
    """Node -> 4x4 matrix from the node's coordinates to its group's."""
    groups: tuple[frozenset[str], ...]
    """Regions that connect to each other, largest first. Each group has its own
    coordinates: the map doesn't say where one is relative to another. See
    :func:`spread_groups`."""
    group_of: dict[int, int]
    """Node -> index in :attr:`groups`."""
    wraps: tuple[np.ndarray, ...]
    """For a world that repeats (walk far enough east and you return from the west):
    the offsets between its copies, at most one east-west and one north-south."""
    unplaced: tuple[int, ...]
    """Nodes whose mesh is missing."""
    links_checked: int
    """Door pairs compared, every one in the map."""
    mismatched: tuple[tuple[DoorLink, float], ...]
    """Pairs whose doors end up further apart than the tolerance, in metres, also
    after allowing for :attr:`wraps`. Dungeon passages that couldn't exist in real
    space do this; the game never loads both ends at once."""
    dangling: int
    """Door pairs that name a node, door or stitch the map doesn't have."""


def _stitch_links(regions: dict[str, MapRegion]) -> tuple[list[DoorLink], int]:
    links, dangling = [], 0
    for region in regions.values():
        for other, side in region.stitches.items():
            if other not in regions:
                continue  # not loaded: nothing to join
            far_side = regions[other].stitches.get(region.name, {})
            for pair, (node, door) in side.items():
                if pair not in far_side:
                    dangling += 1
                elif region.name < other:  # each pair is listed on both sides
                    links.append(DoorLink(node, door, *far_side[pair]))
    return links, dangling


class _Links:
    """Door pairs as arrays, with each distinct join worked out once."""

    def __init__(
        self, links: list[DoorLink], nodes: dict[int, TerrainNode], siege_map: SiegeMap
    ) -> None:
        self.links: list[DoorLink] = []
        self.dangling = 0
        self.steps: list[np.ndarray] = []
        """The far node's matrix in the near node's coordinates."""
        near_doors, far_doors = [], []
        joins: dict[tuple[str, int, str, int], Optional[tuple]] = {}
        for link in links:
            near, far = nodes.get(link.node), nodes.get(link.far_node)
            if near is None or far is None:
                self.dangling += 1
                continue
            key = (near.mesh, link.door, far.mesh, link.far_door)
            if key not in joins:
                joins[key] = self._join(siege_map, key)
            join = joins[key]
            if join is None:
                self.dangling += 1
                continue
            self.links.append(link)
            self.steps.append(join[0])
            near_doors.append(join[1])
            far_doors.append(join[2])
        self.near_doors = np.array(near_doors).reshape(-1, 4)
        self.far_doors = np.array(far_doors).reshape(-1, 4)

    @staticmethod
    def _join(siege_map: SiegeMap, key: tuple[str, int, str, int]) -> Optional[tuple]:
        near, far = siege_map.mesh(key[0]), siege_map.mesh(key[2])
        if not near or not far or key[1] not in near.doors or key[3] not in far.doors:
            return None
        here, there = near.doors[key[1]], far.doors[key[3]]
        return here @ _TURN @ np.linalg.inv(there), here[:, 3], there[:, 3]

    def gaps(self, transforms: dict[int, np.ndarray]) -> np.ndarray:
        """``(n, 3)``: from each near door to the far door it should meet."""
        if not self.links:
            return np.zeros((0, 3))
        near = np.array([transforms[link.node] for link in self.links])
        far = np.array([transforms[link.far_node] for link in self.links])
        here = np.einsum("nij,nj->ni", near, self.near_doors)
        there = np.einsum("nij,nj->ni", far, self.far_doors)
        return (there - here)[:, :3]


def _walk(
    starts: Iterable[int], edges: dict[int, list[tuple[int, np.ndarray]]]
) -> list[dict[int, np.ndarray]]:
    """Connected groups of keys, each placed relative to the first one reached."""
    seen: set[int] = set()
    groups = []
    for start in starts:
        if start in seen:
            continue
        placed = {start: np.eye(4)}
        queue = deque([start])
        while queue:
            current = queue.popleft()
            for far, step in edges.get(current, ()):
                if far not in placed:
                    placed[far] = placed[current] @ step
                    queue.append(far)
        seen.update(placed)
        groups.append(placed)
    return groups


def _edges(
    items: Iterable[tuple[int, int, np.ndarray]],
) -> dict[int, list[tuple[int, np.ndarray]]]:
    found: dict[int, list[tuple[int, np.ndarray]]] = defaultdict(list)
    for near, far, step in items:
        found[near].append((far, step))
        found[far].append((near, np.linalg.inv(step)))
    return found


def solve_layout(
    siege_map: SiegeMap,
    regions: Iterable[MapRegion],
    *,
    corner: str = "",
    tolerance: float = 0.05,
) -> WorldLayout:
    """Place every node of *regions* by walking the door pairs.

    Regions are put together one by one and then joined, so one is never torn
    apart by an impossible connection elsewhere. In a world that repeats, *corner*
    names the region to show at the northwest; without it, where the world is cut
    open depends on where the walk started.
    """
    by_name = {region.name: region for region in regions}
    nodes = {guid: node for r in by_name.values() for guid, node in r.nodes.items()}
    present = [guid for guid, n in nodes.items() if siege_map.mesh(n.mesh) is not None]

    inner = _Links([x for r in by_name.values() for x in r.links], nodes, siege_map)
    stitched, dangling = _stitch_links(by_name)
    outer = _Links(stitched, nodes, siege_map)

    # Each region (or each separate part of one) is one rigid piece.
    wanted = set(present)
    starts = [r.anchor for r in by_name.values() if r.anchor in wanted] + present
    pieces = _walk(
        starts,
        _edges((x.node, x.far_node, s) for x, s in zip(inner.links, inner.steps)),
    )
    piece_of = {guid: i for i, piece in enumerate(pieces) for guid in piece}
    joins = []
    for link, step in zip(outer.links, outer.steps):
        near, far = piece_of[link.node], piece_of[link.far_node]
        if near != far:
            offset = (
                pieces[near][link.node]
                @ step
                @ np.linalg.inv(pieces[far][link.far_node])
            )
            joins.append((near, far, offset))
    worlds = _walk(range(len(pieces)), _edges(joins))
    worlds.sort(key=lambda world: -sum(len(pieces[i]) for i in world))

    for world in worlds:
        turn = _north_up(by_name.values(), pieces, piece_of, world)
        for index in world:
            world[index] = turn @ world[index]

    def place() -> dict[int, np.ndarray]:
        return {
            guid: offset @ local
            for world in worlds
            for index, offset in world.items()
            for guid, local in pieces[index].items()
        }

    transforms = place()
    wraps = _find_wraps(outer.gaps(transforms), tolerance)
    if corner in by_name and by_name[corner].anchor in piece_of and wraps:
        _cut_open(worlds, pieces, piece_of[by_name[corner].anchor], wraps)
        transforms = place()

    mismatched = []
    for table in (inner, outer):
        gaps = table.gaps(transforms)
        if wraps and len(gaps):
            base = np.array([wrap[[0, 2]] for wrap in wraps]).T
            turns = np.rint(np.linalg.lstsq(base, gaps[:, [0, 2]].T, rcond=None)[0])
            gaps = gaps - turns.T @ np.array(wraps)
        sizes = np.linalg.norm(gaps, axis=1)
        mismatched += [
            (table.links[i], float(sizes[i])) for i in np.flatnonzero(sizes > tolerance)
        ]
    mismatched.sort(key=lambda item: -item[1])
    return WorldLayout(
        transforms,
        tuple(
            frozenset(nodes[guid].region for i in world for guid in pieces[i])
            for world in worlds
        ),
        {
            guid: n
            for n, world in enumerate(worlds)
            for i in world
            for guid in pieces[i]
        },
        wraps,
        tuple(guid for guid in nodes if guid not in transforms),
        len(inner.links) + len(outer.links),
        tuple(mismatched),
        dangling + inner.dangling + outer.dangling,
    )


def _corners(
    siege_map: SiegeMap, layout: WorldLayout, node: TerrainNode
) -> Optional[np.ndarray]:
    """``(8, 3)``: the placed corners of the node's box; ``None`` if it has no mesh."""
    mesh = siege_map.mesh(node.mesh)
    if mesh is None or not len(mesh.positions) or node.guid not in layout.transforms:
        return None
    ends = np.array([mesh.positions.min(axis=0), mesh.positions.max(axis=0)])
    box = np.array([[*ends[[i, j, k], [0, 1, 2]], 1.0] for i, j, k in _BOX])
    return (box @ layout.transforms[node.guid].T)[:, :3]


def repeat_edges(
    siege_map: SiegeMap,
    layout: WorldLayout,
    nodes: Iterable[TerrainNode],
    depth: float,
) -> tuple[WorldLayout, list[TerrainNode], dict[int, int]]:
    """Continue a world that repeats north to south past where it was cut.

    The nodes within *depth* metres of the north edge are placed again south of the
    south edge, and the other way round. Returns the layout with the copies, the
    copies, and the node each is of. There are none if the world doesn't repeat.
    """
    wrap = next((w for w in layout.wraps if abs(w[2]) > abs(w[0])), None)
    boxes = {node: _corners(siege_map, layout, node) for node in nodes}
    spans = {
        node: (box[:, 2].min(), box[:, 2].max())
        for node, box in boxes.items()
        if box is not None
    }
    if wrap is None or not spans:
        return layout, [], {}
    north = min(low for low, _ in spans.values()) + depth
    south = max(high for _, high in spans.values()) - depth
    transforms, group_of = dict(layout.transforms), dict(layout.group_of)
    copies, source = [], {}
    for node, (low, high) in spans.items():
        for wanted, offset, mark in ((low < north, wrap, 1), (high > south, -wrap, 2)):
            if not wanted:
                continue
            guid = node.guid + (mark << 32)  # the map's own numbers have 32 bits
            shift = np.eye(4)
            shift[:3, 3] = offset
            transforms[guid] = shift @ layout.transforms[node.guid]
            group_of[guid] = layout.group_of[node.guid]
            source[guid] = node.guid
            copies.append(replace(node, guid=guid))
    return replace(layout, transforms=transforms, group_of=group_of), copies, source


def spread_groups(
    siege_map: SiegeMap,
    layout: WorldLayout,
    nodes: Iterable[TerrainNode],
    gap: float = 40.0,
) -> WorldLayout:
    """Move the groups apart, in rows, so they can share one picture.

    They are ordered by region name with *gap* metres between. The distances this
    makes between groups mean nothing; within a group nothing changes.
    """
    if len(layout.groups) < 2:
        return layout
    corners: dict[int, list[np.ndarray]] = defaultdict(list)
    for node in nodes:
        placed = _corners(siege_map, layout, node)
        if placed is not None:
            corners[layout.group_of[node.guid]].append(placed)
    boxes = {
        group: (np.min(np.concatenate(points), 0), np.max(np.concatenate(points), 0))
        for group, points in corners.items()
    }
    sizes = {group: high - low + gap for group, (low, high) in boxes.items()}
    widest = max(size[0] for size in sizes.values())
    row = max(widest, sum(size[0] * size[2] for size in sizes.values()) ** 0.5 * 1.3)
    x = z = depth = 0.0
    shifts: dict[int, np.ndarray] = {}
    for group in sorted(boxes, key=lambda group: (min(layout.groups[group]), group)):
        if x and x + sizes[group][0] > row:
            x, z, depth = 0.0, z + depth, 0.0
        shifts[group] = np.eye(4)
        shifts[group][:3, 3] = np.array([x, 0.0, z]) - boxes[group][0]
        x, depth = x + sizes[group][0], max(depth, sizes[group][2])
    still = np.eye(4)
    return replace(
        layout,
        transforms={
            guid: shifts.get(layout.group_of[guid], still) @ matrix
            for guid, matrix in layout.transforms.items()
        },
    )


def _find_wraps(gaps: np.ndarray, tolerance: float) -> tuple[np.ndarray, ...]:
    """The offsets a repeating world closes with: the same level, straight east or
    south, and shared by many door pairs (a stray dungeon link is one or two)."""
    level = gaps[np.abs(gaps[:, 1]) < tolerance] if len(gaps) else gaps
    wraps = []
    for along, across in ((0, 2), (2, 0)):
        straight = level[
            (np.abs(level[:, along]) > 1)
            & (np.abs(level[:, across]) < np.abs(level[:, along]) * 0.01)
        ]
        if not len(straight):
            continue
        straight = straight * np.sign(straight[:, [along]])
        _, which, counts = np.unique(
            np.rint(straight), axis=0, return_inverse=True, return_counts=True
        )
        if counts.max() >= 20:
            wraps.append(straight[which.ravel() == counts.argmax()].mean(axis=0))
    return tuple(wraps)


def _cut_open(
    worlds: list[dict[int, np.ndarray]],
    pieces: list[dict[int, np.ndarray]],
    corner: int,
    wraps: tuple[np.ndarray, ...],
) -> None:
    """Move each piece to the copy of the world whose northwest is piece *corner*."""
    world = next(world for world in worlds if corner in world)

    def middle(index: int) -> np.ndarray:
        points = np.array([matrix[:, 3] for matrix in pieces[index].values()])
        return (world[index] @ points.mean(axis=0))[:3]

    start = middle(corner)
    base = np.array([wrap[[0, 2]] for wrap in wraps]).T
    for index in world:
        offset = (middle(index) - start)[[0, 2]]
        # A little slack keeps the corner's whole row and column together.
        turns = np.floor(np.linalg.lstsq(base, offset, rcond=None)[0] + 0.075)
        shift = np.eye(4)
        shift[:3, 3] = -turns @ np.array(wraps)
        world[index] = shift @ world[index]


def _north_up(
    regions: Iterable[MapRegion],
    pieces: list[dict[int, np.ndarray]],
    piece_of: dict[int, int],
    world: dict[int, np.ndarray],
) -> np.ndarray:
    """The turn about Y that points north at -Z. Regions can disagree (a dungeon is
    often drawn turned round), so this is the direction the most terrain agrees on."""
    votes: dict[tuple[int, int], list[np.ndarray]] = defaultdict(list)
    for region in regions:
        index = piece_of.get(region.anchor)
        if region.north is None or index not in world:
            continue
        frame = world[index] @ pieces[index][region.anchor]
        x, _, z = frame[:3, :3] @ np.asarray(region.north)
        length = float(np.hypot(x, z))
        if length > 1e-6:
            heading = np.array([x, z]) / length
            key = (round(heading[0] * 10), round(heading[1] * 10))
            votes[key] += [heading] * len(region.nodes)
    if not votes:
        return np.eye(4)
    x, z = np.mean(max(votes.values(), key=len), axis=0)
    x, z = np.array([x, z]) / np.hypot(x, z)
    turn = np.eye(4)
    turn[0, 0] = turn[2, 2] = -z
    turn[0, 2], turn[2, 0] = x, -x
    return turn
