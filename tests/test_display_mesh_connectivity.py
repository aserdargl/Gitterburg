"""Display conversion preserves triangle order, precision and model ownership."""

import gc
from types import SimpleNamespace

import numpy as np
import pyvista as pv

from ui_components.main_window_generation_mixin import MainWindowGenerationMixin


def test_regular_faces_preserve_exact_triangles_without_changing_the_model():
    vertices = np.array([[1, 0, 0], [1 + 1e-9, 0, 0], [1, 1, 0], [1, 0, 1]], np.float64)
    faces = np.array([[0, 1, 2], [1, 3, 2]], np.int32)
    expected_vertices, expected_faces = vertices.copy(), faces.copy()
    model = SimpleNamespace(vertices=vertices, faces=faces)
    mesh = MainWindowGenerationMixin._pyvista_mesh_part(model, pv)
    np.testing.assert_array_equal(mesh.points, expected_vertices)
    np.testing.assert_array_equal(mesh.regular_faces, expected_faces)
    np.testing.assert_array_equal(model.vertices, expected_vertices)
    np.testing.assert_array_equal(model.faces, expected_faces)
    del model, vertices, faces
    gc.collect()
    np.testing.assert_array_equal(mesh.points, expected_vertices)
    np.testing.assert_array_equal(mesh.regular_faces, expected_faces)
