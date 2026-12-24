"""Draw a GLB scene to a picture with VTK/OpenGL, for any game's maps.

Each game has its own code to decode its world and write it as a GLB. This module
starts from that file, so the renderer can't acquire a second, subtly different copy
of those rules. Scenes are Y up with north at -Z.

Cameras use parallel projection, which keeps one scale across the whole map:
``south-high`` looks from due south at roughly 48 degrees elevation, so vertical
faces show; ``top`` is a plan view.

Needs the optional pyvista and vtk packages, imported only when rendering.
"""

from __future__ import annotations

__all__ = [
    "ANTI_ALIASING_MODES",
    "CAMERA_OFFSETS",
    "MAX_RENDER_EDGE",
    "SOUTH_HIGH_CAMERA_OFFSET",
    "TEXTURE_FILTERS",
    "RESOLUTION_PRESETS",
    "OrthographicCamera",
    "GlbRenderDiagnostics",
    "GlbRenderError",
    "GlbRenderResult",
    "GlbRendererUnavailableError",
    "fit_orthographic_camera",
    "render_glb",
    "resolve_render_size",
]

from dataclasses import asdict, dataclass
from itertools import product
from math import isfinite
from pathlib import Path
from typing import Any, Literal, cast

import numpy as np
from titan.errors import TitanError, UnsupportedError

SOUTH_HIGH_CAMERA_OFFSET = (0.0, 1.1, 1.0)
"""South camera offset in GLB X/elevation/presentation-Z axes.

Positive presentation Z is the south side of the scene. (A U9 region GLB gets there
with ``presentation_z = far_u9_y - u9_y``: native U9 Y increases northward.)
"""

CAMERA_OFFSETS = {"south-high": SOUTH_HIGH_CAMERA_OFFSET, "top": (0.0, 1.0, 0.0)}
"""Named views: from the south and above, or a plan view with north up."""

MAX_RENDER_EDGE = 16_384
RESOLUTION_PRESETS = {
    "full": MAX_RENDER_EDGE,
    "half": MAX_RENDER_EDGE // 2,
}
ANTI_ALIASING_MODES = ("none", "fxaa", "ssaa")
TEXTURE_FILTERS = ("nearest", "linear")


class GlbRenderError(TitanError):
    """Raised when a GLB cannot be rendered as requested."""


class GlbRendererUnavailableError(GlbRenderError, UnsupportedError):
    """Raised when optional PyVista/VTK rendering packages are unavailable."""


def resolve_render_size(
    resolution: str = "full",
    width: int | None = None,
    height: int | None = None,
) -> tuple[int, int]:
    """Resolve full/half square presets, with optional explicit dimensions."""
    try:
        preset_edge = RESOLUTION_PRESETS[resolution]
    except KeyError as error:
        choices = ", ".join(RESOLUTION_PRESETS)
        raise GlbRenderError(
            f"3D resolution must be one of {choices}, got {resolution!r}"
        ) from error
    if width is None and height is None:
        width = height = preset_edge
    elif width is None:
        width = height
    elif height is None:
        height = width
    if width is None or height is None:  # pragma: no cover - narrowed above
        raise GlbRenderError("could not resolve render dimensions")
    if not (1 <= width <= MAX_RENDER_EDGE):
        raise GlbRenderError(f"render width must be from 1 to {MAX_RENDER_EDGE} pixels")
    if not (1 <= height <= MAX_RENDER_EDGE):
        raise GlbRenderError(
            f"render height must be from 1 to {MAX_RENDER_EDGE} pixels"
        )
    return width, height


@dataclass(frozen=True)
class OrthographicCamera:
    """Fully fitted VTK camera values for a south-high orthographic view."""

    position: tuple[float, float, float]
    focal_point: tuple[float, float, float]
    view_up: tuple[float, float, float]
    parallel_scale: float
    clipping_range: tuple[float, float]
    projected_width: float
    projected_height: float


@dataclass(frozen=True)
class GlbRenderDiagnostics:
    """Machine-readable details of one VTK/OpenGL region render."""

    view: str
    projection: str
    width: int
    height: int
    actor_count: int
    textured_actor_count: int
    scene_bounds: tuple[float, float, float, float, float, float]
    camera: OrthographicCamera
    anti_aliasing: str
    texture_filter: str
    lighting: bool
    ambient_strength: float
    headlight_intensity: float
    vtk_version: str
    pyvista_version: str
    render_window_class: str
    open_gl_capabilities: str

    def to_dict(self) -> dict[str, object]:
        """Return JSON-ready render diagnostics."""
        result = asdict(self)
        result["camera"] = asdict(self.camera)
        return result


@dataclass(frozen=True)
class GlbRenderResult:
    """Written image path and diagnostics for a VTK region render."""

    image_path: Path
    diagnostics: GlbRenderDiagnostics


def _validated_bounds(
    bounds: tuple[float, float, float, float, float, float] | list[float],
) -> tuple[float, float, float, float, float, float]:
    if len(bounds) != 6 or not all(isfinite(float(value)) for value in bounds):
        raise GlbRenderError("scene has no finite visible bounds")
    result = (
        float(bounds[0]),
        float(bounds[1]),
        float(bounds[2]),
        float(bounds[3]),
        float(bounds[4]),
        float(bounds[5]),
    )
    if result[0] > result[1] or result[2] > result[3] or result[4] > result[5]:
        raise GlbRenderError("scene has invalid visible bounds")
    return result


def fit_orthographic_camera(
    bounds: tuple[float, float, float, float, float, float] | list[float],
    *,
    width: int,
    height: int,
    fit_margin: float = 1.04,
    view: str = "south-high",
    scene_bounds: tuple[float, float, float, float, float, float] | None = None,
) -> OrthographicCamera:
    """Fit all eight corners of ``bounds`` into a parallel view (:data:`CAMERA_OFFSETS`).

    *scene_bounds* is the whole scene, when ``bounds`` is only the part to show.
    """
    whole = _validated_bounds(scene_bounds or bounds)
    shown = _validated_bounds(bounds)
    if width < 1 or height < 1:
        raise GlbRenderError("render dimensions must be positive")
    if fit_margin < 1.0 or not isfinite(fit_margin):
        raise GlbRenderError("fit margin must be finite and at least 1.0")

    lower = np.asarray((shown[0], shown[2], shown[4]), dtype=np.float64)
    upper = np.asarray((shown[1], shown[3], shown[5]), dtype=np.float64)
    center = (lower + upper) / 2.0
    diagonal = max(float(np.linalg.norm(upper - lower)), 1.0)
    offset = np.asarray(CAMERA_OFFSETS[view], dtype=np.float64)
    offset /= np.linalg.norm(offset)
    position = center + offset * diagonal * 2.0
    forward = center - position
    forward /= np.linalg.norm(forward)

    # Straight down, "up" in the picture is north (-Z) instead of the sky.
    up = (0.0, 0.0, -1.0) if view == "top" else (0.0, 1.0, 0.0)
    view_up_hint = np.asarray(up, dtype=np.float64)
    right = np.cross(forward, view_up_hint)
    right /= np.linalg.norm(right)
    camera_up = np.cross(right, forward)
    camera_up /= np.linalg.norm(camera_up)

    corners = np.asarray(tuple(product(*zip(lower, upper))), dtype=np.float64)
    centered = corners - center
    projected_x = centered @ right
    projected_y = centered @ camera_up
    projected_width = float(projected_x.max() - projected_x.min())
    projected_height = float(projected_y.max() - projected_y.min())
    aspect = width / height
    parallel_scale = (
        max(
            projected_height / 2.0,
            projected_width / (2.0 * aspect),
            0.5,
        )
        * fit_margin
    )

    every = np.asarray(
        tuple(product(whole[0:2], whole[2:4], whole[4:6])), dtype=np.float64
    )
    depths = (every - position) @ forward
    depth_padding = max(diagonal * 0.05, 1.0)
    near = max(0.001, float(depths.min()) - depth_padding)
    far = max(near + 1.0, float(depths.max()) + depth_padding)
    return OrthographicCamera(
        position=(float(position[0]), float(position[1]), float(position[2])),
        focal_point=(float(center[0]), float(center[1]), float(center[2])),
        view_up=(
            float(camera_up[0]),
            float(camera_up[1]),
            float(camera_up[2]),
        ),
        parallel_scale=parallel_scale,
        clipping_range=(near, far),
        projected_width=projected_width,
        projected_height=projected_height,
    )


def _is_cutout(actor: Any) -> bool:
    """VTK blends this actor, but its texture is only holes and solid parts."""
    try:
        from vtkmodules.util.numpy_support import vtk_to_numpy
    except ImportError:  # the renderer has reported a missing VTK before this
        return False

    texture = actor.GetProperty().GetTexture("albedoTex") or actor.GetTexture()
    if not actor.GetForceTranslucent() or texture is None:
        return False
    material = actor.GetProperty()
    if (
        material.GetOpacity() < 1.0
        or any(material.GetEmissiveFactor())
        and (material.GetTexture("emissiveTex") is None)
    ):
        return False  # faded or glowing as a whole, whatever its texture
    texture.Update()
    pixels = texture.GetInput().GetPointData().GetScalars()
    if pixels is None or pixels.GetNumberOfComponents() != 4:
        return False
    alpha = vtk_to_numpy(pixels)[:, 3]
    return bool(np.mean((alpha > 32) & (alpha < 224)) <= 0.5)


def _configure_actor_textures(actor: Any, *, interpolate: bool) -> int:
    """Enable stable minification on every glTF texture attached to an actor."""
    textures: list[Any] = []
    direct = actor.GetTexture()
    if direct is not None:
        textures.append(direct)
    prop = actor.GetProperty()
    for name in ("albedoTex", "emissiveTex", "normalTex", "materialTex", "ormTex"):
        texture = prop.GetTexture(name)
        if texture is not None and texture not in textures:
            textures.append(texture)
    for texture in textures:
        texture.MipmapOn()
        if interpolate:
            texture.InterpolateOn()
        else:
            texture.InterpolateOff()
        texture.SetMaximumAnisotropicFiltering(8)
    return int(bool(textures))


def _capabilities(render_window: Any) -> str:
    try:
        return str(render_window.ReportCapabilities()).strip()
    except Exception:  # pragma: no cover - backend-specific diagnostic only
        return ""


def render_glb(
    scene_path: str | Path,
    output_path: str | Path,
    *,
    width: int = 4096,
    height: int = 4096,
    fit_margin: float = 1.04,
    anti_aliasing: Literal["none", "fxaa", "ssaa"] = "fxaa",
    texture_filter: Literal["nearest", "linear"] = "linear",
    lighting: bool = True,
    ambient_strength: float = 0.3,
    headlight_intensity: float = 1.25,
    background: str = "#0c1118",
    background_top: str = "#526171",
    view: str = "south-high",
    solid_cutouts: bool = False,
    frame: tuple[float, float, float, float, float, float] | None = None,
) -> GlbRenderResult:
    """Render one Titan region GLB using VTK/OpenGL, by default from the south.

    VTK draws every texture with alpha as glass, in no particular order, so a far
    leaf can cover a near trunk. *solid_cutouts* draws leaves, fences and the like
    as solid, and only water, mist and glass see-through.

    The picture shows the whole scene, or only *frame*: its lowest and highest X,
    then Y, then Z.
    """
    scene = Path(scene_path)
    output = Path(output_path)
    if not scene.is_file():
        raise GlbRenderError(f"scene GLB not found: {scene}")
    if scene.suffix.lower() != ".glb":
        raise GlbRenderError("scene input must be a .glb file")
    if not (1 <= width <= MAX_RENDER_EDGE):
        raise GlbRenderError(f"render width must be from 1 to {MAX_RENDER_EDGE} pixels")
    if not (1 <= height <= MAX_RENDER_EDGE):
        raise GlbRenderError(
            f"render height must be from 1 to {MAX_RENDER_EDGE} pixels"
        )
    if anti_aliasing not in ANTI_ALIASING_MODES:
        raise GlbRenderError(
            f"anti-aliasing must be one of {', '.join(ANTI_ALIASING_MODES)}"
        )
    if texture_filter not in TEXTURE_FILTERS:
        raise GlbRenderError(
            f"texture filter must be one of {', '.join(TEXTURE_FILTERS)}"
        )
    if not (0.0 <= ambient_strength <= 1.0) or not isfinite(ambient_strength):
        raise GlbRenderError("ambient strength must be finite and from 0.0 to 1.0")
    if view not in CAMERA_OFFSETS:
        raise GlbRenderError(f"view must be one of {', '.join(CAMERA_OFFSETS)}")
    if headlight_intensity < 0.0 or not isfinite(headlight_intensity):
        raise GlbRenderError("headlight intensity must be finite and non-negative")
    try:
        import pyvista as pv
        import vtk  # type: ignore[import-untyped]
    except ImportError as error:
        raise GlbRendererUnavailableError(
            "pyvista and vtk are required for 3D map rendering"
        ) from error

    output.parent.mkdir(parents=True, exist_ok=True)
    import_window = vtk.vtkRenderWindow()
    import_window.SetOffScreenRendering(1)
    importer = vtk.vtkGLTFImporter()
    importer.SetFileName(str(scene))
    importer.SetRenderWindow(import_window)
    plotter = None
    try:
        importer.Update()
        imported_renderer = importer.GetRenderer()
        actors = imported_renderer.GetActors()
        actor_count = actors.GetNumberOfItems()
        if actor_count == 0:
            raise GlbRenderError("scene GLB contains no visible actors")

        plotter = pv.Plotter(off_screen=True, window_size=[width, height])
        plotter = cast(Any, plotter)
        plotter.set_background(background, top=background_top)
        actors.InitTraversal()
        textured_actor_count = 0
        for _ in range(actor_count):
            actor = actors.GetNextActor()
            textured_actor_count += _configure_actor_textures(
                actor, interpolate=texture_filter == "linear"
            )
            if solid_cutouts and _is_cutout(actor):
                actor.ForceTranslucentOff()
                actor.ForceOpaqueOn()
                # An opaque actor ignores alpha, so the holes have to be cut here. The
                # limit is low because alpha thins out when a texture is shrunk.
                # What is left must be fully solid, or it mixes with whatever was
                # drawn before it, often only the background.
                actor.GetShaderProperty().AddFragmentShaderReplacement(
                    "//VTK::Light::Impl",
                    True,
                    "//VTK::Light::Impl\n"
                    "if (texture(albedoTex, tcoordVCVSOutput).a < 0.3) discard;\n"
                    "gl_FragData[0].a = 1.0;\n",
                    False,
                )
            if lighting:
                actor.GetProperty().SetAmbient(ambient_strength)
            plotter.renderer.AddActor(actor)

        if lighting:
            plotter.enable_lightkit()
            headlight = vtk.vtkLight()
            headlight.SetLightTypeToHeadlight()
            headlight.SetColor(1.0, 1.0, 1.0)
            headlight.SetIntensity(headlight_intensity)
            plotter.renderer.AddLight(headlight)
        if anti_aliasing != "none":
            plotter.enable_anti_aliasing(anti_aliasing)

        scene_bounds = _validated_bounds(plotter.renderer.ComputeVisiblePropBounds())
        camera = fit_orthographic_camera(
            frame or scene_bounds,
            scene_bounds=scene_bounds,
            width=width,
            height=height,
            fit_margin=fit_margin,
            view=view,
        )
        plotter.camera_position = [
            camera.position,
            camera.focal_point,
            camera.view_up,
        ]
        plotter.camera.enable_parallel_projection()
        plotter.camera.parallel_scale = camera.parallel_scale
        plotter.camera.clipping_range = camera.clipping_range
        plotter.screenshot(str(output), return_img=False)
        render_window = plotter.render_window
        diagnostics = GlbRenderDiagnostics(
            view=view,
            projection="orthographic",
            width=width,
            height=height,
            actor_count=actor_count,
            textured_actor_count=textured_actor_count,
            scene_bounds=scene_bounds,
            camera=camera,
            anti_aliasing=anti_aliasing,
            texture_filter=texture_filter,
            lighting=lighting,
            ambient_strength=ambient_strength,
            headlight_intensity=headlight_intensity,
            vtk_version=vtk.vtkVersion.GetVTKVersion(),
            pyvista_version=pv.__version__,
            render_window_class=render_window.GetClassName(),
            open_gl_capabilities=_capabilities(render_window),
        )
    except GlbRenderError:
        raise
    except Exception as error:
        raise GlbRenderError(f"VTK could not render {scene}: {error}") from error
    finally:
        if plotter is not None:
            plotter.close()
        import_window.Finalize()
    return GlbRenderResult(image_path=output, diagnostics=diagnostics)
