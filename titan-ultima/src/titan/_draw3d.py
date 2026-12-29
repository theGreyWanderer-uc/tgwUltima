"""Draw triangles into a picture with NumPy alone.

Enough for looking at one model of a game: textures, holes and glass in them, light from the
viewer's side, a camera that turns around the model. It needs no graphics card and no library
for one, so it works wherever titan does. ``_render_glb`` draws whole maps.
"""

from __future__ import annotations

__all__ = ["Ball", "Surface", "View", "ball_around", "draw_surfaces"]

import math
from dataclasses import dataclass
from typing import Iterable, Literal, Optional, Sequence

import numpy as np
from PIL import Image

Mode = Literal["solid", "cutout", "blend", "add"]

_FIELD = math.radians(30)
"""How wide the camera sees: narrow, so that a model keeps its proportions."""
_BATCH = 1 << 20
"""Pixels looked at in one go, which bounds the memory that large triangles take."""
_LAYERS = 8
"""Panes of glass behind each other that are drawn; the ones farther back are left out."""
_SAME = 1e-5
"""How little two distances differ that are the same but for rounding."""
_LIGHT = np.array([-0.35, 0.55, 0.76])
"""Where the light is, as the viewer sees it: over the left shoulder."""
_SHADOW = 0.42
"""How bright a side is that no light falls on."""


@dataclass(frozen=True)
class View:
    """Where the camera is. It looks at the middle of the model."""

    turn: float = 30.0
    """Degrees it has gone around the model, to its left as seen from the front; 0 = in front."""
    tilt: float = 15.0
    """Degrees above the model, up to 90; below it when negative."""
    zoom: float = 1.0
    """1 = the model just fits, however it's turned."""


@dataclass(frozen=True)
class Ball:
    """What the picture is to hold. Several pictures with the same one have the same scale."""

    center: tuple[float, float, float]
    radius: float


@dataclass(frozen=True)
class Surface:
    """Triangles that are drawn the same way. Y is up; the front of a model looks along Z."""

    positions: np.ndarray
    """``(n, 3, 3)``: the corners of *n* triangles."""
    uvs: Optional[np.ndarray] = None
    """``(n, 3, 2)``: their places in the texture, which repeats; 0, 0 is its top left."""
    normals: Optional[np.ndarray] = None
    """``(n, 3, 3)``, for surfaces that look round. Without, each triangle is flat."""
    image: Optional[Image.Image] = None
    colors: Optional[np.ndarray] = None
    """``(n, 3, 3)``, 0 to 255: the colour at each corner, multiplied with the texture's."""
    mode: Mode = "solid"
    """``"cutout"``: transparent pixels of the texture are holes; ``"blend"``: they are glass;
    ``"add"``: the surface glows."""
    alpha: float = 1.0
    lit: bool = True
    smooth: bool = True
    """Whether the texture's pixels melt into each other when it's enlarged."""


@dataclass
class _Pixels:
    """Pixels that triangles cover: which one, by which triangle, and where in that."""

    place: np.ndarray
    triangle: np.ndarray
    weights: np.ndarray
    """``(n, 3)``, one for each corner, with the perspective taken into account."""
    near: np.ndarray
    """1 / distance."""

    def __getitem__(self, chosen: np.ndarray | slice) -> _Pixels:
        return _Pixels(
            self.place[chosen],
            self.triangle[chosen],
            self.weights[chosen],
            self.near[chosen],
        )

    @classmethod
    def join(cls, parts: Sequence[_Pixels]) -> _Pixels:
        if not parts:
            none = np.zeros(0, np.int64)
            return cls(
                none, none, np.zeros((0, 3), np.float32), np.zeros(0, np.float32)
            )
        return cls(
            np.concatenate([part.place for part in parts]),
            np.concatenate([part.triangle for part in parts]),
            np.concatenate([part.weights for part in parts]),
            np.concatenate([part.near for part in parts]),
        )


def ball_around(positions: Iterable[np.ndarray]) -> Ball:
    """The ball that holds *positions*, each an array of points."""
    points = [part.reshape(-1, 3) for part in positions if part.size]
    if not points:
        return Ball((0.0, 0.0, 0.0), 1.0)
    every = np.concatenate(points)
    middle = (every.min(axis=0) + every.max(axis=0)) / 2
    radius = float(np.sqrt(((every - middle) ** 2).sum(axis=1).max()))
    return Ball((float(middle[0]), float(middle[1]), float(middle[2])), radius or 1.0)


def _camera(view: View) -> np.ndarray:
    """The rotation that puts the model before the camera."""
    turn, tilt = math.radians(-view.turn), math.radians(view.tilt)
    around = [
        [math.cos(turn), 0.0, math.sin(turn)],
        [0.0, 1.0, 0.0],
        [-math.sin(turn), 0.0, math.cos(turn)],
    ]
    over = [
        [1.0, 0.0, 0.0],
        [0.0, math.cos(tilt), -math.sin(tilt)],
        [0.0, math.sin(tilt), math.cos(tilt)],
    ]
    return np.array(over) @ np.array(around)


def _cover(points: np.ndarray, near: np.ndarray, width: int, height: int) -> _Pixels:
    """The pixels whose middle is in a triangle. *points* ``(n, 3, 2)`` are the corners in the
    picture, *near* ``(n, 3)`` is 1 / distance of each."""
    a, b, c = points[:, 0], points[:, 1], points[:, 2]
    area = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1])
    area -= (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    low = np.floor(np.clip(points.min(axis=1), 0, (width, height))).astype(np.int64)
    high = np.ceil(np.clip(points.max(axis=1), 0, (width, height))).astype(np.int64)
    size = high - low
    seen = np.flatnonzero((np.abs(area) > 1e-9) & (size > 0).all(axis=1))
    # Triangles of about the same size are looked at together, each in a box of that size.
    boxes = np.ceil(np.log2(size[seen])).astype(np.int64)
    found: list[_Pixels] = []
    for across, down in sorted({(int(x), int(y)) for x, y in boxes}):
        same = seen[(boxes == (across, down)).all(axis=1)]
        step = max(1, _BATCH >> (across + down))
        for start in range(0, len(same), step):
            some = same[start : start + step]
            column = low[some, 0, None] + np.arange(1 << across)
            row = low[some, 1, None] + np.arange(1 << down)
            corners = points[some]
            scale = 1 / area[some]
            x = column + 0.5 - corners[:, 0, 0, None]
            y = row + 0.5 - corners[:, 0, 1, None]
            to_b = (corners[:, 1] - corners[:, 0]) * scale[:, None]
            to_c = (corners[:, 2] - corners[:, 0]) * scale[:, None]
            # Each corner's weight is a sum of a part from the column and one from the row.
            second = (
                (x * to_c[:, 1, None]).astype(np.float32)[:, None, :]
                - (y * to_c[:, 0, None]).astype(np.float32)[:, :, None]
            )  # fmt: skip
            third = (
                (y * to_b[:, 0, None]).astype(np.float32)[:, :, None]
                - (x * to_b[:, 1, None]).astype(np.float32)[:, None, :]
            )  # fmt: skip
            first = 1 - second - third
            inside = (first >= 0) & (second >= 0) & (third >= 0)
            inside &= (column < width)[:, None, :] & (row < height)[:, :, None]
            at = np.flatnonzero(inside)
            which, rest = np.divmod(at, 1 << (across + down))
            i, j = np.divmod(rest, 1 << across)
            triangle = some[which]
            weights = np.stack([part.ravel()[at] for part in (first, second, third)], 1)
            weights *= near[triangle]
            total = weights.sum(axis=1)
            weights /= total[:, None]
            place = row[which, i] * width + column[which, j]
            found.append(_Pixels(place, triangle, weights, total))
    return _Pixels.join(found)


def _texture(image: np.ndarray, uv: np.ndarray, smooth: bool) -> np.ndarray:
    """The colours of *image* ``(h, w, 4)`` at *uv*, 0 to 255."""
    height, width = image.shape[:2]
    x, y = uv[:, 0] * width, uv[:, 1] * height
    flat = image.reshape(-1, 4)
    if not smooth:
        column = np.floor(x).astype(np.int64) % width
        return flat[(np.floor(y).astype(np.int64) % height) * width + column]
    x, y = x - 0.5, y - 0.5
    left, top = np.floor(x), np.floor(y)
    across = (x - left).astype(np.float32)[:, None]
    down = (y - top).astype(np.float32)[:, None]
    left, top = left.astype(np.int64) % width, top.astype(np.int64) % height
    right, bottom = (left + 1) % width, ((top + 1) % height) * width
    top = top * width
    upper = flat[top + left] * (1 - across) + flat[top + right] * across
    lower = flat[bottom + left] * (1 - across) + flat[bottom + right] * across
    return upper * (1 - down) + lower * down


@dataclass
class _Paint:
    """A surface, ready to give pixels their colour."""

    surface: Surface
    image: Optional[np.ndarray]
    light: np.ndarray
    """``(n, 3)``: how bright each corner is."""

    def colors(self, pixels: _Pixels) -> np.ndarray:
        """Red, green, blue and alpha of *pixels*, 0 to 255; light not yet counted in."""
        surface, triangle = self.surface, pixels.triangle
        if self.image is not None and surface.uvs is not None:
            uv = np.einsum("nc,ncx->nx", pixels.weights, surface.uvs[triangle])
            found = _texture(self.image, uv, surface.smooth).astype(np.float32)
        else:
            found = np.full((len(triangle), 4), 255, np.float32)
        if surface.colors is not None:
            tint = np.einsum("nc,ncx->nx", pixels.weights, surface.colors[triangle])
            found[:, :3] *= (tint / 255).astype(np.float32)
        return found

    def shade(self, pixels: _Pixels) -> np.ndarray:
        return (pixels.weights * self.light[pixels.triangle]).sum(axis=1)


def _light(surface: Surface, positions: np.ndarray, camera: np.ndarray) -> np.ndarray:
    """How bright the corners are. *positions* are seen from the camera. Sides that look away
    are lit as their other side is: many models are open at the back."""
    if not surface.lit:
        return np.ones(positions.shape[:2], np.float32)
    if surface.normals is None:
        flat = np.cross(
            positions[:, 1] - positions[:, 0], positions[:, 2] - positions[:, 0]
        )
        normals = np.repeat(flat[:, None, :], 3, axis=1)
    else:
        normals = surface.normals @ camera.T
    length = np.sqrt((normals**2).sum(axis=2, keepdims=True))
    normals = normals / np.where(length > 0, length, 1)
    facing = normals.mean(axis=1)[:, 2]
    normals = normals * np.where(facing < 0, -1, 1)[:, None, None]
    falling = np.clip(normals @ (_LIGHT / np.sqrt((_LIGHT**2).sum())), 0, 1)
    return (_SHADOW + (1.05 - _SHADOW) * falling).astype(np.float32)


def draw_surfaces(
    surfaces: Sequence[Surface],
    size: tuple[int, int],
    view: View = View(),
    *,
    ball: Optional[Ball] = None,
    samples: int = 2,
) -> Image.Image:
    """The *surfaces* from *view* as an RGBA image of *size*, transparent around the model.

    Each pixel is the mean of *samples* × *samples*; 1 is quickest. *ball* is what the picture
    is to hold, the model itself unless it's given.
    """
    surfaces = [surface for surface in surfaces if len(surface.positions)]
    ball = ball or ball_around(surface.positions for surface in surfaces)
    canvas = Image.new("RGBA", size)
    if not surfaces:
        return canvas
    camera = _camera(view)
    distance = ball.radius / math.sin(_FIELD / 2)
    focal = min(size) * samples / 2 / math.tan(_FIELD / 2) * view.zoom
    seen = np.concatenate([surface.positions for surface in surfaces])
    seen = (seen - np.array(ball.center)) @ camera.T
    away = np.maximum(distance - seen[:, :, 2], distance * 1e-3)
    points = np.stack([seen[:, :, 0] / away, -seen[:, :, 1] / away], axis=2) * focal
    points += np.array(size) * samples / 2

    # Only the part of the picture with the model in it is drawn.
    low = np.clip(np.floor(points.min(axis=(0, 1)) / samples), 0, size).astype(int)
    high = np.clip(np.ceil(points.max(axis=(0, 1)) / samples), 0, size).astype(int)
    columns, rows = (int(side) for side in np.maximum(high - low, 0))
    if not columns or not rows:
        return canvas
    width, height = columns * samples, rows * samples
    pixels = _cover(
        points - low * samples, (1 / away).astype(np.float32), width, height
    )

    # Every triangle knows its surface, and pixels are sorted by it: each has a run of them.
    starts = np.cumsum([0, *(len(surface.positions) for surface in surfaces)])
    pixels = pixels[np.argsort(pixels.triangle, kind="stable")]
    runs = np.searchsorted(pixels.triangle, starts)
    paints, parts = [], []
    for number, surface in enumerate(surfaces):
        first, last = starts[number], starts[number + 1]
        image = surface.image and np.asarray(surface.image.convert("RGBA"))
        light = _light(surface, seen[first:last], camera)
        paints.append(_Paint(surface, image, light))
        part = pixels[slice(runs[number], runs[number + 1])]
        part.triangle = part.triangle - first
        parts.append(part)

    color = np.zeros((width * height, 4), np.float32)
    front = np.zeros(width * height, np.float32)  # 1 / distance of what is drawn there
    modes = [surface.mode for surface in surfaces]
    for part, mode in zip(parts, modes):
        if mode == "solid":
            np.maximum.at(front, part.place, part.near)
    # What has holes hides only what isn't in them, and glass nothing.
    for number, mode in enumerate(modes):
        if mode == "solid":
            continue
        part = parts[number] = _in_front(parts[number], front)
        if mode == "cutout":
            part = parts[number] = part[paints[number].colors(part)[:, 3] >= 128]
            np.maximum.at(front, part.place, part.near)
    for paint, part, mode in zip(paints, parts, modes):
        if mode in ("solid", "cutout"):
            part = part[part.near == front[part.place]]
            shown = paint.colors(part)
            shown[:, :3] *= paint.shade(part)[:, None]
            shown[:, 3] = 255
            color[part.place] = np.minimum(shown, 255)
    glass = [n for n, mode in enumerate(modes) if mode in ("blend", "add")]
    _draw_glass(color, front, paints, [(n, parts[n]) for n in glass])

    picture = color.reshape(height, width, 4)
    if samples > 1:
        picture[:, :, :3] *= picture[:, :, 3:] / 255
        picture = picture.reshape(rows, samples, columns, samples, 4).mean((1, 3))
        solid = picture[:, :, 3:]
        picture[:, :, :3] *= 255 / np.where(solid > 0, solid, 255)
    drawn = np.clip(picture + 0.5, 0, 255).astype(np.uint8)
    canvas.paste(Image.fromarray(drawn, "RGBA"), (int(low[0]), int(low[1])))
    return canvas


def _in_front(pixels: _Pixels, front: np.ndarray) -> _Pixels:
    """Those of *pixels* that nothing drawn hides."""
    return pixels[pixels.near > front[pixels.place]]


def _draw_glass(
    color: np.ndarray,
    front: np.ndarray,
    paints: Sequence[_Paint],
    glass: Sequence[tuple[int, _Pixels]],
) -> None:
    """Draw what one can look through over the rest, from the back to the front."""
    pixels = [(n, _in_front(part, front)) for n, part in glass]
    pixels = [(n, part) for n, part in pixels if len(part.place)]
    if not pixels:
        return
    place = np.concatenate([part.place for _n, part in pixels])
    near = np.concatenate([part.near for _n, part in pixels])
    pane_of = np.concatenate([np.full(len(part.place), n) for n, part in pixels])
    shown, adds = [], []
    for number, part in pixels:
        paint = paints[number]
        found = paint.colors(part)
        found[:, :3] *= paint.shade(part)[:, None]
        found[:, 3] *= paint.surface.alpha
        shown.append(found)
        adds.append(np.full(len(found), paint.surface.mode == "add"))
    over, glows = np.concatenate(shown), np.concatenate(adds)
    order = np.lexsort((-near, place))  # each pixel's panes together, the nearest first
    place, near, pane_of = place[order], near[order], pane_of[order]
    # A pixel on the edge between two triangles of a pane is in both, but shown once.
    again = (place[1:] == place[:-1]) & (pane_of[1:] == pane_of[:-1])
    again &= near[:-1] - near[1:] <= near[1:] * _SAME
    once = np.r_[True, ~again]
    place, over, glows = place[once], over[order][once], glows[order][once]
    starts = np.flatnonzero(np.r_[True, place[1:] != place[:-1]])
    depth = np.arange(len(place)) - np.repeat(
        starts, np.diff(np.r_[starts, len(place)])
    )
    for layer in range(min(_LAYERS, int(depth.max()) + 1) - 1, -1, -1):
        some = depth == layer
        at, pane, glow = place[some], np.minimum(over[some], 255), glows[some]
        alpha = pane[:, 3:] / 255
        below = color[at]
        under = below[:, 3:] / 255
        whole = np.where(
            glow[:, None], np.maximum(under, alpha), alpha + under * (1 - alpha)
        )
        mixed = pane[:, :3] * alpha
        mixed += below[:, :3] * under * np.where(glow[:, None], 1, 1 - alpha)
        color[at, :3] = np.minimum(mixed / np.where(whole > 0, whole, 1), 255)
        color[at, 3] = whole[:, 0] * 255
