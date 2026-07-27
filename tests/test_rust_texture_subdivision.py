from __future__ import annotations

import importlib
import unittest
from unittest.mock import patch

import numpy as np
import pyvista as pv

from core.acceleration_settings import set_rust_acceleration_enabled
from core.rust_backend import RustGridBackend
from services.texture import subdivision


class RustTextureSubdivisionTests(unittest.TestCase):
    """Protect native subdivision and the Python fallback contract."""

    def tearDown(self) -> None:
        """Restore the default disabled acceleration state."""
        set_rust_acceleration_enabled(False)

    def test_native_triangle_subdivision_matches_established_geometry(self) -> None:
        """One selected triangle must produce shared midpoints and four children."""
        try:
            module = importlib.import_module("gitterburg_accel")
        except ImportError:
            self.skipTest("Rust acceleration module is not installed.")
        set_rust_acceleration_enabled(True)
        result = RustGridBackend(module).subdivide_triangles(*_triangle_arrays(), [0])
        self.assertIsNotNone(result)
        self.assertEqual((6, 3), result[0].shape)
        self.assertEqual((4, 3), result[1].shape)
        np.testing.assert_array_equal(result[2], np.arange(4, dtype=np.int64))

    def test_service_does_not_restore_python_path_after_native_success(self) -> None:
        """A native result must bypass the retired interpreted face loop."""
        expected = _native_result()
        backend = _SubdivisionBackend(expected)
        with patch.object(subdivision, "_RUST_SUBDIVISION_BACKEND", backend):
            with patch.object(subdivision, "_python_subdivision", side_effect=AssertionError("old path restored")):
                mesh, selected = subdivision.subdivide_selected_faces(_triangle_mesh(), {0})
        self.assertEqual(4, mesh.n_cells)
        self.assertEqual(set(range(4)), selected)

    def test_service_falls_back_when_native_module_is_unavailable(self) -> None:
        """The established Python result must remain available without Rust."""
        with patch.object(subdivision, "_RUST_SUBDIVISION_BACKEND", _SubdivisionBackend(None)):
            mesh, selected = subdivision.subdivide_selected_faces(_triangle_mesh(), {0})
        self.assertEqual(4, mesh.n_cells)
        self.assertEqual(set(range(4)), selected)


class _SubdivisionBackend:
    def __init__(self, result) -> None:
        self._result = result

    def subdivide_triangles(self, *_args):
        return self._result


def _triangle_arrays() -> tuple[np.ndarray, np.ndarray]:
    points = np.array([[0, 0, 0], [2, 0, 0], [0, 2, 0]], dtype=np.float32)
    faces = np.array([[0, 1, 2]], dtype=np.int32)
    return points, faces


def _triangle_mesh():
    points, faces = _triangle_arrays()
    return pv.PolyData(points, np.array([3, *faces[0]], dtype=np.int32))


def _native_result():
    points = np.array(
        [[0, 0, 0], [2, 0, 0], [0, 2, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]],
        dtype=np.float32,
    )
    faces = np.array([[0, 3, 5], [1, 4, 3], [2, 5, 4], [3, 4, 5]], dtype=np.int32)
    return points, faces, np.arange(4, dtype=np.int64)


if __name__ == "__main__":
    unittest.main()

