from __future__ import annotations

import unittest

import numpy as np

from core.analysis import MeshStats
from services.model_entities import GeneratedModel
from services.solid_phase_mesh_quality import prepare_solid_phase_model
from services.solid_phase_mesh_quality_constants import (
    SOLID_PHASE_OPEN_MESSAGE_TEMPLATE,
    SOLID_PHASE_PROFILE_READY_KEY,
)


class SolidPhaseMeshQualityTest(unittest.TestCase):
    """Regression tests for Solid Phase material mesh preparation."""

    def test_closed_material_phase_is_marked_ready(self) -> None:
        """A closed manifold surface must become a Solid Phase model."""
        result = prepare_solid_phase_model(_model(_tetra_vertices(), _tetra_faces()))

        self.assertTrue(result.is_success)
        self.assertIsNotNone(result.value)
        self.assertEqual(1.0, result.value.model.profile[SOLID_PHASE_PROFILE_READY_KEY])

    def test_open_material_phase_is_rejected(self) -> None:
        """Solid Phase must not report success for an open surface."""
        result = prepare_solid_phase_model(_model(_tetra_vertices(), _tetra_faces()[:3]))

        self.assertFalse(result.is_success)
        self.assertIn("open edge", str(result.error))
        self.assertNotEqual(SOLID_PHASE_OPEN_MESSAGE_TEMPLATE, str(result.error))

    def test_duplicate_vertices_do_not_reopen_closed_surface(self) -> None:
        """Duplicate coordinates must be merged before manifold checks."""
        vertices = np.vstack((_tetra_vertices(), _tetra_vertices()[0]))
        faces = np.array([[4, 1, 2], [0, 3, 1], [0, 2, 3], [1, 3, 2]], dtype=np.int32)

        result = prepare_solid_phase_model(_model(vertices, faces))

        self.assertTrue(result.is_success)
        self.assertEqual(4, result.value.stats.vertices)


def _model(vertices: np.ndarray, faces: np.ndarray) -> GeneratedModel:
    return GeneratedModel(
        vertices=vertices,
        faces=faces,
        stats=MeshStats(1.0, 0.0, 1.0, 1.0),
        thickness_field=0.0,
        visualization_field=None,
        visualization_label="",
        title="Solid Phase Test",
        description="test",
        profile={},
        grid_min=(0.0, 0.0, 0.0),
        grid_max=(1.0, 1.0, 1.0),
        grid_shape=(2, 2, 2),
    )


def _tetra_vertices() -> np.ndarray:
    return np.array(
        [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]],
        dtype=np.float32,
    )


def _tetra_faces() -> np.ndarray:
    return np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]], dtype=np.int32)


if __name__ == "__main__":
    unittest.main()

