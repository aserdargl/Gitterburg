"""Worker-safe preparation of reusable GPU texture preview geometry."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pyvista as pv

from services.result import Result
from services.texture.adaptive_preparation import prepare_adaptive_texture_mesh
from services.texture.preview_proxy import TexturePreviewSource
from services.texture.preview_proxy import build_texture_preview_source


@dataclass(frozen=True)
class TextureGpuPreviewTaskResult:
    """Carry one bounded proxy from the worker to the render thread."""

    preview_payload: tuple[np.ndarray, np.ndarray]
    selected_faces: frozenset[int]


def build_texture_gpu_preview_task(source_payload, selected_faces, max_faces, resolution_mm) -> Result[TextureGpuPreviewTaskResult]:
    """Build a bounded preview mesh without performing CPU displacement."""
    source = pv.PolyData(source_payload[0], source_payload[1])
    result = build_gpu_texture_preview_source(source, selected_faces, max_faces, resolution_mm)
    if not result.is_success:
        return Result.fail(result.error)
    preview = result.value
    payload = np.asarray(preview.mesh.points).copy(), np.asarray(preview.mesh.faces).copy()
    return Result.ok(TextureGpuPreviewTaskResult(payload, frozenset(preview.selected_faces)))


def build_gpu_texture_preview_source(mesh, selected_faces, max_faces, resolution_mm) -> Result[TexturePreviewSource]:
    """Build a bounded proxy and refine it to the requested preview resolution."""
    proxy_result = build_texture_preview_source(mesh, selected_faces, max_faces)
    if not proxy_result.is_success:
        return Result.fail(proxy_result.error)
    proxy = proxy_result.value
    refined_result = prepare_adaptive_texture_mesh(proxy.mesh, proxy.selected_faces, resolution_mm, max_faces)
    if not refined_result.is_success:
        return Result.fail(refined_result.error)
    refined = refined_result.value
    return Result.ok(TexturePreviewSource(refined.mesh, refined.selected_faces, proxy.is_proxy or refined.refined))
