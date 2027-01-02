"""Numbered 3D models, the same way for every game: ``titan.models``, how they're drawn and
written, the sets a game has (``titan._meta.list_models``), and the commands they share."""

from __future__ import annotations

import json
import struct
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import typer.main
from PIL import Image
from typer.testing import CliRunner

from tests.test_animations import _install as _moving_install
from tests.test_dungeon_siege import make_tank
from tests.test_palette_list import workspace as workspace
from tests.test_pictures import _configured as _pictures_install
from tests.test_pictures import _gr
from tests.test_uw2_exe_models import _synthetic_executable
from titan import _meta, _results
from titan._glb import write_glb
from titan.cli import app
from titan.errors import EXIT_CODES, InvalidDataError
from titan.models import (
    Ball,
    Model,
    ModelEntry,
    ModelSet,
    Surface,
    View,
    draw_model,
    export_models,
)
from titan.u5laz.lazarus import GAME_FILES, LAZARUS_FILES
from titan.uw2.exe_models import UW1_BASE, UW1_INFO_ROWS, UW1_SIGNATURE
from titan.uw2.strings import GameStrings

GAMES = ["u5laz", "uw1", "uw2", "u9"]
FRONT = View(turn=0, tilt=0)
RED, GREEN, BLUE = (255, 0, 0), (0, 255, 0), (0, 0, 255)


# -- drawing -----------------------------------------------------------------------------


def _square(
    color: tuple[int, int, int] = (255, 255, 255),
    *,
    z: float = 0.0,
    left: float = -1.0,
    right: float = 1.0,
    **more: Any,
) -> Surface:
    """Two units high, facing the viewer; its texture isn't repeated."""
    a, b, c, d = (left, 1, z), (left, -1, z), (right, -1, z), (right, 1, z)
    uvs = np.array([[(0, 0), (0, 1), (1, 1)], [(0, 0), (1, 1), (1, 0)]], float)
    return Surface(
        np.array([[a, b, c], [a, c, d]], float),
        uvs,
        colors=np.full((2, 3, 3), color),
        lit=False,
        **more,
    )


def _drawn(*surfaces: Surface, view: View = FRONT, samples: int = 1) -> Image.Image:
    return draw_model(Model(surfaces), (40, 40), view, samples=samples)


def _at(picture: Image.Image, x: int = 20, y: int = 20) -> Any:
    return picture.getpixel((x, y))


def test_what_is_nearer_hides_the_rest() -> None:
    for order in (1, -1):  # whichever comes first
        both = [_square(RED, z=0.2), _square(GREEN, z=-0.2, right=0.0)][::order]
        front, back = (_drawn(*both, view=View(turn, 0)) for turn in (0, 180))
        assert _at(front, 15) == _at(front, 25) == (*RED, 255)
        assert _at(back, 25) == (*GREEN, 255)  # its left half is now on the right
        assert _at(back, 15) == (*RED, 255)
    assert _at(front, 0, 0) == (0, 0, 0, 0)


def test_the_picture_holds_the_model_however_its_turned() -> None:
    for turn, tilt in ((0, 0), (45, 30), (90, 90), (200, -45)):
        for samples in (1, 2):
            picture = _drawn(
                _square(z=0.5), _square(), view=View(turn, tilt), samples=samples
            )
            box = picture.getbbox()
            assert box is not None
            assert min(box[:2]) > 0 and max(box[2:]) < 40
    near = _drawn(_square(), view=View(0, 0, zoom=2))
    assert near.getbbox() == (0, 0, 40, 40)
    away = draw_model(Model((_square(z=50.0),)), (40, 40), FRONT)
    assert away.getbbox() == _drawn(_square(), samples=2).getbbox()
    assert _drawn().getbbox() is None
    assert Model((_square(z=50.0),)).ball == Ball((0, 0, 50), pytest.approx(2**0.5))


def _holes(alpha: int) -> Image.Image:
    """A blue texture whose left half has *alpha*."""
    image = Image.new("RGBA", (8, 8), (*BLUE, 255))
    image.paste((*BLUE, alpha), (0, 0, 4, 8))
    return image


def test_holes_and_glass() -> None:
    behind = _square(RED, z=-0.5)
    fence = _square(z=0.5, image=_holes(0), mode="cutout", smooth=False)
    picture = _drawn(fence, behind)
    assert (_at(picture, 16), _at(picture, 24)) == ((*RED, 255), (*BLUE, 255))
    solid = _drawn(_square(image=_holes(0), smooth=False), behind)
    assert _at(solid, 16) == (*BLUE, 255)

    pane = _square(z=0.5, image=_holes(102), mode="blend", smooth=False)
    picture = _drawn(pane, behind)
    assert _at(picture, 16) == (153, 0, 102, 255)
    assert _at(_drawn(pane), 16) == (*BLUE, 102)  # nothing behind it
    hidden = _drawn(pane, _square(GREEN, z=0.9))
    assert _at(hidden, 16) == (*GREEN, 255)
    # Half of the green pane over half of the blue one over red, in whatever order. This
    # pixel is on the edge between the two triangles of each.
    panes = [
        _square(GREEN, z=0.6, mode="blend", alpha=0.5),
        _square(BLUE, z=0.4, mode="blend", alpha=0.5),
        behind,
    ]
    assert _at(_drawn(*panes)) == _at(_drawn(*panes[::-1])) == (64, 128, 64, 255)
    glow = _square((0, 100, 0), z=0.5, mode="add")
    assert _at(_drawn(glow, behind)) == (255, 100, 0, 255)


def test_light_comes_from_the_viewers_side() -> None:
    lit = Surface(_square().positions)
    front, back = (_at(_drawn(lit, view=View(turn, 0))) for turn in (0, 180))
    assert front == back != (255, 255, 255, 255)  # its back is lit as well
    beside = _at(_drawn(lit, view=View(70, 0)))
    above = _at(_drawn(lit, view=View(0, 60)))  # it looks down, away from the light
    assert above[0] < front[0] and beside[0] != front[0]
    normals = np.full((2, 3, 3), (0.0, 0.0, 1.0))
    assert _at(_drawn(Surface(lit.positions, normals=normals))) == front


def test_smooth_textures_melt_and_others_dont() -> None:
    image = Image.new("RGB", (2, 1), RED)
    image.putpixel((1, 0), GREEN)
    sharp, smooth = (
        {color for _, color in _drawn(_square(image=image, smooth=smooth)).getcolors()}
        for smooth in (False, True)
    )
    assert sharp == {(*RED, 255), (*GREEN, 255), (0, 0, 0, 0)}
    assert len(smooth) > 10


# -- sets of models, and files of them ------------------------------------------------------


def _made_up() -> ModelSet:
    """A box, a nameless thing, and one that is cut off."""

    def read(index: int) -> Model:
        if index == 12:
            raise struct.error("too short")
        return Model((_square(RED, image=_holes(0), mode="cutout"),), {"parts": index})

    entries = [ModelEntry(3, "box"), ModelEntry(7), ModelEntry(12, "broken")]
    return ModelSet(entries, read)


def test_a_set_knows_its_models() -> None:
    models = _made_up()
    assert len(models) == 3 and 7 in models and 4 not in models
    assert models.entry(3).name == "box"
    box = models.read(3)
    assert (box.triangles, box.size, box.details) == (2, (2, 2, 0), {"parts": 3})
    for call in (models.entry, models.read):
        with pytest.raises(IndexError, match="no model 4"):
            call(4)
    with pytest.raises(InvalidDataError, match="model 12 is damaged"):
        models.read(12)
    assert Model(()).size == (0, 0, 0)


def test_export_writes_a_file_for_each(tmp_path: Path) -> None:
    damaged = []
    files = export_models(
        _made_up(), tmp_path / "out", report=lambda e, error: damaged.append(e.index)
    )
    assert [file.name for file in files] == ["0003_box.glb", "0007.glb"]
    assert damaged == [12]
    [picture] = export_models(
        _made_up(), tmp_path, [7], kind="png", size=30, view=FRONT
    )
    with Image.open(picture) as image:
        assert (image.size, image.mode) == ((30, 30), "RGBA")
        assert image.getpixel((22, 15)) == (0, 0, 0, 255)  # blue, as red shows it
    with pytest.raises(IndexError):
        export_models(_made_up(), tmp_path, [4])
    with pytest.raises(InvalidDataError):
        export_models(_made_up(), tmp_path, [12])


def _glb(path: Path) -> tuple[dict, bytes]:
    data = path.read_bytes()
    magic, version, size, length, kind = struct.unpack_from("<4s3I4s", data)
    assert (magic, version, size, kind) == (b"glTF", 2, len(data), b"JSON")
    rest = 20 + length
    size, kind = struct.unpack_from("<I4s", data, rest)
    assert kind == b"BIN\0" and rest + 8 + size == len(data)
    return json.loads(data[20:rest]), data[rest + 8 :]


def test_a_glb_has_the_triangles_and_their_looks(tmp_path: Path) -> None:
    holes = _holes(0)
    write_glb(
        [
            _square(RED, image=holes, mode="cutout", smooth=False),
            _square(z=1.0, image=holes, mode="blend", alpha=0.5),
            _square(z=2.0, mode="add"),
            Surface(np.zeros((0, 3, 3))),
        ],
        tmp_path / "a.glb",
        "box",
    )
    found, data = _glb(tmp_path / "a.glb")
    [mesh] = found["meshes"]
    assert mesh["name"] == found["nodes"][0]["name"] == "box"
    assert len(mesh["primitives"]) == 3 and len(found["images"]) == 1
    looks = found["materials"]
    assert [look["alphaMode"] for look in looks] == ["MASK", "BLEND", "BLEND"]
    assert looks[1]["pbrMetallicRoughness"]["baseColorFactor"][3] == 0.5
    assert looks[2]["emissiveFactor"] == [1, 1, 1]

    def numbers(accessor: int) -> np.ndarray:
        entry = found["accessors"][accessor]
        view = found["bufferViews"][entry["bufferView"]]
        kind = {5126: "<f4", 5125: "<u4"}[entry["componentType"]]
        part = data[view["byteOffset"] : view["byteOffset"] + view["byteLength"]]
        return np.frombuffer(part, kind).reshape(entry["count"], -1)

    first = mesh["primitives"][0]
    points = numbers(first["attributes"]["POSITION"])
    faces = numbers(first["indices"]).reshape(-1)
    assert len(points) == 4  # corners that are the same are there once
    assert points[faces].reshape(2, 3, 3) == pytest.approx(_square().positions)
    assert numbers(first["attributes"]["COLOR_0"])[0].tolist() == [1, 0, 0]
    entry = found["accessors"][first["attributes"]["POSITION"]]
    assert (entry["min"], entry["max"]) == ([-1, -1, 0], [1, 1, 0])


# -- made-up installs -----------------------------------------------------------------------


def _uw1_program() -> bytes:
    """The table of the other program (:func:`_synthetic_executable`) as the first game has
    it: at no place of its own, with four bytes for the colours."""
    model = bytearray(_synthetic_executable()[0x54D8A + 0x100 :][:0x100])
    at = model.index(struct.pack("<2H", 0x00BC, 0x2682))
    struct.pack_into("<H", model, at + 2, 0x2922)
    data = bytearray(0x8000)
    table, colors = 0x200, 0x7000
    struct.pack_into("<I", data, table, UW1_SIGNATURE)
    struct.pack_into("<H", data, table + 0x18 * 2, 0x100)
    start = table + UW1_BASE + 0x100
    data[start : start + len(model)] = model
    data[colors : colors + len(UW1_INFO_ROWS)] = UW1_INFO_ROWS
    row = colors + (0x18 - 3) * 4
    data[row : row + 4] = bytes((0x02, 0x8C, 0xCA, 1 << 5 | 1))
    return bytes(data)


def _install(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, dict, _meta.Flavor]:
    """An install of the game with 3D models in it."""
    if game_id in ("u5laz", "u9"):
        return _moving_install(game_id, workspace, monkeypatch)
    config_path, config, flavor = _pictures_install(game_id, workspace, monkeypatch)
    base = workspace / "game"
    (base / "DATA" / "TMOBJ.GR").write_bytes(_gr(1, 2, 3))
    if game_id == "uw1":
        (base / "UW.EXE").write_bytes(_uw1_program())
    else:
        program = bytearray(_synthetic_executable())
        row = 0x6908A + 0x18 * 5
        program[row + 3 : row + 5] = bytes((1, 2))
        (base / "UW2.EXE").write_bytes(program)
    strings = GameStrings({})
    monkeypatch.setattr(GameStrings, "from_file", lambda path: strings)
    return config_path, config, flavor


SETS: dict[str, dict] = {
    "u5laz": {
        "creatures": [(0, "Guard (m_c_man)", ""), (1, "m_c_statue", "")],
        "weapons": [(0, "m_w_axe", "")],
        "things": [
            (0, "Guard (m_i_altar)", ""), (1, "m_i_box", ""), (2, "m_i_door", ""),
        ],
        "ground": [(0, "t_floor", "")],
    },
    "uw1": {"things": [(0x18, "table", "")]},
    "uw2": {"things": [(0x18, "table", "")]},
    "u9": {
        "creatures": [(1, "Avatar", "")],
        "things": [
            (2, "Book", ""), (3, "Statue", ""), (4, "", "The game can't read it"),
        ],
    },
}  # fmt: skip


@pytest.mark.parametrize("game_id", GAMES)
def test_a_games_models_are_listed_and_drawn(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _install(game_id, workspace, monkeypatch)
    sets = _meta.list_models(flavor, config)
    assert [info.key for info in sets] == list(SETS[game_id])
    assert len({info.title for info in sets}) == len(sets)
    for info in sets:
        assert info.path.is_file() and info.notes[0] == info.path.name and info.noun
        assert info.args == {"model_set": info.key, "numbers": ""}
        models = info.open()
        assert [(e.index, e.name, e.note) for e in models.entries] == SETS[game_id][
            info.key
        ]
        for entry in models.entries:
            model = models.read(entry.index)
            assert model.triangles == model.details["triangles"] > 0
            assert model.details["textures"]
            assert max(model.size) > 0
            assert draw_model(model, (32, 32), samples=1).getbbox()


def _open(
    game_id: str, key: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> ModelSet:
    _, config, flavor = _install(game_id, workspace, monkeypatch)
    [info] = [i for i in _meta.list_models(flavor, config) if i.key == key]
    return info.open()


@pytest.mark.parametrize("game_id", ["uw1", "uw2"])
def test_furniture_has_the_programs_colours_and_textures(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    table = _open(game_id, "things", workspace, monkeypatch).read(0x18)
    assert table.details == {"triangles": 3, "textures": "TMOBJ.GR 1 to 2"}
    painted, textured = table.surfaces
    # ``_vga``: colour n has n as its red and a quarter of it as its green, 6 bits each.
    assert painted.colors is not None and painted.image is None
    assert (
        painted.colors[0].tolist()
        == [[0xCA % 64 * 255 // 63, 0xCA // 4 * 255 // 63, 40]] * 3
    )
    assert textured.mode == "cutout" and textured.image is not None
    assert textured.image.convert("RGB").getpixel((0, 0)) == (8, 0, 8)
    assert table.size[1] == 1.0  # up to the ceiling


def test_lazarus_uses_textures_there_are(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ground = _open("u5laz", "ground", workspace, monkeypatch)
    [floor] = ground.read(0).surfaces
    assert ground.read(0).details["textures"] == "b_t_xxx_floor"
    assert floor.image is not None and floor.mode == "solid"
    assert floor.image.getpixel((0, 0)) == (
        0,
        200,
        0,
    )  # the first by name, and not clear


def test_models_have_the_names_lazarus_gives_them_first(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _install("u5laz", workspace, monkeypatch)
    named = (
        "[t:template,n:%s] { [aspect] { model = %s; } [common] { screen_name = %s; } }"
    )
    krugs = named % ("krug", "m_c_man", "Krug") + named % ("sham", "m_c_statue", "Sham")
    folder = "world/contentdb/templates/"
    make_tank(
        workspace / "game" / GAME_FILES["logic"][0],
        {folder + "regular/krugs.gas": krugs.encode()},
    )
    make_tank(
        workspace / "lazarus" / "resources" / LAZARUS_FILES["lazarus_logic"],
        {folder + "lazarus/orcs.gas": (named % ("orc", "m_c_man", "Orc")).encode()},
        priority=1,  # the game goes through it after Dungeon Siege's
    )
    [creatures] = [
        info.open()
        for info in _meta.list_models(flavor, config)
        if info.key == "creatures"
    ]
    names = [entry.name for entry in creatures.entries]
    assert names == ["Orc, Krug (m_c_man)", "Sham (m_c_statue)"]


def test_u9_models_stand_upright(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    models = _open("u9", "creatures", workspace, monkeypatch)
    model = models.read(1)
    assert model.size == pytest.approx((0.5, 2.5, 0))  # Z is up in the file
    assert model.details == {"triangles": 2, "parts": 2, "textures": "1025"}
    [surface] = model.surfaces
    assert surface.image is not None


# -- the commands ---------------------------------------------------------------------------


def _run(config: Path, *argv: str):
    return CliRunner().invoke(app, ["--config", str(config), *argv])


def test_every_game_with_models_has_the_commands() -> None:
    assert [game.id for game in _meta.GAMES if game.models] == GAMES
    root = typer.main.get_command(app)
    for game in _meta.GAMES:
        commands = root.commands[game.cli_group].commands  # type: ignore[attr-defined]
        path = _meta.model_command(game.id)
        assert (path is None) != ("modelset-export" in commands), game.id
        assert (path is None) != _meta.has_models(game.id)
        if path is None:
            continue
        assert path == (game.cli_group, "modelset-export")
        for name, own in (
            ("list", set()),
            ("export", {"size", "turn", "tilt", "output"}),
        ):
            params = {p.name: p for p in commands[f"modelset-{name}"].params}
            assert set(params) - {"help"} == {
                "model_set",
                "numbers",
                "output_format",
                *own,
            }
            assert params["numbers"].opts == ["--models"]
            info = _meta.command_meta(game.cli_group, f"modelset-{name}")
            assert info is not None and info.subject == "models"
            assert info.action == ("view" if name == "list" else name)


@pytest.mark.parametrize("game_id", GAMES)
def test_the_listed_arguments_export_it(
    game_id: str, workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config_path, config, flavor = _install(game_id, workspace, monkeypatch)
    results = workspace / "results.json"
    monkeypatch.setenv(_results.RESULTS_ENV, str(results))
    monkeypatch.setattr("titan._cli_models.flavor_for", lambda game, mod: flavor)
    path = _meta.model_command(game_id)
    assert path is not None
    for info in _meta.list_models(flavor, config):
        last = info.open().entries[-1].index
        command = [*path, info.args["model_set"], "--models", f"{last}"]
        result = _run(config_path, *command)
        assert result.exit_code == 0, result.output
        file = json.loads(results.read_text(encoding="utf-8"))["outputs"][-1]
        assert Path(file).parent.name == info.key
        assert _glb(Path(file))[0]["meshes"][0]["primitives"]
        result = _run(config_path, *command, "--format", "png", "--size", "20")
        assert result.exit_code == 0, result.output
        file = json.loads(results.read_text(encoding="utf-8"))["outputs"][-1]
        with Image.open(file) as image:
            assert image.size == (20, 20) and image.getbbox()


def test_the_lists_as_text_and_json(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, _, flavor = _install("u9", workspace, monkeypatch)
    monkeypatch.setattr("titan._cli_models.flavor_for", lambda game, mod: flavor)

    def listed(*argv: str) -> str:
        result = _run(config, "u9", "modelset-list", *argv)
        assert result.exit_code == 0, result.output
        return result.output

    assert "creatures  People & creatures; sappear.flx" in listed()
    whole = listed("things")
    assert "Things \N{EM DASH} 3 models" in whole and "    2  Book" in whole
    assert "4    (The game can't read it)" in whole
    one = listed("creatures", "--models", "1")
    assert "size: 0.5 wide, 2.5 high, 0 deep" in one and "parts: 2" in one
    [row] = json.loads(listed("creatures", "--models", "1", "--format", "json"))[
        "models"
    ]
    assert row["size"] == [0.5, 2.5, 0] and row["details"]["textures"] == "1025"
    [first, *_] = json.loads(listed("--format", "json"))
    assert first["title"] == "People & creatures"


def test_what_isnt_there(workspace: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config, _, flavor = _install("u9", workspace, monkeypatch)
    monkeypatch.setattr("titan._cli_models.flavor_for", lambda game, mod: flavor)
    for argv, said in (
        (["modelset-list", "walls"], "no set called 'walls'"),
        (["modelset-list", "--models", "3"], "say which set"),
        (["modelset-export", "things", "--models", "1"], "there is no model 1"),
    ):
        result = _run(config, "u9", *argv)
        text = " ".join(
            result.output.replace("\N{BOX DRAWINGS LIGHT VERTICAL}", " ").split()
        )
        assert result.exit_code == 2 and said in text, result.output


def test_a_damaged_model_doesnt_stop_the_others(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config, _, flavor = _install("u9", workspace, monkeypatch)
    monkeypatch.setattr("titan._cli_models.flavor_for", lambda game, mod: flavor)
    path = workspace / "game" / "static" / "sappear.flx"
    data = bytearray(path.read_bytes())
    (start,) = struct.unpack_from("<I", data, 0x80 + 3 * 8)
    struct.pack_into("<I", data, start, 5000)  # so many parts can't be in there
    path.write_bytes(data)
    result = _run(config, "u9", "modelset-export", "things", "-o", "out")
    assert result.exit_code == EXIT_CODES["invalid-data"], result.output
    assert "ERROR: model 3" in result.output
    names = sorted(path.name for path in (workspace / "out").iterdir())
    assert names == ["0002_Book.glb", "0004.glb"]


@pytest.mark.parametrize(
    ("game_id", "file", "left"),
    [
        ("u5laz", "Resources/Objects.dsres", ["ground"]),
        ("u5laz", "Resources/Terrain.dsres", ["creatures", "weapons", "things"]),
        ("uw1", "UW.EXE", []),
        ("uw1", "DATA/PALS.DAT", []),
        ("uw2", "DATA/TMOBJ.GR", ["things"]),
        ("uw2", "DATA/ALLPALS.DAT", ["things"]),
        ("u9", "static/sappear.flx", []),
        ("u9", "static/TYPES.DAT", ["creatures", "things"]),
        ("u9", "static/bitmap16.flx", ["creatures", "things"]),
    ],
)
def test_what_is_listed_without_a_file(
    game_id: str,
    file: str,
    left: list[str],
    workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, config, flavor = _install(game_id, workspace, monkeypatch)
    (workspace / "game" / file).unlink(missing_ok=file.endswith("ALLPALS.DAT"))
    sets = _meta.list_models(flavor, config)
    assert [info.key for info in sets] == left
    for info in sets:
        models = info.open()
        for entry in models.entries:
            assert models.read(entry.index).surfaces


def test_a_damaged_program_is_said_to_be_damaged(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, config, flavor = _install("uw1", workspace, monkeypatch)
    (workspace / "game" / "UW.EXE").write_bytes(b"MZ" + bytes(0x9000))
    [info] = _meta.list_models(flavor, config)
    with pytest.raises(InvalidDataError):
        info.open()
