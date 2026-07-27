from __future__ import annotations

from dataclasses import dataclass
from dataclasses import replace

import numpy as np

from core.analysis import MeshStats
from services.fdm_surface_effect_constants import (
    FDM_DEFAULT_LAYER_THICKNESS,
    FDM_DEFAULT_NOZZLE_DIAMETER,
    FDM_MIN_POSITIVE_VALUE,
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
    """Apply layer-thickness stair steps and nozzle-scale surface ridges."""
    vertices, _faces = materialize_model_mesh(model)
    layer_thickness = _positive_profile_value(profile, FDM_PROFILE_LAYER_THICKNESS, FDM_DEFAULT_LAYER_THICKNESS)
    nozzle_diameter = _positive_profile_value(profile, FDM_PROFILE_NOZZLE_DIAMETER, FDM_DEFAULT_NOZZLE_DIAMETER)
    vertices, metrics = _effect_vertices(vertices, layer_thickness, nozzle_diameter)
    result_model = _model_with_effect(model, vertices, profile, metrics)
    return FdmSurfaceEffectResult(result_model, metrics)


def _positive_profile_value(profile: dict, key: str, default: float) -> float:
    return max(float(profile.get(key, default) or default), FDM_MIN_POSITIVE_VALUE)


def _effect_vertices(vertices: np.ndarray, layer_thickness: float, nozzle_diameter: float) -> tuple[np.ndarray, dict]:
    if vertices.size == 0:
        return vertices, {"enabled": False, "layer_count": 0}
    source = np.asarray(vertices, dtype=np.float32)
    layer_index, snapped_z = _layerized_z(source[:, 2], layer_thickness)
    adjusted = source.copy()
    adjusted[:, 2] = snapped_z
    adjusted[:, :2] += _ridge_offsets(source[:, :2], layer_index, nozzle_diameter)
    return adjusted, _metrics(source, adjusted, layer_thickness, nozzle_diameter, layer_index)


def _layerized_z(z_values: np.ndarray, layer_thickness: float) -> tuple[np.ndarray, np.ndarray]:
    z_min = float(np.min(z_values))
    layer_index = np.floor(np.maximum(z_values - z_min, 0.0) / layer_thickness).astype(np.int32)
    snapped_z = z_min + layer_index.astype(np.float32) * float(layer_thickness)
    return layer_index, snapped_z.astype(np.float32, copy=False)


def _ridge_offsets(xy_values: np.ndarray, layer_index: np.ndarray, nozzle_diameter: float) -> np.ndarray:
    radial = _radial_directions(xy_values)
    ridge = nozzle_diameter * FDM_RIDGE_NOZZLE_RATIO
    alternating = 1.0 + ((layer_index % 2).astype(np.float32) * FDM_RIDGE_ALTERNATE_RATIO)
    return radial * (ridge * alternating)[:, None]


def _radial_directions(xy_values: np.ndarray) -> np.ndarray:
    center = np.mean(xy_values, axis=0)
    vectors = xy_values - center
    lengths = np.linalg.norm(vectors, axis=1)
    safe_lengths = np.where(lengths > FDM_MIN_POSITIVE_VALUE, lengths, 1.0)
    return (vectors / safe_lengths[:, None]).astype(np.float32)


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


def _model_with_effect(model: GeneratedModel, vertices: np.ndarray, profile: dict, metrics: dict) -> GeneratedModel:
    payload = dict(getattr(model, "profile", {}) or {})
    payload["fdm_printing"] = dict(profile)
    payload["fdm_layer_metrics"] = dict(metrics)
    return replace(model, vertices=vertices, stats=_stats(model.stats, vertices, model.faces), profile=payload, title=f"{model.title} - FDM")


def _stats(previous: MeshStats, vertices: np.ndarray, faces: np.ndarray) -> MeshStats:
    return MeshStats(previous.relative_density, previous.porosity, previous.solid_volume, _surface_area(vertices, faces))


def _surface_area(vertices: np.ndarray, faces: np.ndarray) -> float:
    if vertices.size == 0 or faces.size == 0:
        return 0.0
    edge_a = vertices[faces[:, 1]] - vertices[faces[:, 0]]
    edge_b = vertices[faces[:, 2]] - vertices[faces[:, 0]]
    return float(np.sum(0.5 * np.linalg.norm(np.cross(edge_a, edge_b), axis=1)))

