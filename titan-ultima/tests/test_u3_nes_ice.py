"""The snow and ice of Ambrosia, over made-up terrain: Serpent Isle's own isn't needed."""

from __future__ import annotations

import random

import pytest

from titan.u3 import u3_nes_ice as ice
from titan.u3 import u3_nes_ice_tops as tops
from titan.u3 import u3_nes_sosaria as lands
from titan.u7.map import C_NUM_CHUNKS

SNOW, SEA = 31, 6  # shapes of the ground
ICE_EDGE, FIR = 234, 238
FIRST_SNOW = next(iter(ice.SNOW))


def _definition(shape: int, objects: dict[tuple[int, int], tuple[int, int]]) -> dict:
    cells = []
    for index in range(256):
        x, y = index % 16, index // 16
        what, frame = objects.get((x, y), (shape, 0))
        kind = "flat" if what < 150 else "rle"
        cells.append(
            {"index": index, "x": x, "y": y, "shape": what, "frame": frame}
            | {"kind": kind}
        )
    return {"cells": cells}


def _foot(sides: str) -> dict[tuple[int, int], tuple[int, int]]:
    """Rock along the sides, and one piece farther out."""
    ends = (3, 7, 11, 15)
    if sides.islower():
        return {(15 if "e" in sides else 3, 15 if "s" in sides else 3): (168, 0)}
    rock = {}
    for side in sides:
        for at in ends:
            tile = {"N": (at, 3), "S": (at, 15), "W": (3, at), "E": (15, at)}[side]
            rock[tile] = (168, 1)
    rock[(7, 7)] = (236, 2)
    return rock


@pytest.fixture
def definitions() -> list[dict]:
    """As many as Serpent Isle has, with those that the ice is built of."""
    made = [_definition(SNOW, {})] * 3072
    for coast in {c for weights in ice.COAST.values() for c in weights}:
        made[coast] = _definition(SEA, {(3, 3): (ICE_EDGE, 0)})
    for sides, feet in ice.FOOT.items():
        for foot in feet:
            made[foot] = _definition(SNOW, _foot(sides))
    return made


def _objects(definition: dict) -> dict[tuple[int, int], tuple[int, int]]:
    return {
        (cell["x"], cell["y"]): (cell["shape"], cell["frame"])
        for cell in definition["cells"]
        if cell["shape"] >= 150
    }


def _blocks(fill: int = 0x0) -> list[list[int]]:
    return [[fill] * 64 for _ in range(64)]


def test_only_ambrosia_lies_under_snow() -> None:
    assert [key for key, land in lands.LANDS.items() if land.ice] == ["ambrosia"]


def test_there_is_a_coast_for_every_way_ice_can_meet_water() -> None:
    corners = {
        tuple(bool(number >> bit & 1) for bit in range(4)) for number in range(1, 15)
    }
    opposite = {(True, False, False, True), (False, True, True, False)}
    assert set(ice.COAST) == corners - opposite
    known = [coast for weights in ice.COAST.values() for coast in weights]
    assert len(known) == len(set(known))  # a chunk has only one set of corners
    for corner, weights in ice.ROCKY_COAST.items():
        assert set(weights) <= set(ice.COAST[corner])
    assert set(ice.CLOSED) <= set(known)


def test_neighbouring_coasts_agree_on_the_corners_they_share(definitions) -> None:
    blocks = _blocks(0x3)
    for x, y in ((10, 10), (11, 10), (11, 11), (20, 20), (22, 20), (21, 21), (40, 5)):
        blocks[y][x] = 0x0
    rows, _, report = ice.build_ice_land(blocks, definitions, seed=1)
    corners = {c: key for key, weights in ice.COAST.items() for c in weights}
    corners |= {sea: (False,) * 4 for sea in ice.SEA}
    corners |= {snow: (True,) * 4 for snow in ice.PLAIN}
    for y in range(C_NUM_CHUNKS - 1):
        for x in range(C_NUM_CHUNKS - 1):
            nw, ne, sw, se = corners[rows[y][x]]
            assert (ne, se) == corners[rows[y][x + 1]][::2], (x, y)
            assert (sw, se) == corners[rows[y + 1][x]][:2], (x, y)
    assert report["ground_chunks"]["plain"] == 7 * 9
    assert report["ground_chunks"]["coast"] and not report["derived_definitions"]


def test_mountains_are_a_ridge_around_their_tops(definitions) -> None:
    blocks = _blocks()
    for x, y in ((30, 30), (31, 30), (30, 31)):  # an L, for the inner corner
        blocks[y][x] = 0x4
    rows, fixed, report = ice.build_ice_land(blocks, definitions, seed=1)

    signs = dict.fromkeys(ice._RIDGE_ACROSS, "-") | dict.fromkeys(ice._RIDGE_DOWN, "|")
    signs |= dict(zip(ice._RIDGE_BENDS.values(), ("es", "sw", "ne", "nw")))
    pieces: dict[tuple[int, int], dict[tuple[int, int], tuple[int, int]]] = {}
    for thing in fixed:
        chunk = pieces.setdefault((thing["tx"] // 16, thing["ty"] // 16), {})
        chunk[thing["tx"] % 16, thing["ty"] % 16] = (thing["shape"], thing["frame"])
        assert thing["tz"] == 5
    tiles = ((7, 7), (15, 7), (7, 15), (15, 15))
    drawing = [
        [
            signs.get(tuple(pieces[x, y][tile] for tile in tiles), "#")
            if (x, y) in pieces
            else ""
            for x in range(90, 96)
        ]
        for y in range(90, 96)
    ]
    assert drawing == [
        ["es", "-", "-", "-", "-", "sw"],
        ["|", "#", "#", "#", "#", "|"],
        ["|", "#", "es", "-", "-", "nw"],
        ["|", "#", "|", "", "", ""],
        ["|", "#", "|", "", "", ""],
        ["ne", "-", "nw", "", "", ""],
    ]
    assert len(pieces) == 27 and sum(report["mountain_chunks"].values()) == 27
    assert report["mountain_chunks"]["tops"] == 7
    assert (436, 0) not in {
        what for chunk in pieces.values() for what in chunk.values()
    }
    feet = {foot: sides for sides, pair in ice.FOOT.items() for foot in pair}
    around = [[feet.get(rows[y][x], "") for x in range(89, 97)] for y in range(89, 97)]
    assert around[0] == ["se", *["S"] * 6, "sw"]
    assert around[4] == ["E", "", "", "", "NW", "N", "N", "nw"]
    assert around[7] == ["ne", "N", "N", "N", "nw", "", "", ""]


def _seams(laid: dict[tops.Square, tops.Piece]) -> list[float]:
    number = {piece: index for index, piece in enumerate(tops.PIECES)}
    number |= {piece: number[same] for piece, same in tops.SAME_PICTURE.items()}
    costs = tops._costs(tops._JOINS_EAST), tops._costs(tops._JOINS_SOUTH)
    return [
        table[number[piece], number[laid[beside]]]
        for (x, y), piece in laid.items()
        for table, beside in zip(costs, ((x + 1, y), (x, y + 1)))
        if beside in laid
    ]


def test_the_join_tables_have_every_piece_of_a_ridge() -> None:
    count = len(tops.PIECES)
    for table in (tops._JOINS_EAST, tops._JOINS_SOUTH):
        assert [len(row) for row in table] == [count] * count
    assert len(set(tops.PIECES)) == len(tops._SNOW_ON) == count
    known = {*tops.PIECES, *tops.SAME_PICTURE}
    sets = [*ice._RIDGE_ACROSS, *ice._RIDGE_DOWN, *ice._RIDGE_BENDS.values()]
    assert {piece for pieces in sets for piece in pieces} <= known
    for pieces in sets:  # the game's own neighbours join well, so the tables are right
        assert max(_seams(dict(zip(ice._PIECE_SQUARES, pieces)))) <= 1.3


def test_the_tops_join_better_than_by_chance() -> None:
    inside = [(x, y) for y in range(12) for x in range(12)]
    edge = [(x, y) for x in range(-1, 13) for y in (-1, 12)]
    edge = {(x, y): (448, (x % 2) + (y > 0) * 2) for x, y in edge}
    laid = tops.lay_tops(edge, inside, seed=1)
    assert laid == tops.lay_tops(edge, inside, seed=1) != tops.lay_tops(edge, inside, 2)
    assert set(laid) <= set(tops.PIECES) and len(set(laid)) > 10
    chance = random.Random(1).choices(tops.PIECES, k=len(inside))
    good, bad = (_seams({**dict(zip(inside, one))}) for one in (laid, chance))
    assert sum(good) / len(good) < 1.3 < 1.7 < sum(bad) / len(bad)
    assert tops.lay_tops(edge, [], seed=1) == []


def test_a_forest_is_dense_with_snowy_firs_alone(definitions) -> None:
    blocks = _blocks(0x2)
    blocks[30][30] = 0x4
    native = len(definitions)
    rows, _, _ = ice.build_ice_land(blocks, definitions, seed=1)
    for row in rows:
        for chunk in row:
            if chunk == ice._UNDER_MOUNTAINS:
                continue
            assert chunk >= native
    for made in definitions[native:]:
        objects = _objects(made)
        firs = {at for at, what in objects.items() if what in ice._FIRS}
        rock = {at for at, (shape, _) in objects.items() if shape in (168, 236)}
        assert len(firs) + len(rock) == len(objects)
        assert len(firs) == 7 or rock and firs
        for x, y in firs:  # none grows on the 4x4 tiles that a rock stands on
            assert not any(0 <= a - x < 4 and 0 <= b - y < 4 for a, b in rock)


def test_every_seed_shares_the_same_ground(definitions) -> None:
    """A folder's u7chunks doesn't grow with each new seed."""
    grounds = []
    for seed in (1, 2):
        mine = list(definitions)
        ice.build_ice_land(_blocks(0x2), mine, seed=seed)
        made = mine[len(definitions) :]
        assert len(made) == 12 * len(ice.SNOW)
        grounds.append({ground["content_sha256"] for ground in made})
    assert grounds[0] == grounds[1]


def test_rock_at_the_shore_never_stands_in_the_water(definitions) -> None:
    ground = ice._Ground(definitions)
    [plain] = ice.COAST[True, True, False, False].keys() & {1848}
    north = definitions[ground.coast_under_rock(plain, "N")]
    assert _objects(north) == {
        **{(x, 3): (168, frame) for x, frame in ((3, 10), (7, 11), (11, 10), (15, 11))}
    }
    shapes = [[north["cells"][y * 16 + x]["shape"] for x in range(16)] for y in (0, 4)]
    assert shapes == [[SNOW] * 16, [SEA] * 16]  # it stands on snow of its own

    west = definitions[ground.coast_under_rock(1714, "W")]
    assert (7, 7) not in _objects(west)  # the piece farther out would be in the water
    assert sum(x == 3 for x, _ in _objects(west)) == 4


def test_an_inlet_that_rock_would_cut_off_is_closed(definitions) -> None:
    ground = ice._Ground(definitions)
    closed = definitions[ground.coast_under_rock(1411, "NW")]
    assert _objects(closed)[11, 11] == (ICE_EDGE, 21)
    water = {(c["x"], c["y"]) for c in closed["cells"] if c["shape"] == SEA}
    assert water and all(x >= 8 and y >= 8 for x, y in water)
    assert (7, 7) in _objects(closed)  # so there is ice for all of the rock


def test_ambrosia_as_a_whole(definitions, monkeypatch) -> None:
    monkeypatch.setattr(lands, "validate_u7_map_document", lambda document: None)
    source = {"game": "si", "definitions": definitions, "counts": {}}
    made = lands.build_u3_nes_map_document(source, "ambrosia", seed=3)
    assert len(source["definitions"]) == 3072  # only the copy grows
    generation = made["generation"]
    assert generation["terrain"] == "serpent-isle-ice"
    chunks = generation["ground_chunks"], generation["mountain_chunks"]
    assert sum(sum(kind.values()) for kind in chunks) == C_NUM_CHUNKS**2
    assert len(made["definitions"]) == 3072 + generation["derived_definitions"]
    assert {
        place["source_name"] for place in generation["location_fill"]["locations"]
    } == {"door", "flower", "shrine"}
    assert len(made["fixed_objects"]) == 4 * sum(chunks[1].values())


def test_snow_knows_no_other_blocks(definitions) -> None:
    blocks = _blocks()
    blocks[5][5] = 0xE
    with pytest.raises(ValueError, match=r"\$E"):
        ice.build_ice_land(blocks, definitions, seed=1)
