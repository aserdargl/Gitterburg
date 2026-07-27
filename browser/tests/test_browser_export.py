from __future__ import annotations

import unittest
from io import BytesIO
from zipfile import ZipFile

import numpy as np

from browser.api.step_export_adapter import export_step_artifact
from browser.api.three_mf_export_adapter import export_3mf_artifact


class BrowserExportTest(unittest.TestCase):
    """Validate real browser STEP artifacts through Open CASCADE."""

    def test_step_artifact_is_a_nonempty_iso_10303_file(self) -> None:
        """A closed tetra mesh must produce a real STEP exchange file."""
        result = export_step_artifact(_vertices(), _faces())
        self.assertTrue(result.is_success, result.error)
        self.assertIsNotNone(result.value)
        self.assertIn(b"ISO-10303-21", result.value.content)
        self.assertEqual("gitterburg-solid.step", result.value.filename)

    def test_step_artifact_rejects_an_open_triangle(self) -> None:
        """An open browser surface must not produce a misleading STEP solid."""
        result = export_step_artifact(_vertices(), np.array([[0, 1, 2]], dtype=np.int32))
        self.assertFalse(result.is_success)
        self.assertIn("closed", result.error)

    def test_step_artifact_supports_multiple_closed_bodies(self) -> None:
        """A closed Sheet with separate bodies must export as real STEP solids."""
        vertices = np.vstack((_vertices(), _vertices() + np.array([2, 0, 0])))
        faces = np.vstack((_faces(), _faces() + len(_vertices())))
        result = export_step_artifact(vertices, faces)
        self.assertTrue(result.is_success, result.error)
        self.assertIn(b"ISO-10303-21", result.value.content)
        self.assertEqual(2, result.value.content.count(b"MANIFOLD_SOLID_BREP"))

    def test_3mf_artifact_contains_a_triangle_mesh(self) -> None:
        """The browser artifact must be a readable 3MF package."""
        result = export_3mf_artifact(_vertices(), _faces())
        self.assertTrue(result.is_success, result.error)
        self.assertEqual("gitterburg-model.3mf", result.value.filename)
        with ZipFile(BytesIO(result.value.content)) as package:
            model = package.read("3D/3dmodel.model")
        self.assertIn(b"<triangle ", model)


def _vertices() -> np.ndarray:
    return np.array(
        [[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]],
        dtype=np.float64,
    )


def _faces() -> np.ndarray:
    return np.array(
        [[0, 1, 2], [0, 3, 1], [1, 3, 2], [2, 3, 0]],
        dtype=np.int32,
    )
