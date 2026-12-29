"""3D models and what moves without a window: titan's lists, thumbnails and what is looked at
(:mod:`titan_desktop.adapter.figures`)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from PIL import Image

from titan_desktop.adapter import figures as fg
from titan_desktop.adapter import screens
from titan_desktop.adapter.pictures import Shelf

RED, BLUE, BLACK = (255, 0, 0, 255), (0, 0, 255, 255), (0, 0, 0, 255)


def _model():
    """A square of two triangles that looks along Z."""
    import numpy as np
    from titan.models import Model, Surface

    corners = np.array(
        [[[-1, -1, 0], [1, -1, 0], [1, 1, 0]], [[-1, -1, 0], [1, 1, 0], [-1, 1, 0]]],
        np.float32,
    )
    return Model((Surface(corners),), {"triangles": 2, "made_of": "paper"})


def _models(broken=()):
    from titan.models import ModelEntry, ModelSet

    def read(number):
        if number in broken:
            raise ValueError("cut off")
        return _model()

    return fg.open_models(
        screens.ModelSet(
            "things",
            "Things",
            open=lambda: ModelSet(
                [ModelEntry(4, "chest"), ModelEntry(7, "", "never shown")], read
            ),
        )
    )


def _figures(pictures, facings=("south", "west")):
    from titan.animations import Animation, AnimationSet, Figure, Move

    def read(number, move, facing):
        return Animation(
            [100] * len(pictures),
            lambda n: Image.new("RGBA", (4, 6), pictures[n]),
            details={"frames": "0 to 1"},
        )

    return fg.open_animations(
        screens.AnimationSet(
            "creatures",
            "Creatures",
            open=lambda: AnimationSet(
                [
                    Figure(
                        5,
                        "wolf",
                        (Move(0, "walk", facings), Move(3, "die", (), "falls over")),
                    )
                ],
                read,
            ),
        )
    )


def test_models_and_animations_come_from_titan(monkeypatch, tmp_path):
    from titan import _meta

    path = tmp_path / "ANIM.DAT"
    path.write_bytes(b"12345")
    flavor = SimpleNamespace(titan=object())
    args = {"model_set": "things", "numbers": ""}
    monkeypatch.setattr(
        _meta,
        "list_models",
        lambda flavor, config: [
            _meta.ModelSetInfo(
                "things",
                "Things",
                path,
                lambda: None,
                noun="piece",
                args=args,
                notes=("ANIM.DAT",),
            )
        ],
    )
    monkeypatch.setattr(
        _meta,
        "list_animations",
        lambda flavor, config: [
            _meta.AnimationSetInfo(
                "creatures",
                "Creatures",
                path,
                lambda: None,
                noun="creature",
                solid=True,
                args={"facing": ""},
            )
        ],
    )
    [things] = screens.models(flavor, {}).items
    [creatures] = screens.animations(flavor, {}).items
    assert (things.title, things.noun, things.args, things.notes, things.path) == (
        "Things",
        "piece",
        args,
        ("ANIM.DAT",),
        str(path),
    )
    assert (
        creatures.solid
        and creatures.noun == "creature"
        and creatures.args == {"facing": ""}
    )
    path.write_bytes(b"123456")
    assert (
        screens.models(flavor, {}).items[0] != things
    )  # the file changed: read it again
    assert screens.model_command("u9") == ("u9", "modelset-export")
    assert screens.animation_command("u7si") == ("u7", "animset-export")
    assert (
        screens.model_command("u7si") is None
        and screens.animation_command("u3nes") is None
    )
    assert screens.model_command("") is None and screens.animation_command("") is None


def test_a_model_and_its_thumbnail():
    models = _models(broken=(7,))
    assert [(e.number, e.name, e.note, e.moves) for e in models.entries] == [
        (4, "chest", "", ()),
        (7, "", "never shown", ()),
    ]
    shown = fg.look_at_model(models, models.entries[0])
    assert shown["facts"] == ["2 × 2 × 0 (width, height, depth)", "2 triangles"]
    assert shown["details"] == [{"name": "Made of", "value": "paper"}]
    show = shown["show"]
    assert show.solid and show.times == (0,)
    front = show.picture(0, (40, 30), fg.Eye(0, 0))
    assert (
        front.size == (40, 30)
        and front.getpixel((20, 15))[3] == 255
        and front.getpixel((0, 0))[3] == 0
    )
    aside = show.picture(0, (40, 30), fg.Eye(80, 0)).getbbox()
    assert aside[2] - aside[0] < 8  # nearly from its edge
    shelf = Shelf()
    token = shelf.put(models)
    assert max(shelf.image(f"{token}/4/first").size) <= fg.THUMBNAIL
    assert shelf.image(f"{token}/7/first") is None  # damaged: an empty box
    with pytest.raises(Exception, match="cut off"):
        fg.look_at_model(models, models.entries[1])


def test_a_figure_during_a_move():
    figures = _figures([RED, BLUE])
    [wolf] = figures.entries
    assert [(m.number, m.name, m.sides, m.note) for m in wolf.moves] == [
        (0, "walk", ("south", "west"), ""),
        (3, "die", (), "falls over"),
    ]
    assert not figures.single
    shown = fg.look_at_move(figures, wolf, wolf.moves[0], "west")
    assert (shown["number"], shown["name"], shown["move"]) == (5, "wolf", "walk")
    assert shown["facts"] == ["2 pictures, 0.2 s"] and shown["details"] == [
        {"name": "Frames", "value": "0 to 1"}
    ]
    assert not shown["show"].solid and shown["show"].times == (100, 100)
    assert shown["show"].picture(1).getpixel((0, 0)) == BLUE
    assert fg.look_at_move(_figures([RED]), wolf, wolf.moves[1])["facts"] == [
        "1 picture"
    ]


def test_a_film_that_starts_black_has_a_thumbnail_with_something_on_it():
    def film(*light, ground=BLACK):
        """Eight pictures, of which some have a light. The others are as dark as *ground*."""
        from titan.animations import Animation, AnimationSet, Figure, Move

        def draw(number):
            picture = Image.new("RGBA", (8, 8), BLACK)
            picture.putpixel((7, 7), ground)
            if number in light:
                picture.putpixel((number, 0), RED)
            return picture

        return fg.open_animations(
            screens.AnimationSet(
                "films",
                "Films",
                open=lambda: AnimationSet(
                    [Figure(0, "", (Move(0),))], lambda *_: Animation([50] * 8, draw)
                ),
            )
        )

    def lights(films):
        image = films.draw(0).frames[0].image
        return [x for x in range(8) if image.getpixel((x, 0)) == RED]

    assert (
        lights(film(0, 4)) == [0]
        and lights(film(4, 7)) == [4]
        and lights(film(7)) == [7]
    )
    assert lights(film()) == [] and film().single  # nothing to see on any
    assert lights(film(4, ground=(8, 6, 7, 255))) == [
        4
    ]  # nearly black is as good as black


def test_times_in_words():
    assert [fg.seconds_text(ms) for ms in (0, 850, 1249, 59_900, 59_960, 79_608)] == [
        "0.0 s",
        "0.8 s" if round(0.85, 1) == 0.8 else "0.9 s",
        "1.2 s",
        "59.9 s",
        "1:00 min",
        "1:20 min",
    ]
    assert (
        fg.place_text(400, 1200) == "0.4 / 1.2 s"
        and fg.place_text(64_100, 203_800) == "1:04 / 3:24 min"
    )


def test_the_side_the_mouse_turns_to():
    looks = (
        "south",
        "west",
        "north",
        "east",
    )  # the near side of who looks west is its right one
    assert (
        fg.side_after(looks, "south", 1) == "east"
        and fg.side_after(looks, "south", -1) == "west"
    )
    seen = ("front", "front right", "right", "back", "left")
    assert (
        fg.side_after(seen, "front", 1) == "front right"
        and fg.side_after(seen, "front", -1) == "left"
    )
    assert fg.side_after((), "", 1) == ""


def test_how_many_an_export_writes():
    [wolf] = _figures([RED]).entries
    every = [wolf, wolf]
    assert fg.written(every, None, "") == 6  # walk from both sides, and die
    assert (
        fg.written(every, None, "west") == 4 and fg.written(every, None, "north") == 2
    )
    assert (
        fg.written(every, frozenset({0}), "south") == 2
        and fg.written(every, frozenset({9}), "") == 0
    )
