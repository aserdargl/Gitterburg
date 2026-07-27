from __future__ import annotations

from unittest.mock import patch

import numpy as np

from core.acceleration_settings import set_rust_acceleration_enabled
from services.grid_partitioning import GridPartition
from services.partition_mesh_extractor import (
    _numpy_crop_partition_surface,
    crop_partition_surface,
)


def test_rust_partition_crop_matches_numpy_reference() -> None:
    """Native ownership cropping must preserve the established mesh semantics."""
    vertices, faces, axes, partition = _fixture()
    expected = _numpy_crop_partition_surface(vertices, faces, axes, partition)
    set_rust_acceleration_enabled(True)

    actual = crop_partition_surface(vertices, faces, axes, partition)

    np.testing.assert_array_equal(actual[0], expected[0])
    np.testing.assert_array_equal(actual[1], expected[1])


def test_enabled_rust_crop_does_not_restore_numpy_path() -> None:
    """A supported native crop must not silently execute the old NumPy path."""
    vertices, faces, axes, partition = _fixture()
    set_rust_acceleration_enabled(True)
    target = "services.partition_mesh_extractor._numpy_crop_partition_surface"

    with patch(target, side_effect=AssertionError("old path")):
        cropped_vertices, cropped_faces = crop_partition_surface(
            vertices, faces, axes, partition,
        )

    assert len(cropped_vertices) == 4
    assert len(cropped_faces) == 2


def _fixture():
    vertices = np.asarray([
        [0.0, 0.0, 0.0], [0.8, 0.0, 0.0], [0.0, 0.8, 0.0],
        [1.2, 0.0, 0.0], [2.0, 0.0, 0.0], [1.2, 0.8, 0.0],
    ], dtype=np.float32)
    faces = np.asarray([[0, 1, 2], [1, 3, 2], [3, 4, 5]], dtype=np.int32)
    axes = (np.asarray([0.0, 1.0, 2.0]),) * 3
    partition = GridPartition(
        (0, 1, 0, 2, 0, 2), (0, 0, 0), (3, 1, 1), 0, 3,
    )
    return vertices, faces, axes, partition
