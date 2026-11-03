from __future__ import annotations

from dataclasses import dataclass
from math import prod
from typing import Sequence
from collections.abc import Sequence as IndexedSequence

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
) -> IndexedSequence[GridPartition]:
    """Build partitions ordered by Z band, then Y row, then X tile."""
    return GridPartitions((x_cuts, y_cuts, z_cuts))


class GridPartitions(IndexedSequence[GridPartition]):
    """Index partitions on demand without storing one object per block."""

    def __init__(self, cuts):
        self.cuts = cuts
        self.counts = tuple(len(axis) - 1 for axis in cuts)
        self.total = prod(self.counts)

    def __len__(self):
        return self.total

    def __getitem__(self, index):
        if isinstance(index, slice):
            return tuple(self[i] for i in range(*index.indices(self.total)))
        if index < 0:
            index += self.total
        if not 0 <= index < self.total:
            raise IndexError(index)
        position = _position(index, self.counts)
        bounds = _partition_bounds(self.cuts, position[::-1])
        return GridPartition(bounds, position, self.counts, index, self.total)


class SharedPlaneCuts(IndexedSequence[int]):
    """Represent regular cuts without allocating a list per axis."""

    def __init__(self, points, tile_points):
        self.last = points - 1
        self.step = max(tile_points - 1, 1)
        self.count = _axis_partition_count(points, tile_points) + 1

    def __len__(self):
        return self.count

    def __getitem__(self, index):
        if isinstance(index, slice):
            return tuple(self[i] for i in range(*index.indices(self.count)))
        if index < 0:
            index += self.count
        if not 0 <= index < self.count:
            raise IndexError(index)
        return min(index * self.step, self.last)


def shared_plane_cuts(points: int, tile_points: int) -> IndexedSequence[int]:
    """Return lazy cut indices sharing adjacent boundary planes."""
    return SharedPlaneCuts(points, tile_points)


def _bounded_xy_shape(nx: int, ny: int, target: int) -> tuple[int, int]:
    tx, ty = nx, ny
    while tx * ty * MIN_TILE_AXIS_POINTS > target:
        if tx >= ty:
            tx = max(2, (tx + 1) // 2)
        else:
            ty = max(2, (ty + 1) // 2)
    return tx, ty


def _axis_partition_count(points: int, tile_points: int) -> int:
    cells = int(points) - 1
    step = max(int(tile_points) - 1, 1)
    return max(1, (cells + step - 1) // step)


def _partition_bounds(cuts, position) -> tuple[int, int, int, int, int, int]:
    z_index, y_index, x_index = position
    return (
        cuts[0][x_index], cuts[0][x_index + 1],
        cuts[1][y_index], cuts[1][y_index + 1],
        cuts[2][z_index], cuts[2][z_index + 1],
    )


def _position(index: int, counts: tuple[int, int, int]) -> tuple[int, int, int]:
    x_count, y_count, _ = counts
    z_index, remainder = divmod(index, x_count * y_count)
    y_index, x_index = divmod(remainder, x_count)
    return x_index, y_index, z_index
