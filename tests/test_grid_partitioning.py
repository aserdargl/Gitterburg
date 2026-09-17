from __future__ import annotations

from math import prod

import pytest

from services.grid_partitioning import (
    build_grid_partitions,
    partition_tile_shape,
    shared_plane_cuts,
)


def test_wide_xy_shape_is_partitioned_below_target() -> None:
    """Wide XY grids must be reduced while preserving useful Z depth."""
    tile = partition_tile_shape((2_000, 2_000, 40), 2_000_000)

    assert tile[0] < 2_000
    assert tile[1] < 2_000
    assert tile[2] >= 2
    assert prod(tile) <= 2_000_000


@pytest.mark.parametrize("points", [(100, 100, 100), (2000, 2000, 40), (2, 500, 3)])
@pytest.mark.parametrize("target", [8, 100, 20_000, 2_000_000])
def test_every_tile_respects_point_budget(points, target) -> None:
    """A third Z plane must never push a tile over its allocation budget."""
    tile = partition_tile_shape(points, target)
    assert prod(tile) <= target
    assert all(2 <= size <= count for size, count in zip(tile, points))


def test_partitions_follow_z_y_x_visual_order() -> None:
    """Traversal must fill each XY row before advancing through Z."""
    cuts = shared_plane_cuts(7, 4)
    partitions = build_grid_partitions(cuts, cuts, cuts)

    assert [item.position for item in partitions[:4]] == [
        (0, 0, 0), (1, 0, 0), (0, 1, 0), (1, 1, 0),
    ]


def test_internal_partition_faces_remain_open() -> None:
    """Only partitions touching the global extent may request sealed faces."""
    cuts = [0, 2, 4, 6]
    center = build_grid_partitions(cuts, cuts, cuts)[13]

    assert center.position == (1, 1, 1)
    assert center.seal_flags() == (False, False, False, False, False, False)
