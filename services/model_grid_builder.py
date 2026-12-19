from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from core.grid import build_graded_grid, build_grid, interpolate_cell_size
from services.core_layer_cell_size import core_layer_grid_cell_size
from services.advanced_assembly_constants import ASSEMBLY_HYBRID_ENABLED_KEY
from services.core_layer_geometry import core_layer_structures_have_volumes, core_layer_volume_bounds
from services.existing_hybrid_grid import build_existing_hybrid_grid
from services.existing_hybrid_source import ExistingHybridSource
from services.existing_hybrid_source_constants import EXISTING_HYBRID_SOURCE_KEY
from services.model_generation_context import ModelGenerationContext
from services.model_service_constants import CORE_LAYER_ENABLED_KEY, CORE_LAYERS_MODE


POROUS_GRID_MODES = {"Voronoi Cell", "Advanced Voronoi", "Stochastic Foam"}
CELL_PITCH_MODE = "cell_pitch"
GRID_BOUNDARY_CUBOID = "Cuboid"
GRID_EPSILON = 1e-9
LOCAL_CELL_SIZE_LABEL = "Local Cell Size"


@dataclass(frozen=True)
class ModelGrid:
    """Grid arrays and metadata needed by model generation."""

    x_grid: np.ndarray
    y_grid: np.ndarray
    z_grid: np.ndarray
    real_x: np.ndarray
    real_y: np.ndarray
    real_z: np.ndarray
    mask: np.ndarray
    boundary_field: np.ndarray
    point_counts: np.ndarray
    cell_size: Any
    dims: Any
    visualization_field: np.ndarray | None = None
    visualization_label: str | None = None


def build_model_grid(
    mode: str,
    values: dict[str, Any],
    context: ModelGenerationContext,
    mesh_points: int,
    point_budget: int | None,
    mesh_spacing_mm: float | None = None,
) -> ModelGrid:
    """Build the model grid for the supplied generation mode."""
    expanded_boundary_grid = context.sandwich_enabled or any(float(v) > 0.0 for v in context.boundary_layer_pad)
    boundary_type = GRID_BOUNDARY_CUBOID if expanded_boundary_grid else context.boundary_type
    source = values.get(EXISTING_HYBRID_SOURCE_KEY)
    if isinstance(source, ExistingHybridSource) and not values.get(CORE_LAYER_ENABLED_KEY):
        return _existing_hybrid_grid(values, source, context, boundary_type)
    chain = values.get("truss_chain", ())
    if mode == "Anisotropic" or "Anisotropic" in chain:
        return _anisotropic_grid(values, context, mesh_points, point_budget, boundary_type, mesh_spacing_mm)
    if mode in POROUS_GRID_MODES:
        return _porous_grid(values, context, mesh_points, point_budget, boundary_type, mesh_spacing_mm)
    if mode == "Graded" or "Graded" in chain:
        return _graded_grid(values, context, mesh_points, point_budget, boundary_type, mesh_spacing_mm)
    if (mode == "Gradient" or values.get(ASSEMBLY_HYBRID_ENABLED_KEY)) and values.get("gradient_mode") == CELL_PITCH_MODE:
        return _cell_pitch_gradient_grid(values, context, mesh_points, point_budget, boundary_type, mesh_spacing_mm)
    if mode == CORE_LAYERS_MODE or values.get(CORE_LAYER_ENABLED_KEY):
        return _core_layers_grid(values, context, mesh_points, point_budget, boundary_type, mesh_spacing_mm)
    return _uniform_grid(values, context, mesh_points, point_budget, boundary_type, mesh_spacing_mm)


def _existing_hybrid_grid(
    values: dict[str, Any], source: ExistingHybridSource,
    context: ModelGenerationContext, boundary_type: str,
) -> ModelGrid:
    cell_size = values["cell"]
    dims = [length / max(float(cell_size), GRID_EPSILON) for length in context.grid_lengths]
    result = build_existing_hybrid_grid(
        source, cell_size, context.grid_lengths, boundary_type, context.radius_value,
    )
    return ModelGrid(*result, cell_size=cell_size, dims=dims)


def _anisotropic_grid(
    values: dict[str, Any],
    context: ModelGenerationContext,
    mesh_points: int,
    point_budget: int | None,
    boundary_type: str,
    mesh_spacing_mm: float | None,
) -> ModelGrid:
    cell_size = np.asarray([values["cell_x"], values["cell_y"], values["cell_z"]], dtype=float)
    dims = _dims_for_cell(context.grid_lengths, cell_size)
    return _build_uniform_model_grid(cell_size, dims, context, mesh_points, point_budget, boundary_type, mesh_spacing_mm)


def _porous_grid(
    values: dict[str, Any],
    context: ModelGenerationContext,
    mesh_points: int,
    point_budget: int | None,
    boundary_type: str,
    mesh_spacing_mm: float | None,
) -> ModelGrid:
    cell_size = float(values["cell"])
    dims = [length / max(cell_size, GRID_EPSILON) for length in context.grid_lengths]
    return _build_uniform_model_grid(cell_size, dims, context, mesh_points, point_budget, boundary_type, mesh_spacing_mm)


def _core_layers_grid(
    values: dict[str, Any],
    context: ModelGenerationContext,
    mesh_points: int,
    point_budget: int | None,
    boundary_type: str,
    mesh_spacing_mm: float | None,
) -> ModelGrid:
    structures = values.get("structures", [])
    cell_size = core_layer_grid_cell_size(values.get("structures", []))
    dims = [length / max(cell_size, GRID_EPSILON) for length in context.grid_lengths]
    grid = _build_uniform_model_grid(cell_size, dims, context, mesh_points, point_budget, boundary_type, mesh_spacing_mm)
    if isinstance(structures, list) and core_layer_structures_have_volumes(structures):
        return _shift_core_layer_volume_grid(grid, structures)
    return grid


def _graded_grid(
    values: dict[str, Any],
    context: ModelGenerationContext,
    mesh_points: int,
    point_budget: int | None,
    boundary_type: str,
    mesh_spacing_mm: float | None,
) -> ModelGrid:
    start_cell, end_cell = _graded_cells(values, context.lengths)
    return _build_variable_cell_grid(values, context, start_cell, end_cell, mesh_points, point_budget, boundary_type, mesh_spacing_mm)


def _cell_pitch_gradient_grid(
    values: dict[str, Any],
    context: ModelGenerationContext,
    mesh_points: int,
    point_budget: int | None,
    boundary_type: str,
    mesh_spacing_mm: float | None,
) -> ModelGrid:
    start_cell, end_cell = _cell_pitch_cells(values, context.lengths)
    grid = _build_variable_cell_grid(values, context, start_cell, end_cell, mesh_points, point_budget, boundary_type, mesh_spacing_mm)
    structures = values.get("structures", [])
    if values.get(CORE_LAYER_ENABLED_KEY) and isinstance(structures, list) and core_layer_structures_have_volumes(structures):
        return _shift_core_layer_volume_grid(grid, structures)
    return grid


def _uniform_grid(
    values: dict[str, Any],
    context: ModelGenerationContext,
    mesh_points: int,
    point_budget: int | None,
    boundary_type: str,
    mesh_spacing_mm: float | None,
) -> ModelGrid:
    cell_size = values["cell"]
    dims = [length / cell_size for length in context.grid_lengths]
    return _build_uniform_model_grid(cell_size, dims, context, mesh_points, point_budget, boundary_type, mesh_spacing_mm)


def _build_uniform_model_grid(
    cell_size: Any,
    dims: Any,
    context: ModelGenerationContext,
    mesh_points: int,
    point_budget: int | None,
    boundary_type: str,
    mesh_spacing_mm: float | None,
) -> ModelGrid:
    result = build_grid(cell_size, dims, mesh_points, boundary_type, context.radius_value, max_total_points=point_budget, target_spacing_mm=mesh_spacing_mm)
    return ModelGrid(*result, cell_size=cell_size, dims=dims)


def _shift_core_layer_volume_grid(grid: ModelGrid, structures: list[dict[str, Any]]) -> ModelGrid:
    bounds_min, _ = core_layer_volume_bounds(structures)
    return ModelGrid(
        grid.x_grid, grid.y_grid, grid.z_grid,
        grid.real_x + float(bounds_min[0]),
        grid.real_y + float(bounds_min[1]),
        grid.real_z + float(bounds_min[2]),
        grid.mask, grid.boundary_field, grid.point_counts,
        cell_size=grid.cell_size,
        dims=grid.dims,
        visualization_field=grid.visualization_field,
        visualization_label=grid.visualization_label,
    )


def _build_variable_cell_grid(
    values: dict[str, Any],
    context: ModelGenerationContext,
    start_cell: np.ndarray,
    end_cell: np.ndarray,
    mesh_points: int,
    point_budget: int | None,
    boundary_type: str,
    mesh_spacing_mm: float | None,
) -> ModelGrid:
    middle_cell = _cell_pitch_middle(values, context.lengths, start_cell, end_cell)
    avg_cell = (start_cell + end_cell) / 2.0
    if middle_cell is not None:
        avg_cell = (start_cell + 2.0 * middle_cell + end_cell) / 4.0
    dims = _dims_for_cell(context.grid_lengths, np.maximum(avg_cell, GRID_EPSILON)).tolist()
    result = build_graded_grid(start_cell, end_cell, context.grid_lengths, mesh_points, boundary_type, context.radius_value, max_total_points=point_budget, target_spacing_mm=mesh_spacing_mm, cell_middle=middle_cell)
    visualization_field = _local_cell_size_field(result[3], result[4], result[5], start_cell, end_cell, context, values)
    return ModelGrid(*result, cell_size=avg_cell, dims=dims, visualization_field=visualization_field, visualization_label=LOCAL_CELL_SIZE_LABEL)


def _dims_for_cell(grid_lengths: list[float], cell_size: Any) -> np.ndarray:
    return np.array(grid_lengths) / np.asarray(cell_size, dtype=float)


def _graded_cells(values: dict[str, Any], lengths: list[float]) -> tuple[np.ndarray, np.ndarray]:
    if values.get("grade_mode", "mm") == "count":
        return _count_cells(values, lengths, "gr_xs", "gr_ys", "gr_zs"), _count_cells(values, lengths, "gr_xe", "gr_ye", "gr_ze")
    return np.array([values["gr_xs"], values["gr_ys"], values["gr_zs"]]), np.array([values["gr_xe"], values["gr_ye"], values["gr_ze"]])


def _cell_pitch_cells(values: dict[str, Any], lengths: list[float]) -> tuple[np.ndarray, np.ndarray]:
    base = values["cell"]
    starts = [lengths[index] / values[f"{axis}_start"] if values.get(f"grad_{axis}") else base for index, axis in enumerate(["x", "y", "z"])]
    ends = [lengths[index] / values[f"{axis}_end"] if values.get(f"grad_{axis}") else base for index, axis in enumerate(["x", "y", "z"])]
    return np.array(starts), np.array(ends)


def _cell_pitch_middle(values, lengths, starts, ends) -> np.ndarray | None:
    if values.get("gradient_mode") != CELL_PITCH_MODE:
        return None
    middle = (starts + ends) / 2.0
    explicit = False
    for index, axis in enumerate(("x", "y", "z")):
        count = values.get(f"{axis}_middle")
        if values.get(f"grad_{axis}") and count is not None:
            middle[index] = lengths[index] / count
            explicit = True
    return middle if explicit else None


def _count_cells(values: dict[str, Any], lengths: list[float], x_key: str, y_key: str, z_key: str) -> np.ndarray:
    return np.array([lengths[0] / values[x_key], lengths[1] / values[y_key], lengths[2] / values[z_key]])


def _local_cell_size_field(
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    start_cell: np.ndarray,
    end_cell: np.ndarray,
    context: ModelGenerationContext,
    values: dict[str, Any],
) -> np.ndarray:
    lx, ly, lz = [max(float(length), GRID_EPSILON) for length in context.lengths]
    coordinates = [real_x, real_y, real_z]
    if context.sandwich_enabled:
        coordinates = [coordinate - context.object_offset[index] for index, coordinate in enumerate(coordinates)]
    middle = _cell_pitch_middle(values, context.lengths, start_cell, end_cell)
    normalized = (coordinates[0] / lx, coordinates[1] / ly,
                  np.clip(coordinates[2], 0.0, values["height"]) / lz)
    local_cx, local_cy, local_cz = (
        interpolate_cell_size(coordinate, start_cell[index], end_cell[index],
                              None if middle is None else middle[index])
        for index, coordinate in enumerate(normalized)
    )
    return np.cbrt(np.maximum(local_cx * local_cy * local_cz, 1e-12))
