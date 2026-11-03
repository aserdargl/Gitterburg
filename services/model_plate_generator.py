from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter
from typing import Any, Callable

import numpy as np

from services.sandwich_rounding import rounded_sandwich_union, sandwich_footprint
from services.sandwich_rounding_constants import SANDWICH_ROUNDING_KEY

from core.analysis import calculate_mesh_stats, extract_partitioned_solid_mesh
from core.grid import build_grid
from services.fdm_layer_quantizer import quantize_vertices_to_fdm_layers
from services.fdm_printing_metadata import add_fdm_profile, append_fdm_description
from services.model_entities import GeneratedModel
from services.model_generation_context import ModelGenerationContext
from services.model_service_fields import (
    _build_folded_signed_field,
    _build_shell_signed_field,
    _build_waffle_signed_field,
    _resolution_profile,
)
from services.model_service_shape_fields import (
    _outward_sandwich_signed_field,
)
from services.model_title_builder import build_model_title


PLATE_BOUNDARY_TYPE = "Cuboid"
PLATE_RADIUS_VALUE = 0.0
SIGNED_FIELD_LABEL = "Signed Field"


@dataclass(frozen=True)
class PlateField:
    """Signed field and display metadata for a plate model."""

    signed_field: np.ndarray
    visualization_field: np.ndarray
    visualization_label: str
    description: str


def generate_plate_model(
    mode: str,
    values: dict[str, Any],
    context: ModelGenerationContext,
    mesh_points: int,
    point_budget: int | None,
    cancel_check: Any,
    stage_setter: Callable[[str], None],
    total_started_at: float,
    mesh_spacing_mm: float | None = None,
) -> GeneratedModel:
    """Generate a plate-style model."""
    stage_setter("grid creation")
    grid_started_at = perf_counter()
    grid = _build_plate_grid(context, mesh_points, point_budget, mesh_spacing_mm)
    timings = {"grid": perf_counter() - grid_started_at}
    _raise_if_cancelled(cancel_check)
    field = _build_plate_field(mode, values, context, grid, stage_setter)
    timings["field"] = field.profile_seconds
    _raise_if_cancelled(cancel_check)
    vertices, faces, mesh_seconds = _extract_plate_mesh(field.signed_field, grid)
    vertices = _apply_plate_fdm_layers(vertices, values)
    timings["mesh_extract"] = mesh_seconds
    _raise_if_cancelled(cancel_check)
    stats, stats_seconds = _plate_stats(field.signed_field, grid, faces, vertices)
    timings["stats"] = stats_seconds
    timings["total"] = perf_counter() - total_started_at
    add_fdm_profile(timings, values)
    timings.update(_resolution_profile(
        requested_mesh=int(mesh_points),
        requested_spacing_mm=mesh_spacing_mm,
        grid_lengths=_grid_lengths_from_plate_grid(grid),
        dims=np.asarray(grid.dims, dtype=float),
        point_counts=grid.point_counts,
        point_budget=point_budget,
    ))
    stage_setter("completed")
    return _plate_model(mode, values, field, grid, vertices, faces, stats, timings)


@dataclass(frozen=True)
class PlateGrid:
    """Grid arrays for plate generation."""

    real_x: np.ndarray
    real_y: np.ndarray
    real_z: np.ndarray
    mask: np.ndarray
    point_counts: np.ndarray
    cell_size: np.ndarray
    dims: np.ndarray


@dataclass(frozen=True)
class ProfiledPlateField(PlateField):
    """Plate field plus elapsed scalar-field time."""

    profile_seconds: float


def _build_plate_grid(
    context: ModelGenerationContext,
    mesh_points: int,
    point_budget: int | None,
    mesh_spacing_mm: float | None,
) -> PlateGrid:
    dims = np.asarray([1.0, 1.0, 1.0], dtype=float)
    cell_size = np.array(context.grid_lengths, dtype=float)
    result = build_grid(cell_size, dims, mesh_points, PLATE_BOUNDARY_TYPE, PLATE_RADIUS_VALUE, max_total_points=point_budget, target_spacing_mm=mesh_spacing_mm)
    return PlateGrid(result[3], result[4], result[5], result[6], result[8], cell_size, dims)


def _grid_lengths_from_plate_grid(grid: PlateGrid) -> np.ndarray:
    return np.asarray(grid.cell_size, dtype=float) * np.asarray(grid.dims, dtype=float)


def _build_plate_field(
    mode: str,
    values: dict[str, Any],
    context: ModelGenerationContext,
    grid: PlateGrid,
    stage_setter: Callable[[str], None],
) -> ProfiledPlateField:
    stage_setter("scalar field evaluation")
    started_at = perf_counter()
    coordinates = [grid.real_x, grid.real_y, grid.real_z]
    coordinates = [coordinate - context.object_offset[index] for index, coordinate in enumerate(coordinates)]
    field = _plate_field_for_mode(mode, values, *coordinates)
    signed_field = _with_sandwich_field(field.signed_field, context, grid, values)
    return ProfiledPlateField(
        signed_field=signed_field,
        visualization_field=field.visualization_field,
        visualization_label=field.visualization_label,
        description=field.description,
        profile_seconds=perf_counter() - started_at,
    )


def _plate_field_for_mode(mode: str, values: dict[str, Any], real_x: np.ndarray, real_y: np.ndarray, real_z: np.ndarray) -> PlateField:
    if mode == "Waffle Slabs":
        return _waffle_field(values, real_x, real_y, real_z)
    if mode == "Folded Plate Structures":
        return _folded_field(values, real_x, real_y, real_z)
    return _shell_field(values, real_x, real_y, real_z)


def _waffle_field(values: dict[str, Any], real_x: np.ndarray, real_y: np.ndarray, real_z: np.ndarray) -> PlateField:
    field = _build_waffle_signed_field(real_x, real_y, real_z, values)
    desc = f"top={values['plate_thickness']:.1f} mm | rib={values['rib_width']:.1f}x{values['rib_depth']:.1f} mm | repeat={_repeat_xy(values)}"
    return PlateField(field, np.clip(values["height"] - real_z, 0.0, None), "Waffle Depth", desc)


def _folded_field(values: dict[str, Any], real_x: np.ndarray, real_y: np.ndarray, real_z: np.ndarray) -> PlateField:
    field = _build_folded_signed_field(real_x, real_y, real_z, values)
    desc = f"folds={int(round(values['fold_count']))} | amp={values['fold_amplitude']:.1f} mm | repeat_x={int(round(values.get('pattern_repeat_x', 1)))}"
    return PlateField(field, real_z, "Fold Profile", desc)


def _shell_field(values: dict[str, Any], real_x: np.ndarray, real_y: np.ndarray, real_z: np.ndarray) -> PlateField:
    field = _build_shell_signed_field(real_x, real_y, real_z, values)
    desc = f"{values['shell_type']} | rise={values['shell_rise']:.1f} mm | repeat={_repeat_xy(values)}"
    return PlateField(field, real_z, "Shell Elevation", desc)


def _with_sandwich_field(field: np.ndarray, context: ModelGenerationContext, grid: PlateGrid, values: dict | None = None) -> np.ndarray:
    if not context.sandwich_enabled:
        return field
    coordinates = [coordinate - context.object_offset[index] for index, coordinate in enumerate((grid.real_x, grid.real_y, grid.real_z))]
    from services.sandwich_axis import sandwich_axis_index
    normal = sandwich_axis_index(context.sandwich_axis)
    coordinates[normal] = coordinates[normal] + context.sandwich_thickness
    sandwich_field = _outward_sandwich_signed_field(*coordinates, context.lengths, PLATE_BOUNDARY_TYPE, PLATE_RADIUS_VALUE, context.sandwich_thickness, context.sandwich_axis, values)
    radius = float((values or {}).get(SANDWICH_ROUNDING_KEY, 0.0))
    footprint = sandwich_footprint(coordinates, context.lengths, PLATE_BOUNDARY_TYPE, PLATE_RADIUS_VALUE, context.sandwich_axis, values) if radius > 0 else None
    return rounded_sandwich_union(field, sandwich_field, coordinates, radius, footprint)


def _extract_plate_mesh(signed_field: np.ndarray, grid: PlateGrid) -> tuple[np.ndarray, np.ndarray, float]:
    started_at = perf_counter()
    vertices, faces = extract_partitioned_solid_mesh(signed_field, grid.real_x, grid.real_y, grid.real_z)
    return vertices, faces, perf_counter() - started_at


def _apply_plate_fdm_layers(vertices: np.ndarray, values: dict[str, Any]) -> np.ndarray:
    return quantize_vertices_to_fdm_layers(vertices, values)


def _plate_stats(signed_field: np.ndarray, grid: PlateGrid, faces: np.ndarray, vertices: np.ndarray) -> tuple[Any, float]:
    started_at = perf_counter()
    stats = calculate_mesh_stats(np.zeros_like(signed_field, dtype=np.float32), 0.0, grid.mask, grid.cell_size, grid.dims, grid.point_counts, faces, vertices, signed_field_override=signed_field)
    return stats, perf_counter() - started_at


def _plate_model(
    mode: str,
    values: dict[str, Any],
    field: PlateField,
    grid: PlateGrid,
    vertices: np.ndarray,
    faces: np.ndarray,
    stats: Any,
    timings: dict[str, float],
) -> GeneratedModel:
    return GeneratedModel(
        vertices=vertices,
        faces=faces,
        stats=stats,
        thickness_field=0.0,
        visualization_field=_field_array(field.visualization_field),
        visualization_label=field.visualization_label,
        title=build_model_title(mode, values),
        description=append_fdm_description(field.description, values),
        profile=timings,
        grid_min=_grid_min(grid),
        grid_max=_grid_max(grid),
        grid_shape=_int3(field.signed_field.shape),
        field_view_field=field.signed_field.astype(np.float32, copy=False),
        field_view_label=SIGNED_FIELD_LABEL,
        solid_signed_field=field.signed_field.astype(np.float32, copy=False),
    )


def _repeat_xy(values: dict[str, Any]) -> str:
    return f"{int(round(values.get('pattern_repeat_x', 1)))}x{int(round(values.get('pattern_repeat_y', 1)))}"


def _field_array(field: Any) -> np.ndarray:
    return np.asarray(field, dtype=np.float32)


def _int3(values: Any) -> tuple[int, int, int]:
    array = np.asarray(values, dtype=int).reshape(-1)
    return (int(array[0]), int(array[1]), int(array[2]))


def _grid_min(grid: PlateGrid) -> tuple[float, float, float]:
    return (float(np.min(grid.real_x)), float(np.min(grid.real_y)), float(np.min(grid.real_z)))


def _grid_max(grid: PlateGrid) -> tuple[float, float, float]:
    return (float(np.max(grid.real_x)), float(np.max(grid.real_y)), float(np.max(grid.real_z)))


def _raise_if_cancelled(cancel_check: Any | None) -> None:
    if cancel_check is not None and cancel_check():
        from services.model_service_fields import GenerationCancelledError
        from services.worker_messages import GENERATION_CANCELLED_MESSAGE

        raise GenerationCancelledError(GENERATION_CANCELLED_MESSAGE)
