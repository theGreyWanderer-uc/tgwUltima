"""Render an exported Ultima IX region GLB through VTK/OpenGL.

The U9 GLB exporter is the primary scene builder: it decodes terrain, water, fixed
and nonfixed objects, model transforms, materials and textures. Drawing the result
is the same for every game and lives in :mod:`titan._render_glb`; this module keeps
U9's names for it, and U9's manifest.
"""

from __future__ import annotations

__all__ = [
    "ANTI_ALIASING_MODES",
    "CAMERA_OFFSETS",
    "MAX_VTK_RENDER_EDGE",
    "SOUTH_HIGH_CAMERA_OFFSET",
    "TEXTURE_FILTERS",
    "VTK_RESOLUTION_PRESETS",
    "U9OrthographicCamera",
    "U9VtkRenderDiagnostics",
    "U9VtkRenderError",
    "U9VtkRenderResult",
    "U9VtkUnavailableError",
    "fit_south_high_orthographic_camera",
    "render_region_glb",
    "resolve_vtk_render_size",
]

from dataclasses import dataclass
from functools import wraps
from typing import Any

from titan._render_glb import (
    ANTI_ALIASING_MODES,
    CAMERA_OFFSETS,
    SOUTH_HIGH_CAMERA_OFFSET,
    TEXTURE_FILTERS,
    render_glb,
)
from titan._render_glb import MAX_RENDER_EDGE as MAX_VTK_RENDER_EDGE
from titan._render_glb import RESOLUTION_PRESETS as VTK_RESOLUTION_PRESETS
from titan._render_glb import GlbRenderDiagnostics as U9VtkRenderDiagnostics
from titan._render_glb import GlbRenderError as U9VtkRenderError
from titan._render_glb import GlbRendererUnavailableError as U9VtkUnavailableError
from titan._render_glb import GlbRenderResult
from titan._render_glb import OrthographicCamera as U9OrthographicCamera
from titan._render_glb import (
    fit_orthographic_camera as fit_south_high_orthographic_camera,
)
from titan._render_glb import resolve_render_size as resolve_vtk_render_size


@dataclass(frozen=True)
class U9VtkRenderResult(GlbRenderResult):
    """Written image path and diagnostics for a VTK region render."""

    def manifest(self) -> dict[str, object]:
        """Return a JSON-ready render manifest."""
        return {
            "format": "titan-u9-vtk-region-render-v1",
            "image": self.image_path.name,
            "diagnostics": self.diagnostics.to_dict(),
        }


@wraps(render_glb)
def render_region_glb(*args: Any, **options: Any) -> U9VtkRenderResult:
    options.setdefault("solid_cutouts", True)  # sails and leaves aren't glass
    result = render_glb(*args, **options)
    return U9VtkRenderResult(result.image_path, result.diagnostics)
