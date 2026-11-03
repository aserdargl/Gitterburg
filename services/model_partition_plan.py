"""Immutable grid partition plan for streamed model generation."""

from __future__ import annotations

from collections.abc import Sequence

from math import prod
from dataclasses import dataclass

import numpy as np

from constants import (
    PREVIEW_STORED_FIELD_POINT_BUDGET,
    PREVIEW_STREAMED_GENERATION_MIN_AXIS_PARTITIONS,
    PREVIEW_STREAMED_GENERATION_TARGET_PARTITIONS,
    STREAMED_GENERATION_MIN_PARTITION_VOXELS,
)
from core.grid import _coerce_cell_size, uniform_point_counts
from services.grid_partitioning import (
    GridPartition,
    build_grid_partitions,
    shared_plane_cuts,
)
from services.preview_generation_policy import memory_optimized_preview_requested
from services.uniform_grid_axis import UniformGridAxis
from services.streaming_safety_constants import MIN_HALO_AXIS_POINTS, MIN_HALO_POINTS

_FIELD_VIEW_VOXEL_CEILING = 2_000_000


@dataclass(frozen=True)
class ModelPartitionPlan:
    """Describe the axes, cuts, and traversal order of streamed partitions."""

    cell_size: np.ndarray
    dims: np.ndarray
    point_counts: np.ndarray
    lengths: list[float]
    x_mm: UniformGridAxis
    y_mm: UniformGridAxis
    z_mm: UniformGridAxis
    x_cuts: Sequence[int]
    y_cuts: Sequence[int]
    z_cuts: Sequence[int]
    partitions: Sequence[GridPartition]
    view_stride: int

    @property
    def cuts(self) -> Sequence[int]:
        """Return legacy Z cuts for progress compatibility."""
        return self.z_cuts


def build_model_partition_plan(
    values, context, resolution, target_voxels,
) -> ModelPartitionPlan:
    """Build an adaptive XYZ partition plan for the requested resolution."""
    cell_size, dims, point_counts = _grid_spec(values, context, resolution)
    target = _progressive_target(values, point_counts, target_voxels)
    cuts = _partition_cuts(values, point_counts, target)
    axes = tuple(UniformGridAxis(length, count) for length, count in zip(cell_size * dims, point_counts))
    partitions = build_grid_partitions(*cuts)
    stride = _view_stride(point_counts, _view_ceiling(values))
    return ModelPartitionPlan(
        cell_size, dims, point_counts, list(context.lengths),
        *axes, *cuts, partitions, stride,
    )


def _grid_spec(values, context, resolution):
    cell_size = _coerce_cell_size(values["cell"])
    dims = np.array([
        length / cell_size[index]
        for index, length in enumerate(context.grid_lengths)
    ])
    points = uniform_point_counts(
        cell_size, dims, resolution.mesh_points,
        resolution.mesh_spacing_mm, resolution.point_budget,
    )
    return cell_size, dims, points


def _partition_cuts(values, point_counts, target_voxels):
    points = tuple(int(value) for value in point_counts)
    halo_target = max(int(target_voxels), MIN_HALO_POINTS)
    hx, hy = points[0] + 2, points[1] + 2
    while hx * hy * MIN_HALO_AXIS_POINTS > halo_target:
        if hx >= hy:
            hx = max(MIN_HALO_AXIS_POINTS, (hx + 1) // 2)
        else:
            hy = max(MIN_HALO_AXIS_POINTS, (hy + 1) // 2)
    hz = max(MIN_HALO_AXIS_POINTS, min(points[2] + 2, halo_target // (hx * hy)))
    tiles = tuple(max(2, min(n, halo - 2)) for n, halo in zip(points, (hx, hy, hz)))
    if memory_optimized_preview_requested(values):
        tiles = _preview_tile_shape(points, tiles)
    return tuple(
        shared_plane_cuts(count, tile)
        for count, tile in zip(points, tiles)
    )


def _preview_tile_shape(points, tiles):
    return tuple(
        min(tile, _preview_axis_tile_points(count))
        for count, tile in zip(points, tiles)
    )


def _preview_axis_tile_points(point_count):
    cell_count = max(int(point_count) - 1, 1)
    tile_cells = int(np.ceil(
        cell_count / PREVIEW_STREAMED_GENERATION_MIN_AXIS_PARTITIONS,
    ))
    return tile_cells + 1


def _progressive_target(values, point_counts, target_voxels):
    if not memory_optimized_preview_requested(values):
        return target_voxels
    progressive = int(np.ceil(
        prod(int(n) for n in point_counts) / PREVIEW_STREAMED_GENERATION_TARGET_PARTITIONS,
    ))
    bounded = max(progressive, STREAMED_GENERATION_MIN_PARTITION_VOXELS)
    return min(int(target_voxels), bounded)


def _view_ceiling(values):
    if memory_optimized_preview_requested(values):
        return PREVIEW_STORED_FIELD_POINT_BUDGET
    return _FIELD_VIEW_VOXEL_CEILING


def _view_stride(point_counts, ceiling):
    total = int(prod(int(n) for n in point_counts))
    if total <= ceiling:
        return 1
    low, high = 1, max(int(n) for n in point_counts)
    while low < high:
        middle = (low + high) // 2
        samples = prod((int(n) + middle - 1) // middle for n in point_counts)
        if samples > ceiling:
            low = middle + 1
        else:
            high = middle
    return low
