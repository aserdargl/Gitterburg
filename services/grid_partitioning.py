from __future__ import annotations

from dataclasses import dataclass
from itertools import product
from math import ceil, prod
from typing import Sequence

from services.streaming_safety_constants import MIN_TILE_AXIS_POINTS, MIN_TILE_POINTS


@dataclass(frozen=True)
class GridPartition:
    """One overlapping XYZ grid region in deterministic Z-Y-X order."""

    bounds: tuple[int, int, int, int, int, int]
    position: tuple[int, int, int]
    counts: tuple[int, int, int]
    index: int
    total: int

    def owned_slices(self) -> tuple[slice, slice, slice]:
        """Return local points owned exclusively by this partition."""
        return tuple(
            slice(0, None if position == count - 1 else -1)
            for position, count in zip(self.position, self.counts)
        )

    def seal_flags(self) -> tuple[bool, bool, bool, bool, bool, bool]:
        """Return global-boundary sealing flags in XYZ min/max order."""
        return tuple(
            value
            for position, count in zip(self.position, self.counts)
            for value in (position == 0, position == count - 1)
        )


def partition_tile_shape(
    point_counts: Sequence[int],
    target_voxels: int,
) -> tuple[int, int, int]:
    """Choose an XYZ tile shape bounded by the requested voxel target."""
    nx, ny, nz = (max(int(value), 2) for value in point_counts)
    target = max(int(target_voxels), MIN_TILE_POINTS)
    tx, ty = _bounded_xy_shape(nx, ny, target)
    z_target = max(MIN_TILE_AXIS_POINTS, target // (tx * ty))
    tz = max(2, min(nz, z_target))
    return tx, ty, tz


def partition_count(point_counts: Sequence[int], target_voxels: int) -> int:
    """Return the number of overlapping partitions required for a grid."""
    tile_shape = partition_tile_shape(point_counts, target_voxels)
    return prod(_axis_partition_count(points, tile) for points, tile in zip(point_counts, tile_shape))


def build_grid_partitions(
    x_cuts: Sequence[int],
    y_cuts: Sequence[int],
    z_cuts: Sequence[int],
) -> tuple[GridPartition, ...]:
    """Build partitions ordered by Z band, then Y row, then X tile."""
    cut_sets = (tuple(x_cuts), tuple(y_cuts), tuple(z_cuts))
    counts = tuple(len(cuts) - 1 for cuts in cut_sets)
    positions = product(range(counts[2]), range(counts[1]), range(counts[0]))
    bounds = (_partition_bounds(cut_sets, position) for position in positions)
    return _indexed_partitions(bounds, counts)


def shared_plane_cuts(points: int, tile_points: int) -> list[int]:
    """Return cut indices whose adjacent regions share one boundary plane."""
    if points <= tile_points:
        return [0, points - 1]
    cuts = list(range(0, points - 1, tile_points - 1))
    if cuts[-1] != points - 1:
        cuts.append(points - 1)
    return cuts


def _bounded_xy_shape(nx: int, ny: int, target: int) -> tuple[int, int]:
    tx, ty = nx, ny
    while tx * ty * MIN_TILE_AXIS_POINTS > target:
        if tx >= ty:
            tx = max(2, (tx + 1) // 2)
        else:
            ty = max(2, (ty + 1) // 2)
    return tx, ty


def _axis_partition_count(points: int, tile_points: int) -> int:
    return max(1, int(ceil((int(points) - 1) / max(int(tile_points) - 1, 1))))


def _partition_bounds(cuts, position) -> tuple[int, int, int, int, int, int]:
    z_index, y_index, x_index = position
    return (
        cuts[0][x_index], cuts[0][x_index + 1],
        cuts[1][y_index], cuts[1][y_index + 1],
        cuts[2][z_index], cuts[2][z_index + 1],
    )


def _indexed_partitions(bounds, counts) -> tuple[GridPartition, ...]:
    values = tuple(bounds)
    return tuple(
        GridPartition(bound, _position(index, counts), counts, index, len(values))
        for index, bound in enumerate(values)
    )


def _position(index: int, counts: tuple[int, int, int]) -> tuple[int, int, int]:
    x_count, y_count, _ = counts
    z_index, remainder = divmod(index, x_count * y_count)
    y_index, x_index = divmod(remainder, x_count)
    return x_index, y_index, z_index
