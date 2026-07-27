from __future__ import annotations

import numpy as np

from core.grid import _meshgrid_from_axes, get_boundary
from services.grid_partitioning import GridPartition
from services.model_generation_context import ModelGenerationContext
from services.model_grid_builder import ModelGrid
from services.model_partition_plan import ModelPartitionPlan


def partition_model_grid(
    plan: ModelPartitionPlan,
    context: ModelGenerationContext,
    partition: GridPartition,
) -> ModelGrid:
    """Build a partition grid with a one-plane extraction halo."""
    bounds = partition_evaluation_bounds(plan, partition)
    x0, x1, y0, y1, z0, z1 = bounds
    axes = (
        plan.x_mm[x0:x1 + 1],
        plan.y_mm[y0:y1 + 1],
        plan.z_mm[z0:z1 + 1],
    )
    grids = _meshgrid_from_axes(plan.cell_size, *axes)
    return _model_grid(plan, context, grids)


def partition_evaluation_bounds(
    plan: ModelPartitionPlan,
    partition: GridPartition,
) -> tuple[int, ...]:
    """Return partition bounds expanded by the extraction halo."""
    limits = tuple(len(axis) - 1 for axis in _plan_axes(plan))
    return tuple(
        value
        for start, stop, limit in zip(
            partition.bounds[::2],
            partition.bounds[1::2],
            limits,
        )
        for value in (max(start - 1, 0), min(stop + 1, limit))
    )


def owned_partition_slices(
    plan: ModelPartitionPlan,
    partition: GridPartition,
) -> tuple[slice, ...]:
    """Return non-overlapping slices owned by a partition."""
    evaluation = partition_evaluation_bounds(plan, partition)
    result = []
    for axis, bounds, position, count in zip(
        range(3), bound_pairs(partition.bounds),
        partition.position, partition.counts,
    ):
        start, stop = bounds
        upper = stop + 1 if position == count - 1 else stop
        result.append(slice(start - evaluation[axis * 2], upper - evaluation[axis * 2]))
    return tuple(result)


def core_partition_slices(
    plan: ModelPartitionPlan,
    partition: GridPartition,
) -> tuple[slice, ...]:
    """Return slices covering the partition core."""
    evaluation = partition_evaluation_bounds(plan, partition)
    return tuple(
        slice(start - evaluation[index * 2], stop - evaluation[index * 2] + 1)
        for index, (start, stop) in enumerate(bound_pairs(partition.bounds))
    )


def threshold_partition_slices(
    plan: ModelPartitionPlan,
    partition: GridPartition,
) -> tuple[slice, ...]:
    """Return slices used by the global threshold pass."""
    if partition.counts[:2] == (1, 1):
        return core_partition_slices(plan, partition)
    return owned_partition_slices(plan, partition)


def bound_pairs(bounds: tuple[int, ...]) -> tuple[tuple[int, int], ...]:
    """Return XYZ start/stop pairs from flattened bounds."""
    return (
        (bounds[0], bounds[1]),
        (bounds[2], bounds[3]),
        (bounds[4], bounds[5]),
    )


def empty_field_view(plan: ModelPartitionPlan) -> np.ndarray:
    """Allocate the bounded field view for a partition plan."""
    stride = plan.view_stride
    shape = tuple(len(axis[::stride]) for axis in _plan_axes(plan))
    return np.empty(shape, dtype=np.float32)


def accumulate_field_view(
    field_view: np.ndarray,
    field: np.ndarray,
    plan: ModelPartitionPlan,
    partition: GridPartition,
) -> None:
    """Copy one partition sample into the bounded field view."""
    local_indices, output_indices = partition_view_indices(plan, partition)
    if any(index.size == 0 for index in local_indices):
        return
    field_view[np.ix_(*output_indices)] = field[np.ix_(*local_indices)]


def partition_view_indices(
    plan: ModelPartitionPlan,
    partition: GridPartition,
) -> tuple[
    tuple[np.ndarray, np.ndarray, np.ndarray],
    tuple[np.ndarray, np.ndarray, np.ndarray],
]:
    """Return local and output indices for partition view sampling."""
    pairs = tuple(
        view_axis_indices(*axis, plan.view_stride)
        for axis in partition_axes(plan, partition)
    )
    return tuple(item[0] for item in pairs), tuple(item[1] for item in pairs)


def partition_axes(
    plan: ModelPartitionPlan,
    partition: GridPartition,
) -> tuple[tuple[int, int, int, int, int], ...]:
    """Return view-index metadata for each partition axis."""
    evaluation = partition_evaluation_bounds(plan, partition)
    return tuple(zip(
        partition.bounds[::2],
        partition.bounds[1::2],
        evaluation[::2],
        partition.position,
        partition.counts,
    ))


def view_axis_indices(
    start: int,
    stop: int,
    evaluation_start: int,
    position: int,
    count: int,
    stride: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Return local and output view indices for one axis."""
    upper = stop + 1 if position == count - 1 else stop
    global_indices = np.arange(start, upper)
    kept = global_indices[global_indices % stride == 0]
    return kept - evaluation_start, kept // stride


def plan_bounds(
    plan: ModelPartitionPlan,
) -> tuple[float, float, float, float, float, float]:
    """Return full model bounds for stable live rendering."""
    return (
        float(plan.x_mm[0]), float(plan.x_mm[-1]),
        float(plan.y_mm[0]), float(plan.y_mm[-1]),
        float(plan.z_mm[0]), float(plan.z_mm[-1]),
    )


def _plan_axes(plan: ModelPartitionPlan) -> tuple[np.ndarray, ...]:
    return plan.x_mm, plan.y_mm, plan.z_mm


def _model_grid(
    plan: ModelPartitionPlan,
    context: ModelGenerationContext,
    grids: tuple[np.ndarray, ...],
) -> ModelGrid:
    x_grid, y_grid, z_grid, real_x, real_y, real_z = grids
    boundary = get_boundary(
        real_x, real_y, real_z, np.array(plan.lengths, dtype=float),
        context.boundary_type, context.radius_value,
    )
    return ModelGrid(
        x_grid, y_grid, z_grid, real_x, real_y, real_z,
        boundary <= 0, boundary, plan.point_counts,
        cell_size=plan.cell_size, dims=plan.dims,
    )
