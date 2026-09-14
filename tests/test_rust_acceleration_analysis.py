from __future__ import annotations

import importlib.util
import unittest
from unittest.mock import patch

import numpy as np

import core.analysis as analysis
import core.grid as grid
from core.acceleration_settings import set_rust_acceleration_enabled
from core.acceleration_warning_state import pop_rust_acceleration_warning
from core.rust_backend import RustGridBackend


class _FakeAnalysisBackend:
    def find_density_threshold(self, field_values, mask, density_pct):
        return analysis._find_density_threshold_numpy(field_values, mask, density_pct)

    def calculate_mesh_stats(
        self,
        field_values,
        thickness_field,
        mask,
        cell_size,
        dims,
        point_counts,
        faces,
        vertices,
        signed_field_override,
    ):
        stats = analysis._calculate_mesh_stats_numpy(
            field_values,
            thickness_field,
            mask,
            cell_size,
            dims,
            point_counts,
            faces,
            vertices,
            signed_field_override,
        )
        return stats.relative_density, stats.porosity, stats.solid_volume, stats.surface_area


class _FakeBoundaryBackend:
    def build_boundary_field(self, real_x, real_y, real_z, lengths, boundary_type, radius_value):
        return grid._get_boundary_numpy(real_x, real_y, real_z, lengths, boundary_type, radius_value)


class RustAccelerationAnalysisTests(unittest.TestCase):
    def setUp(self) -> None:
        self.original_analysis_backend = analysis._RUST_ANALYSIS_BACKEND
        self.original_grid_backend = grid._RUST_GRID_BACKEND
        with patch("core.acceleration_settings.importlib.util.find_spec", return_value=object()):
            set_rust_acceleration_enabled(True)

    def tearDown(self) -> None:
        analysis._RUST_ANALYSIS_BACKEND = self.original_analysis_backend
        grid._RUST_GRID_BACKEND = self.original_grid_backend
        set_rust_acceleration_enabled(False)
        pop_rust_acceleration_warning()

    def test_boundary_acceleration_preserves_numpy_values(self) -> None:
        grid._RUST_GRID_BACKEND = _FakeBoundaryBackend()
        real_x, real_y, real_z = np.meshgrid(
            np.linspace(0, 2, 3, dtype=np.float32),
            np.linspace(0, 2, 3, dtype=np.float32),
            np.linspace(0, 2, 3, dtype=np.float32),
            indexing="ij",
        )

        actual = grid.get_boundary(real_x, real_y, real_z, np.array([2.0, 2.0, 2.0]), "Spherical", 0.0)
        expected = grid._get_boundary_numpy(real_x, real_y, real_z, np.array([2.0, 2.0, 2.0]), "Spherical", 0.0)

        np.testing.assert_allclose(actual, expected)

    def test_threshold_acceleration_preserves_numpy_value(self) -> None:
        analysis._RUST_ANALYSIS_BACKEND = _FakeAnalysisBackend()
        field = np.array([-3.0, -1.0, 2.0, 4.0], dtype=np.float32)
        mask = np.array([True, True, False, True])

        actual = analysis.find_density_threshold(field, mask, 50.0)

        self.assertEqual(actual, analysis._find_density_threshold_numpy(field, mask, 50.0))

    def test_mesh_stats_acceleration_preserves_numpy_values(self) -> None:
        analysis._RUST_ANALYSIS_BACKEND = _FakeAnalysisBackend()
        field = np.array([[[0.1, 0.4], [0.2, 0.6]]], dtype=np.float32)
        mask = np.ones_like(field, dtype=bool)
        faces = np.array([[0, 1, 2]], dtype=np.int32)
        vertices = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], dtype=np.float32)

        actual = analysis.calculate_mesh_stats(field, 0.3, mask, 1.0, [1.0, 1.0, 1.0], np.array([1, 2, 2]), faces, vertices)
        expected = analysis._calculate_mesh_stats_numpy(field, 0.3, mask, 1.0, [1.0, 1.0, 1.0], np.array([1, 2, 2]), faces, vertices)

        self.assertEqual(actual, expected)

    def test_preview_stats_can_skip_surface_area(self) -> None:
        """Preview stats must avoid the expensive triangle area pass."""
        field = np.array([[[0.1, 0.4], [0.2, 0.6]]], dtype=np.float32)
        mask = np.ones_like(field, dtype=bool)
        faces = np.array([[0, 1, 2]], dtype=np.int32)
        vertices = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], dtype=np.float32)

        actual = analysis.calculate_mesh_stats(
            field,
            0.3,
            mask,
            1.0,
            [1.0, 1.0, 1.0],
            np.array([1, 2, 2]),
            faces,
            vertices,
            include_surface_area=False,
        )

        self.assertEqual(0.5, actual.relative_density)
        self.assertEqual(0.0, actual.surface_area)

    @unittest.skipUnless(importlib.util.find_spec("gitterburg_accel"), "Rust module unavailable")
    def test_native_stats_accept_double_precision_mesh_without_fallback(self) -> None:
        """Float64 and strided meshes must reach Rust without changing source data."""
        import gitterburg_accel

        analysis._RUST_ANALYSIS_BACKEND = RustGridBackend(gitterburg_accel)
        for dtype in (np.float32, np.float64):
            for strided in (False, True):
                with self.subTest(dtype=dtype, strided=strided):
                    self._assert_native_mesh_stats(dtype, strided)

    def _assert_native_mesh_stats(self, dtype, strided) -> None:
        vertices = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], dtype=dtype)
        vertices += 2**26 if dtype == np.float64 else 0
        faces = np.array([[0, 1, 2]], dtype=np.int64)
        if strided:
            vertices, faces = vertices[:, ::-1], faces[:, ::-1]
        original = vertices.copy()
        field = np.tile(np.array([0.1, 0.4], dtype=np.float32), (2, 2, 1))
        args = (field, 0.3, np.ones_like(field, dtype=bool), 1.0, [1.0] * 3, np.array(field.shape), faces, vertices)
        expected = analysis._calculate_mesh_stats_numpy(*args)
        with patch.object(analysis, "_calculate_mesh_stats_numpy", side_effect=AssertionError("Unexpected fallback")):
            actual = analysis.calculate_mesh_stats(*args)
        self.assertEqual(expected, actual)
        self.assertEqual(dtype, vertices.dtype)
        np.testing.assert_array_equal(original, vertices)
        self.assertIsNone(pop_rust_acceleration_warning())

    @unittest.skipUnless(importlib.util.find_spec("gitterburg_accel"), "Rust module unavailable")
    def test_native_surface_area_preserves_double_precision_coordinates(self) -> None:
        """Both native dtypes and the shared wrapper must preserve triangle area."""
        import gitterburg_accel

        faces = np.array([[0, 1, 2]], dtype=np.int32)
        for dtype in (np.float32, np.float64):
            vertices = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], dtype=dtype)
            vertices += 2**26 if dtype == np.float64 else 0
            self.assertEqual(0.5, gitterburg_accel.calculate_surface_area(vertices, faces))
            self.assertEqual(0.5, RustGridBackend(gitterburg_accel).calculate_surface_area(vertices, faces))
        self.assertIsNone(pop_rust_acceleration_warning())


if __name__ == "__main__":
    unittest.main()

