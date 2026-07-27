from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from core.analysis import MeshStats
from services.hybrid_structure_metrics_constants import (
    HYBRID_BLEND_AXIS_KEY,
    HYBRID_DEFAULT_AXIS,
    HYBRID_MERGE_REGIONS_KEY,
    HYBRID_STRUCTURES_KEY,
    METRIC_GENERATOR_KEY,
    METRIC_NAME_KEY,
    METRIC_POROSITY_KEY,
    METRIC_SOLID_VOLUME_KEY,
    METRIC_SURFACE_AREA_KEY,
    METRIC_THICKNESS_APPROXIMATE_KEY,
    METRIC_THICKNESS_KEY,
    STRUCTURE_DEFAULT_NAME,
    STRUCTURE_GENERATOR_KEY,
    STRUCTURE_NAME_KEY,
)
from services.merge_coordinate import build_merge_coordinate
from services.model_service_constants import DENSITY_CONTROL_MODE, MERGE_AXIS_KEY, THICKNESS_CONTROL_MODE_KEY
from services.sequential_structure_boundaries import structure_boundaries
from services.tpms_morphology import is_zero_thickness_tpms_surface


@dataclass(frozen=True)
class HybridMetricsInput:
    """Data needed to calculate per-structure Hybrid metrics."""

    values: dict[str, Any]
    signed_field: np.ndarray
    mask: np.ndarray
    real_x: np.ndarray
    real_y: np.ndarray
    real_z: np.ndarray
    vertices: np.ndarray
    faces: np.ndarray
    stats: MeshStats
    thicknesses: tuple[float, ...]


@dataclass(frozen=True)
class _StructureMetricContext:
    input_data: HybridMetricsInput
    structure: dict[str, Any]
    index: int
    valid: np.ndarray
    solid: np.ndarray
    face_regions: np.ndarray
    face_areas: np.ndarray


def calculate_hybrid_structure_metrics(input_data: HybridMetricsInput) -> list[dict[str, Any]]:
    """Calculate region-attributed metrics for every Hybrid structure."""
    structures = input_data.values.get(HYBRID_STRUCTURES_KEY, [])
    if not structures or len(input_data.thicknesses) != len(structures):
        return []
    voxel_regions = _voxel_regions(input_data, len(structures))
    face_regions, face_areas = _face_metrics(input_data, len(structures))
    return [_structure_metrics(input_data, structure, index, voxel_regions, face_regions, face_areas) for index, structure in enumerate(structures)]


def _voxel_regions(input_data: HybridMetricsInput, count: int) -> np.ndarray:
    lengths = _grid_lengths(input_data.real_x, input_data.real_y, input_data.real_z)
    coordinate = build_merge_coordinate(_merge_axis(input_data.values), input_data.real_x, input_data.real_y, input_data.real_z, lengths)
    boundaries = structure_boundaries(input_data.values.get(HYBRID_MERGE_REGIONS_KEY, []), count - 1)
    return np.searchsorted(boundaries, coordinate.values, side="right")


def _face_metrics(input_data: HybridMetricsInput, count: int) -> tuple[np.ndarray, np.ndarray]:
    if not len(input_data.faces):
        return np.asarray([], dtype=int), np.asarray([], dtype=float)
    triangles = input_data.vertices[input_data.faces]
    centers = np.mean(triangles, axis=1)
    areas = 0.5 * np.linalg.norm(np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0]), axis=1)
    return _point_regions(input_data, centers, count), areas


def _point_regions(input_data: HybridMetricsInput, points: np.ndarray, count: int) -> np.ndarray:
    minimums = np.asarray([np.min(input_data.real_x), np.min(input_data.real_y), np.min(input_data.real_z)])
    lengths = _grid_lengths(input_data.real_x, input_data.real_y, input_data.real_z)
    local = points - minimums
    coordinate = build_merge_coordinate(_merge_axis(input_data.values), local[:, 0], local[:, 1], local[:, 2], lengths)
    boundaries = structure_boundaries(input_data.values.get(HYBRID_MERGE_REGIONS_KEY, []), count - 1)
    return np.searchsorted(boundaries, coordinate.values, side="right")


def _structure_metrics(
    input_data: HybridMetricsInput,
    structure: dict[str, Any],
    index: int,
    voxel_regions: np.ndarray,
    face_regions: np.ndarray,
    face_areas: np.ndarray,
) -> dict[str, Any]:
    valid = np.asarray(input_data.mask, dtype=bool) & (voxel_regions == index)
    solid = _structure_solid_mask(input_data, valid)
    context = _StructureMetricContext(input_data, structure, index, valid, solid, face_regions, face_areas)
    return _metric_payload(context)


def _structure_solid_mask(input_data: HybridMetricsInput, valid: np.ndarray) -> np.ndarray:
    if is_zero_thickness_tpms_surface(input_data.values):
        return np.zeros_like(valid, dtype=bool)
    return valid & (np.asarray(input_data.signed_field) <= 0.0)


def _metric_payload(context: _StructureMetricContext) -> dict[str, Any]:
    payload = _structure_identity(context.structure, context.index)
    payload.update({
        METRIC_SOLID_VOLUME_KEY: _solid_volume(context.input_data, context.solid),
        METRIC_POROSITY_KEY: _porosity(context.valid, context.solid),
        METRIC_THICKNESS_KEY: float(context.input_data.thicknesses[context.index]),
        METRIC_THICKNESS_APPROXIMATE_KEY: _is_approximate(context.structure),
        METRIC_SURFACE_AREA_KEY: _surface_area(context),
    })
    return payload


def _is_approximate(structure: dict[str, Any]) -> bool:
    return str(structure.get(THICKNESS_CONTROL_MODE_KEY, DENSITY_CONTROL_MODE)) == DENSITY_CONTROL_MODE


def _surface_area(context: _StructureMetricContext) -> float:
    if not context.face_areas.size:
        return 0.0
    return float(np.sum(context.face_areas[context.face_regions == context.index]))


def _structure_identity(structure: dict[str, Any], index: int) -> dict[str, str]:
    name = str(structure.get(STRUCTURE_NAME_KEY, f"S{index + 1}"))
    generator = str(structure.get(STRUCTURE_GENERATOR_KEY, structure.get(STRUCTURE_NAME_KEY, STRUCTURE_DEFAULT_NAME)))
    return {METRIC_NAME_KEY: name, METRIC_GENERATOR_KEY: generator}


def _solid_volume(input_data: HybridMetricsInput, solid: np.ndarray) -> float:
    all_solid = np.asarray(input_data.mask, dtype=bool) & (np.asarray(input_data.signed_field) <= 0.0)
    total = int(np.count_nonzero(all_solid))
    return 0.0 if total == 0 else float(input_data.stats.solid_volume) * int(np.count_nonzero(solid)) / total


def _porosity(valid: np.ndarray, solid: np.ndarray) -> float:
    total = int(np.count_nonzero(valid))
    return 1.0 if total == 0 else 1.0 - int(np.count_nonzero(solid)) / total


def _grid_lengths(real_x: np.ndarray, real_y: np.ndarray, real_z: np.ndarray) -> list[float]:
    return [float(np.max(grid) - np.min(grid)) for grid in (real_x, real_y, real_z)]


def _merge_axis(values: dict[str, Any]) -> str:
    return str(values.get(MERGE_AXIS_KEY, values.get(HYBRID_BLEND_AXIS_KEY, HYBRID_DEFAULT_AXIS)))
