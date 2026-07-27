from __future__ import annotations

import unittest
from unittest.mock import patch

import numpy as np

import services.partition_mesh_extractor as extractor
from services.grid_partitioning import GridPartition


class PartitionMeshExtractorTest(unittest.TestCase):
    """Regression tests for partition ownership cropping."""

    def test_single_partition_skips_redundant_mesh_compaction(self) -> None:
        """A mesh without partition boundaries must remain untouched."""
        vertices, faces = _triangle()
        partition = GridPartition((0, 1, 0, 1, 0, 1), (0, 0, 0), (1, 1, 1), 0, 1)

        with patch.object(np, "unique", side_effect=AssertionError("old compaction path")):
            actual = extractor.crop_partition_surface(
                vertices, faces, _axes(), partition,
            )

        self.assertIs(vertices, actual[0])
        self.assertIs(faces, actual[1])


def _triangle() -> tuple[np.ndarray, np.ndarray]:
    vertices = np.asarray(
        [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]],
        dtype=np.float32,
    )
    return vertices, np.asarray([[0, 1, 2]], dtype=np.int32)


def _axes() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    axis = np.asarray([0.0, 1.0], dtype=np.float32)
    return axis, axis, axis


if __name__ == "__main__":
    unittest.main()

