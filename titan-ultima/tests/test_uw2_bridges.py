"""Bridges on the cutaway maps of both Underworlds: which are walkways and which ceilings, and
what they hide. The levels are made up: a pit of four by three tiles between two banks."""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from titan.uw2 import map_render as renderer
from titan.uw2.instances import BRIDGE_ITEM, THIN_WALL_ITEM
from titan.uw2.map_pipeline import _render_options
from titan.uw2.topology import ceiling_bridges

PIT, BANK, DECK, WALL = 1, 2, 3, 4
BLUE, GREEN, RED, GRAY = (0, 0, 200), (0, 200, 0), (200, 0, 0), (100, 100, 100)
SIZE = 64


def _args(**options: object) -> SimpleNamespace:
    return SimpleNamespace(**_render_options({"margin": 0, **options}))


def _bridge(slot: int, zpos: int, *, flags: int = 2, heading: int = 0) -> dict:
    return {
        "slot": slot, "item_id": BRIDGE_ITEM, "zpos": zpos, "flags": flags,
        "heading": heading, "in_tile_x": 3, "in_tile_y": 3, "next": 0,
    }  # fmt: skip


def _level(rows: list[str], objects: dict[tuple[int, int], list[dict]]) -> dict:
    """*rows* from the north down: ``#`` rock, ``.`` the pit, ``=`` a bank 32 above it."""
    tiles, everything = [], []
    for down, row in enumerate(rows):
        for x, mark in enumerate(row):
            y = len(rows) - 1 - down
            chain = objects.get((x, y), [])
            for obj, after in zip(chain, [*chain[1:], {"slot": 0}]):
                everything.append({**obj, "next": after["slot"]})
            tiles.append({
                "x": x, "y": y, "type_name": "solid" if mark == "#" else "open",
                "floor_height": 32 if mark == "=" else 0, "ceiling_height": 128,
                "texture_floor": BANK if mark == "=" else PIT, "texture_wall": WALL,
                "wall_texture_index": 0,
                "object_chain_start": chain[0]["slot"] if chain else 0,
            })  # fmt: skip
    mapping = {"entries": [DECK] * 64}
    return {"tiles": tiles, "objects": everything, "texture_mapping": mapping}


RIVER = ["########", "##....##", "#=....=#", "##....##", "########"]
ACROSS = {(x, 2): [_bridge(10 + x, 30)] for x in range(2, 6)}


# -- walkways and ceilings --------------------------------------------------------------------


def test_a_bridge_between_two_banks_is_a_walkway() -> None:
    assert ceiling_bridges(_level(RIVER, ACROSS)) == set()


def test_a_bridge_that_leads_nowhere_between_walls_is_a_ceiling() -> None:
    corridor = ["######", "#....#", "######"]
    level = _level(corridor, {(x, 1): [_bridge(10 + x, 64)] for x in (2, 3)})
    assert ceiling_bridges(level) == {12, 13}


def test_a_bridge_things_lie_on_is_a_shelf() -> None:
    corridor = ["######", "#....#", "######"]
    goblet = {"slot": 20, "item_id": 0xAE, "zpos": 66}
    level = _level(corridor, {(2, 1): [_bridge(12, 64), goblet]})
    assert ceiling_bridges(level) == set()
    # neither what lies below it nor a picture on the wall makes it one
    below = {**goblet, "zpos": 0}
    picture = {**goblet, "item_id": THIN_WALL_ITEM, "slot": 21}
    level = _level(corridor, {(2, 1): [_bridge(12, 64), below, picture]})
    assert ceiling_bridges(level) == {12}


def test_a_bridge_that_hangs_free_is_no_ceiling() -> None:
    room = ["#####", "#...#", "#...#", "#...#", "#####"]
    assert ceiling_bridges(_level(room, {(2, 2): [_bridge(12, 56)]})) == set()


def test_a_bridge_at_the_very_top_is_a_ceiling_anywhere() -> None:
    room = ["#####", "#...#", "#...#", "#...#", "#####"]
    assert ceiling_bridges(_level(room, {(2, 2): [_bridge(12, 127)]})) == {12}


# -- drawing ----------------------------------------------------------------------------------


def _draw(level: dict, **options: object) -> np.ndarray:
    colors = {PIT: BLUE, BANK: GREEN, DECK: RED, WALL: GRAY}
    textures = {n: Image.new("RGBA", (64, 64), c) for n, c in colors.items()}
    planks = Image.new("RGBA", (32, 32), RED)
    planks.paste((255, 255, 0, 255), (0, 0, 32, 8))  # the top of the picture
    picture = renderer.render_level(
        level, textures, {}, {}, {30: planks}, _args(**options)
    )
    return np.asarray(picture.convert("RGB"))


def _count(picture: np.ndarray, color: tuple[int, int, int]) -> int:
    return int((picture == color).all(axis=2).sum())


def test_a_walkway_joins_the_banks() -> None:
    level = _level(RIVER, ACROSS)
    picture = _draw(level)
    assert not _count(_draw(level, no_bridges=True), RED)
    deck, bank = (np.argwhere((picture == color).all(axis=2)) for color in (RED, GREEN))
    top, left = deck.min(axis=0)
    # as wide as the river, and flush with the bank on either side
    assert np.ptp(deck, axis=0).tolist() == [SIZE - 1, 4 * SIZE - 1]
    assert bank.min(axis=0).tolist() == [top, left - SIZE]
    for beside in (left - 1, left + 4 * SIZE):
        assert tuple(picture[top + SIZE // 2, beside].tolist()) == GREEN


def test_a_higher_floor_covers_the_edge_of_a_lower_one() -> None:
    picture = _draw(_level(["####", "#.=#", "####"], {}))
    row = np.argwhere((picture == GREEN).all(axis=2)).min(axis=0)[0] + SIZE // 4
    colors = [tuple(pixel) for pixel in picture[row].tolist()]
    # the pit ends where the bank begins, 16 pixels before its own edge
    assert colors.count(BLUE) == SIZE - SIZE // 4
    assert colors.index(GREEN) == len(colors) - 1 - colors[::-1].index(BLUE) + 1


def test_a_ceiling_is_left_out() -> None:
    corridor = ["######", "#....#", "######"]
    level = _level(corridor, {(x, 1): [_bridge(10 + x, 64)] for x in (2, 3)})
    assert not _count(_draw(level), RED)


@pytest.mark.parametrize(
    ("heading", "side"), [(0, "top"), (2, "right"), (4, "bottom"), (6, "left")]
)
def test_a_deck_is_turned_by_its_heading(heading: int, side: str) -> None:
    room = ["#####", "#...#", "#...#", "#...#", "#####"]
    level = _level(room, {(2, 2): [_bridge(12, 32, flags=0, heading=heading)]})
    yellow = np.argwhere((_draw(level) == (255, 255, 0)).all(axis=2))
    red = np.argwhere((_draw(level) == RED).all(axis=2))
    (down, across), (tall, wide) = (
        yellow.mean(axis=0) - red.mean(axis=0),
        np.ptp(yellow, axis=0),
    )
    assert {"top": down < -20, "bottom": down > 20, "left": across < -20,
            "right": across > 20}[side]  # fmt: skip
    assert (wide > tall) == (side in ("top", "bottom"))


def _primitive(kind: str, x: float, y: float, lift: int) -> renderer.Primitive:
    if kind == "sprite":
        image = Image.new("RGBA", (8, 8))
        return renderer.SpritePrimitive(image, x, y, 1, 1, (y, x, lift))
    if kind == "floor":
        return renderer.FloorPrimitive(PIT, "open", round(x), round(y), (y, x, lift))
    end = (x + SIZE, y) if kind == "along" else (x, y + SIZE)
    top = ((x - 24, y - 24), (end[0] - 24, end[1] - 24))
    return renderer.WallPrimitive(
        WALL, "terrain", "", (*top, (x, y), end), (y, x, lift)
    )


@pytest.mark.parametrize(
    ("kind", "x", "y", "lift", "in_front"),
    [
        ("along", 100, 100, 0, False),  # the wall at the back of the bridge's tile
        ("along", 100, 164, 0, True),  # and the one at its front
        ("across", 100, 100, 0, False),  # on its left
        ("across", 164, 100, 0, True),  # on its right
        ("sprite", 130, 130, 0, False),  # something below it
        ("sprite", 114, 114, 4, True),  # on it
        ("sprite", 130, 170, 0, True),  # before it
        ("floor", 100, 100, 0, False),  # the ground below
        ("floor", 132, 132, 8, True),  # a higher ledge before it
    ],
)
def test_what_hides_a_bridge(
    kind: str, x: int, y: int, lift: int, in_front: bool
) -> None:
    # Its tile is at 100, 100; four steps up, it's drawn 16 pixels up and to the left.
    bridge = renderer.BridgePrimitive(DECK, "terrain", "open", 0, 84, 84, (84, 84, 4))
    found = renderer.is_in_front(_primitive(kind, x, y, lift), bridge, _args())
    assert found is in_front


def test_only_the_place_of_a_bridge_changes() -> None:
    level = _level(RIVER, ACROSS)
    picture, without = _draw(level), _draw(level, no_bridges=True)
    changed = np.argwhere((picture != without).any(axis=2))
    (top, left), (bottom, right) = changed.min(axis=0), changed.max(axis=0)
    assert (bottom - top + 1, right - left + 1) == (SIZE, 4 * SIZE)
