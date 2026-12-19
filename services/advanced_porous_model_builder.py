from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter
from typing import Any, Callable

import numpy as np

from services.sandwich_rounding import rounded_sandwich_union
from services.sandwich_rounding_constants import ROUNDING_HALF_CELL, SANDWICH_ROUNDING_KEY

from core.analysis import MeshStats, extract_partitioned_solid_mesh
from services.fdm_layer_quantizer import quantize_vertices_to_fdm_layers
from services.fdm_printing_metadata import add_fdm_profile, append_fdm_description
from services.advanced_porous_domain import AdvancedPorousModel
from services.advanced_porous_model_builder_constants import (
    BOUNDARY_KEY,
    BOUNDARY_LAYER_DIRECTION_KEY,
    BOUNDARY_LAYER_THICKNESS_KEY,
    BOUNDARY_LAYERS_ENABLED_KEY,
    DEFAULT_BOUNDARY,
    DEFAULT_BOUNDARY_DIRECTION,
    DEFAULT_LENGTH,
    DEFAULT_RADIUS,
    HEIGHT_KEY,
    LENGTH_KEY,
    MESH_EXTRACT_KEY,
    MIN_LENGTH,
    MIN_SPACING,
    RADIUS_KEY,
    SANDWICH_ENABLED_KEY,
    SANDWICH_AXIS_KEY,
    SANDWICH_THICKNESS_KEY,
    TOTAL_PROFILE_KEY,
    WIDTH_KEY,
)


@dataclass(frozen=True)
class BinaryModelBuildInput:
    """Input payload for building an advanced porous model from a binary field."""

    binary: np.ndarray
    values: dict[str, Any]
    title: str
    description: str
    visualization_field: np.ndarray | None
    visualization_label: str
    profile: dict[str, float]


@dataclass(frozen=True)
class BinaryModelBuildDependencies:
    """Geometry helpers used by the advanced porous model builder."""

    boundary_layer_pad_voxels: Callable[[dict[str, Any], tuple[float, float, float], tuple[int, int, int]], tuple[int, int, int, int, int, int]]
    boundary_layer_mask: Callable[[np.ndarray, np.ndarray, np.ndarray, tuple[float, float, float], dict[str, Any]], np.ndarray]
    boundary_mask: Callable[[np.ndarray, np.ndarray, np.ndarray, tuple[float, float, float], str, float], np.ndarray]
    force_mixed_binary: Callable[[np.ndarray, np.ndarray], np.ndarray]
    int3: Callable[[Any], tuple[int, int, int]]
    mesh_area: Callable[[np.ndarray, np.ndarray], float]
    real_coordinate_grids: Callable[[tuple[int, int, int], tuple[float, float, float]], tuple[np.ndarray, np.ndarray, np.ndarray]]
    resolution_profile: Callable[[dict[str, Any], tuple[int, int, int], int | None], dict[str, float]]


@dataclass(frozen=True)
class _BinaryGeometry:
    binary: np.ndarray
    lengths: tuple[float, float, float]
    object_lengths: tuple[float, float, float]
    object_offset: tuple[float, float, float]
    shape: tuple[int, int, int]


@dataclass(frozen=True)
class _FieldGeometry:
    binary: np.ndarray
    signed_field: np.ndarray
    mask: np.ndarray
    real_x: np.ndarray
    real_y: np.ndarray
    real_z: np.ndarray


def build_advanced_porous_model_from_binary(
    input_data: BinaryModelBuildInput,
    dependencies: BinaryModelBuildDependencies,
) -> AdvancedPorousModel:
    """Build an advanced porous model from a binary solid/void field."""
    geometry = _binary_geometry(input_data, dependencies)
    field_geometry = _field_geometry(input_data, dependencies, geometry)
    vertices, faces = _extract_mesh(field_geometry, input_data.values, input_data.profile, geometry.lengths)
    return AdvancedPorousModel(**_model_payload(input_data, dependencies, geometry, field_geometry, vertices, faces))


def _binary_geometry(input_data: BinaryModelBuildInput, dependencies: BinaryModelBuildDependencies) -> _BinaryGeometry:
    object_lengths = _object_lengths(input_data.values)
    binary, lengths, object_offset = _sandwich_binary(np.asarray(input_data.binary, dtype=bool), input_data.values, object_lengths)
    binary, lengths, object_offset = _boundary_padded_binary(binary, input_data.values, dependencies, object_lengths, lengths, object_offset)
    return _BinaryGeometry(binary, lengths, object_lengths, object_offset, dependencies.int3(binary.shape))


def _object_lengths(values: dict[str, Any]) -> tuple[float, float, float]:
    return (
        max(float(values.get(LENGTH_KEY, DEFAULT_LENGTH)), MIN_LENGTH),
        max(float(values.get(WIDTH_KEY, DEFAULT_LENGTH)), MIN_LENGTH),
        max(float(values.get(HEIGHT_KEY, DEFAULT_LENGTH)), MIN_LENGTH),
    )


def _sandwich_binary(
    binary: np.ndarray,
    values: dict[str, Any],
    object_lengths: tuple[float, float, float],
) -> tuple[np.ndarray, tuple[float, float, float], tuple[float, float, float]]:
    sandwich_thickness = _sandwich_thickness(values)
    if sandwich_thickness <= 0.0:
        return binary, object_lengths, (0.0, 0.0, 0.0)
    from services.sandwich_dimensions import AXES, PANEL_DIMENSION_PREFIX
    if any(PANEL_DIMENSION_PREFIX + axis in values for axis in AXES):
        from services.binary_sandwich_dimensions import sized_binary_sandwich
        return sized_binary_sandwich(binary, values, object_lengths, sandwich_thickness)
    from services.sandwich_axis import normalized_sandwich_axis, sandwich_axis_index

    axis = normalized_sandwich_axis(values)
    axis_index = sandwich_axis_index(axis)
    pad_voxels = _sandwich_pad_voxels(binary, object_lengths, sandwich_thickness, axis_index)
    padded = _with_sandwich_panels(binary, pad_voxels, axis_index)
    padded = _round_binary_sandwich(binary, padded, pad_voxels, axis_index, object_lengths, values)
    return padded, _sandwich_lengths(object_lengths, sandwich_thickness, axis), _sandwich_offset(sandwich_thickness, axis_index)


def _sandwich_thickness(values: dict[str, Any]) -> float:
    return float(values.get(SANDWICH_THICKNESS_KEY, 0.0)) if bool(values.get(SANDWICH_ENABLED_KEY)) else 0.0


def _sandwich_pad_voxels(binary: np.ndarray, object_lengths: tuple[float, float, float], thickness: float, axis_index: int) -> int:
    spacing = object_lengths[axis_index] / max(binary.shape[axis_index] - 1, 1)
    return max(int(round(thickness / max(spacing, MIN_SPACING))), 1)


def _with_sandwich_panels(binary: np.ndarray, pad_voxels: int, axis_index: int) -> np.ndarray:
    padding = [(0, 0), (0, 0), (0, 0)]
    padding[axis_index] = (pad_voxels, pad_voxels)
    padded = np.pad(binary, padding, mode="constant", constant_values=False)
    lower = [slice(None), slice(None), slice(None)]
    lower[axis_index] = slice(0, pad_voxels)
    upper = [slice(None), slice(None), slice(None)]
    upper[axis_index] = slice(-pad_voxels, None)
    padded[tuple(lower)] = True
    padded[tuple(upper)] = True
    return padded


def _sandwich_lengths(object_lengths: tuple[float, float, float], thickness: float, axis: str) -> tuple[float, float, float]:
    from services.sandwich_axis import with_axis_increment

    lengths = with_axis_increment(object_lengths, axis, 2.0 * thickness)
    return (lengths[0], lengths[1], lengths[2])


def _sandwich_offset(thickness: float, axis_index: int) -> tuple[float, float, float]:
    offset = [0.0, 0.0, 0.0]
    offset[axis_index] = thickness
    return (offset[0], offset[1], offset[2])


def _boundary_padded_binary(
    binary: np.ndarray,
    values: dict[str, Any],
    dependencies: BinaryModelBuildDependencies,
    object_lengths: tuple[float, float, float],
    lengths: tuple[float, float, float],
    object_offset: tuple[float, float, float],
) -> tuple[np.ndarray, tuple[float, float, float], tuple[float, float, float]]:
    boundary_pad = dependencies.boundary_layer_pad_voxels(values, lengths, dependencies.int3(binary.shape))
    return (binary, lengths, object_offset) if not any(boundary_pad) else _apply_boundary_padding(binary, boundary_pad, lengths, object_lengths, object_offset)


def _apply_boundary_padding(
    binary: np.ndarray,
    boundary_pad: tuple[int, int, int, int, int, int],
    lengths: tuple[float, float, float],
    object_lengths: tuple[float, float, float],
    object_offset: tuple[float, float, float],
) -> tuple[np.ndarray, tuple[float, float, float], tuple[float, float, float]]:
    spacing = _axis_spacing(binary, lengths, object_lengths)
    padded = np.pad(binary, _pad_width(boundary_pad), mode="constant", constant_values=False)
    return padded, _padded_lengths(lengths, boundary_pad, spacing), _padded_offset(object_offset, boundary_pad, spacing)


def _axis_spacing(binary: np.ndarray, lengths: tuple[float, float, float], object_lengths: tuple[float, float, float]) -> tuple[float, float, float]:
    return (
        lengths[0] / max(binary.shape[0] - 1, 1),
        lengths[1] / max(binary.shape[1] - 1, 1),
        lengths[2] / max(binary.shape[2] - 1, 1),
    )


def _pad_width(boundary_pad: tuple[int, int, int, int, int, int]) -> tuple[tuple[int, int], tuple[int, int], tuple[int, int]]:
    return ((boundary_pad[0], boundary_pad[1]), (boundary_pad[2], boundary_pad[3]), (boundary_pad[4], boundary_pad[5]))


def _padded_lengths(
    lengths: tuple[float, float, float],
    boundary_pad: tuple[int, int, int, int, int, int],
    spacing: tuple[float, float, float],
) -> tuple[float, float, float]:
    return (
        lengths[0] + (boundary_pad[0] + boundary_pad[1]) * spacing[0],
        lengths[1] + (boundary_pad[2] + boundary_pad[3]) * spacing[1],
        lengths[2] + (boundary_pad[4] + boundary_pad[5]) * spacing[2],
    )


def _padded_offset(
    object_offset: tuple[float, float, float],
    boundary_pad: tuple[int, int, int, int, int, int],
    spacing: tuple[float, float, float],
) -> tuple[float, float, float]:
    return (
        object_offset[0] + boundary_pad[0] * spacing[0],
        object_offset[1] + boundary_pad[2] * spacing[1],
        object_offset[2] + boundary_pad[4] * spacing[2],
    )


def _field_geometry(
    input_data: BinaryModelBuildInput,
    dependencies: BinaryModelBuildDependencies,
    geometry: _BinaryGeometry,
) -> _FieldGeometry:
    real_x, real_y, real_z = dependencies.real_coordinate_grids(geometry.shape, geometry.lengths)
    object_real_x, object_real_y, object_real_z = _object_coordinates(real_x, real_y, real_z, geometry.object_offset)
    mask = _combined_mask(input_data.values, dependencies, geometry, object_real_x, object_real_y, object_real_z)
    binary = dependencies.force_mixed_binary((geometry.binary & mask) | dependencies.boundary_layer_mask(object_real_x, object_real_y, object_real_z, geometry.object_lengths, input_data.values), mask)
    signed_field = _signed_field(binary, mask)
    return _FieldGeometry(binary, signed_field, mask, real_x, real_y, real_z)


def _object_coordinates(
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    object_offset: tuple[float, float, float],
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    return real_x - object_offset[0], real_y - object_offset[1], real_z - object_offset[2]


def _combined_mask(
    values: dict[str, Any],
    dependencies: BinaryModelBuildDependencies,
    geometry: _BinaryGeometry,
    object_real_x: np.ndarray,
    object_real_y: np.ndarray,
    object_real_z: np.ndarray,
) -> np.ndarray:
    boundary = dependencies.boundary_mask(
        object_real_x,
        object_real_y,
        object_real_z,
        geometry.object_lengths,
        str(values.get(BOUNDARY_KEY, DEFAULT_BOUNDARY)),
        float(values.get(RADIUS_KEY, DEFAULT_RADIUS)),
    )
    layer = dependencies.boundary_layer_mask(object_real_x, object_real_y, object_real_z, geometry.object_lengths, values)
    if values.get(SANDWICH_ENABLED_KEY):
        from services.model_service_shape_fields import _outward_sandwich_signed_field
        from services.sandwich_axis import normalized_sandwich_axis, sandwich_axis_index
        coordinates = [object_real_x, object_real_y, object_real_z]
        axis = normalized_sandwich_axis(values)
        normal = sandwich_axis_index(axis)
        coordinates[normal] = coordinates[normal] + float(values[SANDWICH_THICKNESS_KEY])
        panel = _outward_sandwich_signed_field(*coordinates, geometry.object_lengths, str(values.get(BOUNDARY_KEY, DEFAULT_BOUNDARY)), float(values.get(RADIUS_KEY, DEFAULT_RADIUS)), float(values[SANDWICH_THICKNESS_KEY]), axis, values)
        boundary = boundary | (panel <= 0) | geometry.binary
    return boundary | layer


def _signed_field(binary: np.ndarray, mask: np.ndarray) -> np.ndarray:
    signed_field = np.where(binary, -1.0, 1.0).astype(np.float32, copy=False)
    signed_field[~mask] = 1.0
    return signed_field


def generated_transform(values, lengths):
    if not values.get("twist_after_generated"):
        return None
    return {"lengths": tuple(float(n) for n in lengths),
            "system": values.get("twist_system", "cartesian"),
            "components": dict(values.get("twist_components", {}))}


def finish_vertices(vertices, values, lengths):
    if values.get("twist_after_generated"):
        from services.model_service_shape_fields import _apply_twist_to_vertices
        vertices = _apply_twist_to_vertices(vertices, lengths, values.get("twist_system", "cartesian"),
                                            values.get("twist_components", {}))
    return quantize_vertices_to_fdm_layers(vertices, values)


def _extract_mesh(
    field_geometry: _FieldGeometry,
    values: dict[str, Any],
    profile: dict[str, float],
    lengths: tuple[float, float, float],
) -> tuple[np.ndarray, np.ndarray]:
    start = perf_counter()
    from services.progressive_generation import progressive_mesh_transform

    with progressive_mesh_transform(lambda vertices: finish_vertices(vertices, values, lengths)):
        vertices, faces = extract_partitioned_solid_mesh(
            field_geometry.signed_field,
            field_geometry.real_x,
            field_geometry.real_y,
            field_geometry.real_z,
        )
    vertices = finish_vertices(vertices, values, lengths)
    profile[MESH_EXTRACT_KEY] = perf_counter() - start
    return vertices, faces


def _model_payload(
    input_data: BinaryModelBuildInput,
    dependencies: BinaryModelBuildDependencies,
    geometry: _BinaryGeometry,
    field_geometry: _FieldGeometry,
    vertices: np.ndarray,
    faces: np.ndarray,
) -> dict[str, Any]:
    description, profile = _model_description_profile(input_data, dependencies, geometry)
    return {
        "vertices": vertices,
        "faces": faces,
        "stats": _mesh_stats(dependencies, field_geometry, geometry, vertices, faces),
        "thickness_field": 0.0,
        "visualization_field": input_data.visualization_field if input_data.visualization_field is not None else field_geometry.binary.astype(np.float32),
        "visualization_label": input_data.visualization_label,
        "title": input_data.title,
        "description": description,
        "profile": profile,
        "grid_min": (0.0, 0.0, 0.0),
        "grid_max": geometry.lengths,
        "grid_shape": geometry.shape,
        "solid_signed_field": field_geometry.signed_field,
        "solid_point_transform": generated_transform(input_data.values, geometry.lengths),
    }


def _mesh_stats(
    dependencies: BinaryModelBuildDependencies,
    field_geometry: _FieldGeometry,
    geometry: _BinaryGeometry,
    vertices: np.ndarray,
    faces: np.ndarray,
) -> MeshStats:
    total_mask = int(np.sum(field_geometry.mask))
    solid_count = int(np.sum(field_geometry.binary))
    relative_density = (solid_count / total_mask) if total_mask else 0.0
    spacing = _axis_spacing(field_geometry.binary, geometry.lengths, geometry.lengths)
    solid_volume = solid_count * spacing[0] * spacing[1] * spacing[2]
    return MeshStats(relative_density, 1.0 - relative_density, solid_volume, dependencies.mesh_area(vertices, faces))


def _model_description_profile(
    input_data: BinaryModelBuildInput,
    dependencies: BinaryModelBuildDependencies,
    geometry: _BinaryGeometry,
) -> tuple[str, dict[str, float]]:
    description = _sandwich_description(input_data)
    profile = input_data.profile
    profile[TOTAL_PROFILE_KEY] = profile.get(TOTAL_PROFILE_KEY, 0.0) + profile.get(MESH_EXTRACT_KEY, 0.0)
    add_fdm_profile(profile, input_data.values)
    profile.update(_resolution_profile(input_data, dependencies, geometry))
    description = append_fdm_description(description, input_data.values)
    return _boundary_layer_description(description, input_data.values, profile), profile


def _sandwich_description(input_data: BinaryModelBuildInput) -> str:
    if input_data.values.get(SANDWICH_ENABLED_KEY):
        thickness = float(input_data.values.get(SANDWICH_THICKNESS_KEY, 0.0))
        axis = str(input_data.values.get(SANDWICH_AXIS_KEY, "z")).upper()
        return f"{input_data.description} | Sandwich={thickness:.3g} mm ({axis})"
    return input_data.description


def _boundary_layer_description(description: str, values: dict[str, Any], profile: dict[str, float]) -> str:
    if not values.get(BOUNDARY_LAYERS_ENABLED_KEY):
        return description
    profile[BOUNDARY_LAYER_THICKNESS_KEY] = float(values.get(BOUNDARY_LAYER_THICKNESS_KEY, 0.0) or 0.0)
    direction = str(values.get(BOUNDARY_LAYER_DIRECTION_KEY, DEFAULT_BOUNDARY_DIRECTION)).lower()
    return f"{description} | Boundary Layers {direction} {profile[BOUNDARY_LAYER_THICKNESS_KEY]:.3g} mm"


def _resolution_profile(
    input_data: BinaryModelBuildInput,
    dependencies: BinaryModelBuildDependencies,
    geometry: _BinaryGeometry,
) -> dict[str, float]:
    return dependencies.resolution_profile(input_data.values, geometry.shape, None)


def _round_binary_sandwich(
    binary: np.ndarray, padded: np.ndarray, pad: int, axis: int,
    lengths: tuple[float, float, float], values: dict[str, Any],
) -> np.ndarray:
    radius = float(values.get(SANDWICH_ROUNDING_KEY, 0.0))
    if radius <= 0:
        return padded
    spacing = tuple(lengths[index] / max(binary.shape[index] - 1, 1) for index in range(3))
    coordinates = np.meshgrid(*(np.arange(size) * spacing[index] for index, size in enumerate(padded.shape)), indexing="ij")
    slices = [slice(None)] * 3
    slices[axis] = slice(pad, -pad)
    core = np.zeros_like(padded)
    core[tuple(slices)] = binary
    position = coordinates[axis]
    panel = np.minimum(position - (pad - ROUNDING_HALF_CELL) * spacing[axis], (padded.shape[axis] - pad - ROUNDING_HALF_CELL) * spacing[axis] - position)
    rounded = rounded_sandwich_union(np.where(core, -1.0, 1.0), panel, coordinates, radius)
    return padded | (rounded < 0)
