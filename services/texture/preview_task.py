"""Worker-safe Texture preview pipeline."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pyvista as pv

from services.result import Result
from services.texture.displacement import apply_displacement
from services.texture.equation_displacement import apply_equation_displacement
from services.texture.preview_proxy import build_texture_preview_source
from services.texture.surface_style_catalog import TEXTURE_OPERATION_EQUATION


@dataclass(frozen=True)
class TexturePreviewTaskResult:
    """Carry worker-owned preview and reusable proxy arrays."""

    preview_payload: tuple[np.ndarray, np.ndarray]
    selected_faces: frozenset[int]
    proxy_payload: tuple[np.ndarray, np.ndarray]
    proxy_selected_faces: frozenset[int]


def build_texture_preview_task(
    source_payload, selected_faces, operation, options, max_faces, proxy_payload=None, proxy_selected_faces=None
) -> Result[TexturePreviewTaskResult]:
    """Build one bounded preview without touching UI-owned VTK objects."""
    proxy_result = _preview_source(source_payload, selected_faces, max_faces, proxy_payload, proxy_selected_faces)
    if not proxy_result.is_success:
        return Result.fail(proxy_result.error)
    proxy = proxy_result.value
    displaced_result = _displace(proxy.mesh, proxy.selected_faces, operation, options)
    if not displaced_result.is_success:
        return Result.fail(displaced_result.error)
    return Result.ok(_task_result(displaced_result.value, proxy.mesh, proxy.selected_faces))


def _preview_source(source_payload, selected_faces, max_faces, proxy_payload, proxy_selected_faces):
    if proxy_payload is not None:
        from services.texture.preview_proxy import TexturePreviewSource

        proxy = TexturePreviewSource(_mesh_from_payload(proxy_payload), set(proxy_selected_faces), True)
        return Result.ok(proxy)
    return build_texture_preview_source(_mesh_from_payload(source_payload), selected_faces, max_faces)


def _displace(mesh, selected_faces, operation, options) -> Result:
    if operation == TEXTURE_OPERATION_EQUATION:
        return apply_equation_displacement(mesh, set(selected_faces), **options)
    return Result.ok(apply_displacement(mesh, selected_faces, **options))


def _task_result(preview, proxy, selected_faces) -> TexturePreviewTaskResult:
    selected = frozenset(selected_faces)
    return TexturePreviewTaskResult(_mesh_payload(preview), selected, _mesh_payload(proxy), selected)


def _mesh_payload(mesh) -> tuple[np.ndarray, np.ndarray]:
    return np.asarray(mesh.points, dtype=np.float64).copy(), np.asarray(mesh.faces, dtype=np.int64).copy()


def _mesh_from_payload(payload) -> pv.PolyData:
    return pv.PolyData(payload[0], payload[1])
