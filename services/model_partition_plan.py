"""Immutable grid partition plan for streamed model generation."""

from __future__ import annotations

from dataclasses import dataclass
from math import prod

import numpy as np

from constants import (
    PREVIEW_STORED_FIELD_POINT_BUDGET,
    PREVIEW_STREAMED_GENERATION_MIN_AXIS_PARTITIONS,
    PREVIEW_STREAMED_GENERATION_TARGET_PARTITIONS,
    STREAMED_GENERATION_MIN_PARTITION_VOXELS,
    STREAMED_GENERATION_MAX_PARTITIONS,
)
from core.grid import _coerce_cell_size, uniform_axes_mm, uniform_point_counts
from services.grid_partitioning import (
    GridPartition,
    build_grid_partitions,
    partition_tile_shape,
    shared_plane_cuts,
)
from services.preview_generation_policy import memory_optimized_preview_requested
from services.streaming_safety_constants import PARTITION_LIMIT_ERROR

_FIELD_VIEW_VOXEL_CEILING = 64_000_000


@dataclass(frozen=True)
class ModelPartitionPlan:
    """Describe the axes, cuts, and traversal order of streamed partitions."""

    cell_size: np.ndarray
    dims: np.ndarray
    point_counts: np.ndarray
    lengths: list[float]
    x_mm: np.ndarray
    y_mm: np.ndarray
    z_mm: np.ndarray
    x_cuts: list[int]
    y_cuts: list[int]
    z_cuts: list[int]
    partitions: tuple[GridPartition, ...]
    view_stride: int

    @property
    def cuts(self) -> list[int]:
        """Return legacy Z cuts for progress compatibility."""
        return self.z_cuts


def build_model_partition_plan(
    values, context, resolution, target_voxels,
) -> ModelPartitionPlan:
    """Build an adaptive XYZ partition plan for the requested resolution."""
    cell_size, dims, point_counts = _grid_spec(values, context, resolution)
    target = _progressive_target(values, point_counts, target_voxels)
    cuts = _partition_cuts(values, point_counts, target)
    if prod(len(axis) - 1 for axis in cuts) > STREAMED_GENERATION_MAX_PARTITIONS:
        raise ValueError(PARTITION_LIMIT_ERROR)
    axes = uniform_axes_mm(cell_size, dims, point_counts)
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
    tiles = partition_tile_shape(points, target_voxels)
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
        np.prod(point_counts) / PREVIEW_STREAMED_GENERATION_TARGET_PARTITIONS,
    ))
    bounded = max(progressive, STREAMED_GENERATION_MIN_PARTITION_VOXELS)
    return min(int(target_voxels), bounded)


def _view_ceiling(values):
    if memory_optimized_preview_requested(values):
        return PREVIEW_STORED_FIELD_POINT_BUDGET
    return _FIELD_VIEW_VOXEL_CEILING


def _view_stride(point_counts, ceiling):
    total = int(np.prod(point_counts))
    if total <= ceiling:
        return 1
    return int(np.ceil((total / ceiling) ** (1.0 / 3.0)))
