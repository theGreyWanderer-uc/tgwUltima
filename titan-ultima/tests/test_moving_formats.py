"""The files that ``titan.animations`` gets its pictures and poses from: what each says, and
what happens when one is cut off."""

from __future__ import annotations

import struct
from typing import Mapping

import numpy as np
import pytest

from tests.moving_fixtures import (
    asp_with_bones,
    film,
    film_record,
    prs,
    u9_clip,
    u9_model,
    uo_packed_sides,
    uo_side,
    uw1_page,
    uw_frame,
)
from tests.test_palette_list import _vga
from titan._lpf import read_film
from titan._uw_critters import Critter, _Page
from titan.dungeon_siege.asp import bone_names, parse_asp
from titan.dungeon_siege.prs import moved_bones, parse_prs
from titan.dungeon_siege.rotation import rotation, rotations
from titan.dungeon_siege.skin import bend, paired
from titan.errors import InvalidDataError
from titan.u6.palette import U6Palette
from titan.u8.movie import U8Movie
from titan.u9.animation import U9Animation, U9AnimationError, read_clip_head
from titan.u9.animation_labels import parse_animation_source_hints
from titan.u9.animation_list import _fitting
from titan.u9.model import U9Model, U9ModelError, stored_limb_ids
from titan.uo.animation import UOAnimationDecoder
from titan.uw2.gr import decode_rle
from titan.uw2.palette import UW2Palette

# -- Ultima Online ----------------------------------------------------------------------


def test_uo_frames_have_their_colours_and_their_place() -> None:
    data = uo_side(31, 992, size=(3, 2), middle=(1, -5))
    first, second = UOAnimationDecoder.pixels(data)
    assert (first.index, second.index) == (0, 1)
    assert first.pixels.tolist() == [[31] * 3] * 2
    assert second.pixels.tolist() == [[992] * 3] * 2
    assert first.anchor == (1, -3)  # the middle, counted from the frame's top
    assert UOAnimationDecoder.pixels(data[:515]) == []
    assert len(UOAnimationDecoder.pixels(data[:-40])) == 1  # the second one is cut off


def test_uo_archives_hold_all_five_sides_together() -> None:
    data = uo_packed_sides(*([10 * side + 1, 10 * side + 2] for side in range(5)))
    for side in range(5):
        frames = UOAnimationDecoder.uop_pixels(data, side)
        assert [frame.index for frame in frames] == [0, 1]
        colors = [int(frame.pixels[0, 0]) for frame in frames]
        assert colors == [10 * side + 1, 10 * side + 2]
    assert UOAnimationDecoder.uop_pixels(b"none" + data[4:], 0) == []
    assert UOAnimationDecoder.uop_pixels(data[:50], 0) == []


# -- Ultima VI ----------------------------------------------------------------------------


def test_u6_colours_move_up_and_begin_again() -> None:
    palette = U6Palette.parse(_vga() + bytes(256))
    now = palette.colors
    one, two, eight = (palette.after(ticks).colors for ticks in (1, 2, 8))
    assert one[:224] == now[:224] and one[252:] == now[252:]
    assert one[224:232] == [now[231], *now[224:231]]
    assert one[240:252] == now[240:252]  # these move with every other tick
    assert two[240:244] == [now[243], *now[240:243]]
    assert eight == now


# -- Ultima VIII --------------------------------------------------------------------------


def _movie(*events: tuple[int, int, int], pictures: int = 2) -> U8Movie:
    table = b"".join(struct.pack("<3H", *event) for event in events)
    colors = struct.pack("<H", 1) + _vga()
    nothing = struct.pack("<H5h", 2, 1, 0, 0, 0, 0)
    entries = {0: table, 1: colors}
    return U8Movie(entries | {2 + n: nothing for n in range(pictures)})


def test_u8_movies_say_what_happens_when() -> None:
    movie = _movie(
        (0, 8, 0), (0, 12, 15), (1, 9, 0), (1, 7, 24), (2, 12, 30), (0xFFFF, 0, 0), (0, 7, 1)
    )  # fmt: skip
    steps = [(s.picture, s.milliseconds, s.white) for s in movie.steps()]
    # Dark for a second and through the first picture; then half as fast, and a wait.
    assert steps == [
        (None, 1000, False),
        (None, 138, False),
        (1, 276, False),
        (1, 2000, False),
    ]
    assert [s.picture for s in _movie(pictures=3).steps()] == [0, 1, 2]


def test_u8_movies_without_pictures_or_colours() -> None:
    with pytest.raises(InvalidDataError, match="not a movie"):
        U8Movie({0: b"", 1: struct.pack("<H", 1) + _vga()})
    with pytest.raises(InvalidDataError, match="cut off"):
        U8Movie({1: struct.pack("<H", 1) + bytes(700)})


# -- Ultima Underworld --------------------------------------------------------------------


def test_films_are_read_over_all_their_pages() -> None:
    fill = [film_record(bytes((0, 8, color))) for color in range(5)]
    found, speed = read_film(film(*fill, speed=12, each=2))
    assert (len(found), speed) == (5, 12)
    assert [int(found.pixels(n)[1, 3]) for n in (4, 0, 2)] == [4, 0, 2]
    assert found.image(1).getpixel((0, 0)) == (255, 0, 0, 255)
    with pytest.raises(IndexError):
        found.pixels(5)


def test_films_have_long_runs_too() -> None:
    size = (300, 2)
    run = struct.pack("<BHB", 0x80, 0xC000 | 400, 7)  # fill
    copy = struct.pack("<BH", 0x80, 0x8000 | 100) + bytes(range(100))
    leave = struct.pack("<BH", 0x80, 500)
    found, _ = read_film(
        film(film_record(run, copy), film_record(leave, copy), size=size)
    )
    first, second = (found.pixels(n).reshape(-1).tolist() for n in range(2))
    assert first == [7] * 400 + [*range(100)] + [0] * 100
    assert second == first[:500] + [*range(100)]


def test_damaged_films() -> None:
    data = film(film_record(bytes((0, 8, 1))))
    for bad in (b"", b"LBM " + data[4:], data[:2000]):
        with pytest.raises(InvalidDataError, match="not a film"):
            read_film(bad)
    found, _ = read_film(film(film_record(bytes((0, 9, 1)))))
    with pytest.raises(InvalidDataError, match="too many pixels"):
        found.pixels(0)


def _words(*words: int, size: int) -> bytes:
    bits = "".join(f"{word:0{size}b}" for word in words)
    return int(bits.ljust((len(bits) + 7) // 8 * 8, "0"), 2).to_bytes(
        (len(bits) + 7) // 8, "big"
    )


@pytest.mark.parametrize(("kind", "size"), [(0x08, 4), (0x06, 5)])
def test_long_runs_count_in_steps_of_16(kind: int, size: int) -> None:
    """Also where a word has five bits: creatures' pictures came out garbled."""
    colors = tuple(range(100, 132))
    # 37 = 0x25 times colour 1, then a run of 0x123 = 291 pixels of which 3 are there.
    words = [0, 2, 5, 1, 0, 0, 0, 1, 2, 3, 4, 5, 6]
    data = decode_rle(_words(*words, size=size), kind, len(words), 40, colors)
    assert data == bytes([101] * 37 + [104, 105, 106])


def test_an_uw1_page_of_creatures() -> None:
    page = _Page.parse(
        uw1_page(
            0x20,
            {0x21: (0, 2), 0x80: (1,)},
            [b"\0\1", b"\0\2"],
            [uw_frame(n) for n in (1, 2, 3)],
        )
    )
    assert page.slots == {0x21: (0, 2), 0x80: (1,)}
    assert [colors[:2] for colors in page.palettes] == [b"\0\1", b"\0\2"]
    for record, n in zip(page.records, (1, 2, 3)):
        assert record.startswith(uw_frame(n))


def test_a_creatures_frame() -> None:
    critter = Critter(
        (0, 9), {1: uw_frame(1, 3, 2), 2: uw_frame(0), 3: b"\2\2\0\0\4\0\0"}
    )
    palette = UW2Palette.from_data(_vga())
    frame = critter.frame(1, palette)
    assert frame.anchor == (1, 2) and frame.image.size == (3, 2)
    assert frame.image.getpixel((0, 0)) == (*palette.colors[9], 255)
    assert critter.frame(2, palette).image.getbbox() is None  # the first one is a hole
    with pytest.raises(InvalidDataError, match="unknown way"):
        critter.frame(3, palette)


def test_a_critter_has_each_move_once() -> None:
    critter = Critter((), {})
    critter.add(1, "walk", {"front": (1,), "back": (2,), "left": ()})
    critter.add(2, "run", {"front": (1,), "back": (2,)})
    critter.add(3, "stand", {"front": (3, 4), "back": (3, 4)})
    critter.add(4, "nothing", {"front": ()})
    assert critter.moves == {
        1: ("walk", {"front": (1,), "back": (2,)}),
        3: ("stand", {"": (3, 4)}),
    }


# -- Ultima IX ------------------------------------------------------------------------------


def test_the_heads_of_clips_and_models_say_what_the_whole_does() -> None:
    clip = u9_clip(
        5, "u:\\art\\motions\\a", {1: [(1, 0, 0, 0)] * 2, 15: [(1, 0, 0, 0)]}
    )
    whole = U9Animation.parse(clip, 5)
    assert read_clip_head(clip, 5) == (whole.source_name, whole.part_ids)
    model = u9_model([(1, 1, (0, 0, 0)), (15, 1, (0, 0, 2))])
    assert stored_limb_ids(model) == (1, 15)
    limbs = U9Model.parse(model, 1).limbs
    assert tuple(limb.limb_id for limb in limbs) == (1, 15)
    assert stored_limb_ids(b"") == stored_limb_ids(struct.pack("<2I", 0xA9, 0)) == ()
    for cut in (10, 30, 50):
        with pytest.raises(U9AnimationError):
            read_clip_head(clip[:cut], 5)
    with pytest.raises(U9ModelError):
        stored_limb_ids(model[:0x92])


def _fits(clips: Mapping[int, tuple[str, set[int]]]) -> dict[int, list[int]]:
    names = {1: "Dog", 2: "Wolf", 3: "Avatar", 4: "Big Dog"}
    limbs = {1: {1, 2, 3, 4}, 2: {1, 2, 3, 4, 5}, 3: {10, 11, 12}, 4: {1, 2, 3, 4}}
    found = _fitting(
        {
            number: (parse_animation_source_hints(source), frozenset(moved))
            for number, (source, moved) in clips.items()
        },
        {model: frozenset(own) for model, own in limbs.items()},
        lambda model, actor: bool(actor) and actor in names[model].lower(),
    )
    return {model: sorted(numbers) for model, numbers in sorted(found.items())}


def test_which_clips_fit_a_model() -> None:
    dog = "u:\\motions\\dog\\walk\\dog_walk"
    # Those it's named after, and one with no clips of its own that is much the same.
    assert _fits({7: (dog, {1, 2, 3, 4})}) == {1: [7], 2: [7], 4: [7]}
    # When there are clips named after it, it gets those only.
    wolf = "u:\\motions\\wolf\\walk\\wolf_walk"
    assert _fits({7: (dog, {1, 2, 3, 4}), 8: (wolf, {1, 2, 3, 4, 5})}) == {
        1: [7], 2: [8], 4: [7],
    }  # fmt: skip
    # Half of the limbs will do for its own; not for what is named after something else.
    assert _fits({7: (dog, {1, 2})}) == {1: [7], 4: [7]}
    assert _fits({7: (dog, {1})}) == {}
    # A clip that is named after nobody goes to all it moves most of.
    assert _fits({7: ("u:\\motions\\horse\\walk", {1, 2, 3})}) == {
        1: [7],
        2: [7],
        4: [7],
    }
    # Parts that no model has are helpers of the program the clip was made with ...
    person = "u:\\motions\\humanoid\\idle\\humanoid_wait"
    assert _fits({7: (person, {10, 11, 99})}) == {3: [7]}
    # ... but not those another model has.
    assert _fits({7: (person, {10, 11, 1})}) == {}


# -- Dungeon Siege --------------------------------------------------------------------------

HALF = 0.5**0.5
QUARTER_TURN = (0.0, HALF, 0.0, HALF)
"""Around Y: what was ahead on X is then on -Z."""
STILL = (0.0, 0.0, 0.0, 1.0)


@pytest.mark.parametrize("version", [2, 3, 4])
def test_a_motion_of_dungeon_siege(version: int) -> None:
    turns = [(0.0, *STILL), (1.0, *QUARTER_TURN)]
    places = [(0.0, 0.0, 0.0, 0.0), (1.0, 2.0, 0.0, 4.0)]
    way = struct.pack("<I", 0) if version < 3 else struct.pack("<2I", 0, 0)
    trail = struct.pack("<I2f", 2, 0, 1) + bytes(96)
    motion = parse_prs(
        prs(
            {"root": (turns, places), "hand": (turns, places)},
            version=version,
            seconds=1.5,
            marks=[(0.25, b"FIRE")],
            more=b"RKEY\3\0\0\0" + way + b"TRCR\3\0\0\0" + trail,
        )
    )
    assert motion.version == (version, 0) and motion.seconds == 1.5
    assert motion.marks == ((0.25, "FIRE"),)
    assert [track.bone for track in motion.tracks] == ["root", "hand"]
    middle, late = motion.tracks[0].at(np.array([0.5, 2.0]))
    assert middle[:3, 3].tolist() == [1, 0, 2]
    # Half of a quarter turn, not halfway between the two matrices.
    assert middle[:3, 0] == pytest.approx([HALF, 0, -HALF])
    assert late[:3, 3].tolist() == [2, 0, 4]  # it stays where it ended
    assert late[:3, 0] == pytest.approx([0, 0, -1], abs=1e-6)


def test_a_bone_turns_the_shorter_way() -> None:
    """The same turn can be written with all signs changed."""
    other = tuple(-value for value in QUARTER_TURN)
    turns = [(0.0, *STILL), (0.5, *other), (1.0, *other)]
    motion = parse_prs(prs({"a": (turns, [(0.0, 0, 0, 0)])}))
    [track] = motion.tracks
    quarter, last = track.at(np.array([0.25, 1.0]))
    assert quarter[:3, 0] == pytest.approx([HALF, 0, -HALF])
    assert last[:3, 0] == pytest.approx([0, 0, -1], abs=1e-6)


def test_damaged_motions() -> None:
    data = prs({"root": ([(0.0, *STILL)], [(0.0, 0, 0, 0)])})
    assert moved_bones(data) == ("root",)
    assert parse_prs(data + b"VERSION=3.0").tracks  # notes may follow
    for bad in (b"", b"BMSH" + data[4:], data[:70], data[:-20], data[:-8]):
        with pytest.raises(InvalidDataError):
            parse_prs(bad, "a.prs")
    with pytest.raises(InvalidDataError, match="unknown chunk"):
        parse_prs(data.replace(b"KLST", b"WHAT"))


def test_whose_bones_are_whose() -> None:
    assert paired(["Bip01", "Head", "Tail"], ["head", "BIP01"]) == {0: 1, 1: 0}
    assert paired(["skinmesh"], ["door_left"]) == {0: 0}
    assert paired(["a", "b"], ["c"]) == {}


BONES = [("root", 0, (0, 1, 0)), ("arm", 0, (1, 0, 0)), ("hand", 1, (1, 0, 0))]
CORNERS = [((0, 1, 0), {0: 1.0}), ((3, 1, 0), {2: 1.0}), ((2, 1, 0), {0: 1.0, 2: 3.0})]


@pytest.mark.parametrize("version", [(4, 0), (2, 5)])
def test_a_model_has_its_bones_and_what_follows_them(version: tuple[int, int]) -> None:
    data = asp_with_bones(BONES, CORNERS, version=version)
    mesh = parse_asp(data)
    assert bone_names(data) == mesh.bones == ("root", "arm", "hand")
    assert [bone.parent for bone in mesh.skeleton] == [0, 0, 1]
    assert mesh.held_by.tolist() == [[0, 0, 0, 0], [2, 0, 0, 0], [0, 2, 0, 0]]
    assert mesh.weights.tolist() == [[1, 0, 0, 0], [1, 0, 0, 0], [1, 3, 0, 0]]
    whole = np.eye(4)
    for bone in mesh.skeleton[1:]:
        whole = whole @ bone.rest
    root = mesh.skeleton[0].rest
    assert root @ whole @ mesh.skeleton[2].undo == pytest.approx(np.eye(4))
    with pytest.raises(InvalidDataError, match="missing bone"):
        parse_asp(asp_with_bones(BONES[:2], CORNERS, version=version))
    with pytest.raises(InvalidDataError):
        bone_names(data[:20])


def test_a_bent_model() -> None:
    mesh = parse_asp(asp_with_bones(BONES, CORNERS))
    nothing = parse_prs(prs({"other": ([(0.0, *STILL)], [(0.0, 0, 0, 0)])}))
    positions, normals = bend(mesh, nothing, [0.0])(0)
    assert positions == pytest.approx(mesh.positions)
    assert normals == pytest.approx(mesh.normals)
    # The arm turns, and the hand with it.
    turned = {"ARM": ([(0.0, *QUARTER_TURN)], [(0.0, 1, 0, 0)])}
    positions, normals = bend(mesh, parse_prs(prs(turned)), [0.0, 1.0])(1)
    assert positions[0] == pytest.approx([0, 1, 0])
    assert positions[1] == pytest.approx([1, 1, -2])
    # Three quarters of the way from where it was to where the hand takes it.
    assert positions[2] == pytest.approx([0.25 * 2 + 0.75, 1, 0.75 * -1])
    assert np.linalg.norm(normals, axis=1) == pytest.approx([1, 1, 1])


def test_many_turns_at_once() -> None:
    some = np.array([STILL, QUARTER_TURN, (0.2, -0.4, 0.4, 1.6), (0, 0, 0, 0)])
    every = rotations(some)
    for one, matrix in zip(some, every):
        assert rotation(one) == pytest.approx(matrix)
    assert every[1] @ [1, 0, 0] == pytest.approx([0, 0, -1])
    assert every[3].tolist() == np.eye(3).tolist()  # no turn at all
