from __future__ import annotations

import unittest

import numpy as np

from services import region_project_interphase_solid
from services.region_project_interphase_solid import generate_solid_interphase_model
from services.region_project_interphase_solid_constants import CYLINDER_RESOLUTION


class RegionProjectInterphaseSolidTests(unittest.TestCase):
    """Regression tests for solid interphase model generation."""

    def setUp(self) -> None:
        self._original_pv = region_project_interphase_solid._pv
        self.fake_pv = _FakePyVista()
        region_project_interphase_solid._pv = lambda: self.fake_pv

    def tearDown(self) -> None:
        region_project_interphase_solid._pv = self._original_pv

    def test_box_solid_model_builds_render_payload_from_bounds(self) -> None:
        """Box solid interphase should expose mesh, stats, profile, and bounds."""
        model = generate_solid_interphase_model(_bounds(), "M1 Interphase", "box")

        self.assertEqual("M1 Interphase", model.title)
        self.assertEqual("solid box interphase", model.description)
        self.assertEqual("Interphase", model.visualization_label)
        self.assertEqual(3.0, model.stats.solid_volume)
        np.testing.assert_allclose(model.grid_min, (0.9, 0.0, 0.0))
        np.testing.assert_allclose(model.grid_max, (1.1, 1.0, 1.0))
        np.testing.assert_allclose(self.fake_pv.box_bounds, (0.9, 1.1, 0.0, 1.0, 0.0, 1.0))

    def test_circular_solid_model_uses_cylinder_resolution_constant(self) -> None:
        """Circular solid interphase should use the shared cylinder resolution."""
        generate_solid_interphase_model(_bounds(), "M1 Interphase", "circular")

        self.assertEqual(CYLINDER_RESOLUTION, self.fake_pv.cylinder_kwargs["resolution"])
        self.assertEqual((1.0, 0.5, 0.5), self.fake_pv.cylinder_kwargs["center"])
        self.assertEqual((1.0, 0.0, 0.0), self.fake_pv.cylinder_kwargs["direction"])


class _FakePyVista:
    def __init__(self) -> None:
        self.box_bounds = None
        self.cylinder_kwargs = {}

    def Box(self, bounds: tuple[float, float, float, float, float, float]) -> "_FakeMesh":
        self.box_bounds = bounds
        return _FakeMesh()

    def Cylinder(self, **kwargs) -> "_FakeMesh":
        self.cylinder_kwargs = kwargs
        return _FakeMesh()


class _FakeMesh:
    points = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], dtype=np.float32)
    faces = np.array([3, 0, 1, 2], dtype=np.int32)
    volume = -3.0
    area = 4.0

    def triangulate(self) -> "_FakeMesh":
        return self


def _bounds() -> np.ndarray:
    return np.array([[0.9, 1.1], [0.0, 1.0], [0.0, 1.0]], dtype=np.float32)


if __name__ == "__main__":
    unittest.main()
