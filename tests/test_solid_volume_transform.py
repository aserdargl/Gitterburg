from __future__ import annotations

import unittest
from types import SimpleNamespace

import numpy as np
import pyvista as pv

from services.solid_volume_transform import apply_solid_volume_transform


class SolidVolumeTransformTest(unittest.TestCase):
    """Regression tests for generated-twist volume alignment."""

    def test_generated_twist_changes_tetra_points_without_mutating_source(self) -> None:
        """Volume points must follow the shared generated-twist implementation."""
        mesh = _tetra_mesh()
        original = mesh.points.copy()

        transformed = apply_solid_volume_transform(mesh, _twisted_model())

        np.testing.assert_allclose(mesh.points, original)
        self.assertFalse(np.allclose(transformed.points, original))
        np.testing.assert_allclose(transformed.points[1], (1.0, 1.0, 1.0), atol=1e-6)


def _tetra_mesh() -> pv.UnstructuredGrid:
    points = np.array([[0, 0, 0], [1, 0, 1], [0, 1, 0], [0, 0, 1]], dtype=np.float32)
    return pv.UnstructuredGrid(np.array([4, 0, 1, 2, 3]), np.array([10], dtype=np.uint8), points)


def _twisted_model() -> SimpleNamespace:
    return SimpleNamespace(solid_point_transform={
        "lengths": (1.0, 1.0, 1.0),
        "system": "cartesian",
        "components": {"z": 90.0},
    })


if __name__ == "__main__":
    unittest.main()

