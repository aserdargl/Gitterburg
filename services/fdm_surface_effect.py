from __future__ import annotations

from dataclasses import dataclass
from dataclasses import replace

import numpy as np

from core.analysis import MeshStats
from services.fdm_surface_effect_constants import (
    FDM_DEFAULT_LAYER_THICKNESS,
    FDM_DEFAULT_NOZZLE_DIAMETER,
    FDM_MIN_POSITIVE_VALUE,
    FDM_MAX_REFINED_FACES,
    FDM_MAX_REFINEMENT_PASSES,
    FDM_PROFILE_LAYER_THICKNESS,
    FDM_PROFILE_NOZZLE_DIAMETER,
    FDM_RIDGE_ALTERNATE_RATIO,
    FDM_RIDGE_NOZZLE_RATIO,
)
from services.model_entities import GeneratedModel
from services.model_mesh_parts import materialize_model_mesh


@dataclass(frozen=True)
class FdmSurfaceEffectResult:
    """FDM surface-layer geometry and metrics."""

    model: GeneratedModel
    metrics: dict[str, float | int | bool]


def apply_fdm_surface_effect(model: GeneratedModel, profile: dict) -> FdmSurfaceEffectResult:
    """Refine the target surface and apply layer and nozzle displacement."""
    model = replace(model)
    vertices, faces = materialize_model_mesh(model)
    mesh_size = float(profile.get("mesh_size") or 0.0)
    vertices, faces = _refine_surface(vertices, faces, mesh_size)
    layer_thickness = _positive_profile_value(profile, FDM_PROFILE_LAYER_THICKNESS, FDM_DEFAULT_LAYER_THICKNESS)
    nozzle_diameter = _positive_profile_value(profile, FDM_PROFILE_NOZZLE_DIAMETER, FDM_DEFAULT_NOZZLE_DIAMETER)
    vertices, metrics = _effect_vertices(vertices, layer_thickness, nozzle_diameter)
    result_model = _model_with_effect(model, vertices, faces, profile, metrics)
    return FdmSurfaceEffectResult(result_model, metrics)


def _positive_profile_value(profile: dict, key: str, default: float) -> float:
    return max(float(profile.get(key, default) or default), FDM_MIN_POSITIVE_VALUE)


def _refine_surface(vertices: np.ndarray, faces: np.ndarray, mesh_size: float) -> tuple[np.ndarray, np.ndarray]:
    if not len(faces) or not np.isfinite(mesh_size) or mesh_size <= 0.0:
        return vertices, faces
    import pyvista as pv

    mesh = pv.PolyData.from_regular_faces(vertices, faces)
    for _ in range(FDM_MAX_REFINEMENT_PASSES):
        # A complete pass preserves shared edges. VTK can truncate a capped pass.
        if mesh.n_cells * 4 > FDM_MAX_REFINED_FACES:
            break
        refined = mesh.subdivide_adaptive(max_edge_len=mesh_size, max_n_passes=1)
        if refined.n_cells == mesh.n_cells:
            break
        mesh = refined
    return np.asarray(mesh.points), np.asarray(mesh.regular_faces, dtype=np.int32)


def _effect_vertices(vertices: np.ndarray, layer_thickness: float, nozzle_diameter: float) -> tuple[np.ndarray, dict]:
    if vertices.size == 0:
        return vertices, {"enabled": False, "layer_count": 0}
    source = np.asarray(vertices, dtype=np.float64)
    height = (source[:, 2] - np.min(source[:, 2])) / layer_thickness
    layer_index = np.floor(height)
    fraction = height - layer_index
    span = np.minimum(1.0, height.max() - layer_index)
    layer_progress = fraction / np.where(span > 0.0, span, 1.0)
    adjusted = source.copy()
    # Keep a positive Z slope through each layer so vertical faces cannot collapse.
    adjusted[:, 2] -= 0.8 * layer_thickness * fraction * (1.0 - layer_progress)
    adjusted[:, :2] += _ridge_offsets(source[:, :2], height, nozzle_diameter)
    return adjusted, _metrics(source, adjusted, layer_thickness, nozzle_diameter, layer_index)


def _ridge_offsets(xy_values: np.ndarray, height: np.ndarray, nozzle_diameter: float) -> np.ndarray:
    # Use one continuous XY scale per height, including at the center of the model.
    center = (xy_values.min(axis=0) + xy_values.max(axis=0)) * 0.5
    radial = xy_values - center
    radius = max(float(np.linalg.norm(radial, axis=1).max()), FDM_MIN_POSITIVE_VALUE)
    ridge = nozzle_diameter * FDM_RIDGE_NOZZLE_RATIO
    alternating = 1.0 + FDM_RIDGE_ALTERNATE_RATIO * (1.0 - np.cos(np.pi * height)) * 0.5
    return radial * (ridge * alternating / radius)[:, None]


def _metrics(
    source: np.ndarray,
    adjusted: np.ndarray,
    layer_thickness: float,
    nozzle_diameter: float,
    layer_index: np.ndarray,
) -> dict[str, float | int | bool]:
    return {
        "enabled": True,
        "layer_thickness": float(layer_thickness),
        "nozzle_diameter": float(nozzle_diameter),
        "layer_count": int(np.unique(layer_index).size),
        "max_z_shift": float(np.max(np.abs(adjusted[:, 2] - source[:, 2]))),
        "max_xy_shift": float(np.max(np.linalg.norm(adjusted[:, :2] - source[:, :2], axis=1))),
    }


def _model_with_effect(model: GeneratedModel, vertices: np.ndarray, faces: np.ndarray, profile: dict, metrics: dict) -> GeneratedModel:
    payload = dict(getattr(model, "profile", {}) or {})
    payload["fdm_printing"] = dict(profile)
    payload["fdm_layer_metrics"] = dict(metrics)
    return replace(
        model, vertices=vertices, faces=faces, stats=_stats(model.stats, vertices, faces),
        profile=payload, title=f"{model.title} - FDM", display_mesh=None,
        beam_preview_geometry=None, wall_layer_parts=None, volume_mesh=None,
    )


def _stats(previous: MeshStats, vertices: np.ndarray, faces: np.ndarray) -> MeshStats:
    return MeshStats(previous.relative_density, previous.porosity, previous.solid_volume, _surface_area(vertices, faces))


def _surface_area(vertices: np.ndarray, faces: np.ndarray) -> float:
    if vertices.size == 0 or faces.size == 0:
        return 0.0
    edge_a = vertices[faces[:, 1]] - vertices[faces[:, 0]]
    edge_b = vertices[faces[:, 2]] - vertices[faces[:, 0]]
    return float(np.sum(0.5 * np.linalg.norm(np.cross(edge_a, edge_b), axis=1)))

