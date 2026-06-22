from __future__ import annotations

import unittest

import numpy as np

from core.analysis import MeshStats
from services.model_entities import GeneratedModel
from services.region_project_interphase_bounds import (
    contact_interphase_bounds,
    sized_interphase_bounds,
)


class RegionProjectInterphaseBoundsTests(unittest.TestCase):
    """Regression tests for contact interphase bounds calculation."""

    def test_contact_bounds_cover_touching_face_and_cross_axis_overlap(self) -> None:
        """Contact bounds should span the contact face and shared cross axes."""
        bounds = contact_interphase_bounds(
            _model([[0, 0, 0], [1, 0, 0], [0, 1, 1]]),
            _model([[1, 0, 0], [2, 0, 0], [1, 1, 1]]),
            0.2,
        )

        self.assertIsNotNone(bounds)
        np.testing.assert_allclose(bounds, np.array([[0.9, 1.1], [0.0, 1.0], [0.0, 1.0]], dtype=np.float32))

    def test_sized_non_box_bounds_keep_contact_axis_and_resize_cross_axes(self) -> None:
        """Sized circular bounds should only resize the cross section."""
        bounds = np.array([[0.9, 1.1], [0.0, 1.0], [0.0, 1.0]], dtype=np.float32)

        adjusted = sized_interphase_bounds(bounds, "circular", 0.4)

        self.assertIsNotNone(adjusted)
        np.testing.assert_allclose(adjusted, np.array([[0.9, 1.1], [0.3, 0.7], [0.3, 0.7]], dtype=np.float32))


def _model(vertices: list[list[float]]) -> GeneratedModel:
    return GeneratedModel(
        vertices=np.asarray(vertices, dtype=np.float32),
        faces=np.array([[0, 1, 2]], dtype=np.int32),
        stats=MeshStats(0.5, 0.5, 1.0, 2.0),
        thickness_field=0.0,
        visualization_field=None,
        visualization_label="",
        title="region",
        description="region",
        profile={},
        grid_min=(0.0, 0.0, 0.0),
        grid_max=(1.0, 1.0, 1.0),
        grid_shape=(1, 1, 1),
    )


if __name__ == "__main__":
    unittest.main()

