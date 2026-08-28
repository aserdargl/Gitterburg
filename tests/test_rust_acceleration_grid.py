from __future__ import annotations

import importlib
import unittest
from unittest.mock import patch

import numpy as np

import core.grid as grid
from constants import DEFAULT_RUST_ACCELERATION_ENABLED
from core.rust_backend import RustGridBackend
from core.acceleration_settings import current_acceleration_settings, set_rust_acceleration_enabled
from core.acceleration_warning_state import pop_rust_acceleration_warning


class _FakeRustGridBackend:
    def __init__(self) -> None:
        self.calls = 0

    def build_uniform_grid(self, cell_size, dims, point_counts):
        self.calls += 1
        return grid._build_numpy_uniform_arrays(cell_size, dims, point_counts) + (point_counts,)


class RustAccelerationGridTests(unittest.TestCase):
    def setUp(self) -> None:
        self.original_backend = grid._RUST_GRID_BACKEND
        grid._GRID_CACHE.clear()
        set_rust_acceleration_enabled(False)

    def tearDown(self) -> None:
        grid._RUST_GRID_BACKEND = self.original_backend
        grid._GRID_CACHE.clear()
        set_rust_acceleration_enabled(False)
        pop_rust_acceleration_warning()

    def test_disabled_rust_acceleration_uses_python_grid_path(self) -> None:
        fake_backend = _FakeRustGridBackend()
        grid._RUST_GRID_BACKEND = fake_backend

        result = grid.build_grid(2.0, [1.0, 1.0, 1.0], 8)

        self.assertEqual(fake_backend.calls, 0)
        self.assertEqual(result[-1].tolist(), [8, 8, 8])

    def test_rust_acceleration_remains_enabled_by_default(self) -> None:
        """Protect the native-first runtime policy from regressing."""
        self.assertTrue(DEFAULT_RUST_ACCELERATION_ENABLED)

    def test_disabled_rust_backend_does_not_warn_for_missing_module(self) -> None:
        backend = RustGridBackend()

        result = backend.build_uniform_grid(2.0, [1.0, 1.0, 1.0], np.array([8, 8, 8]))

        self.assertIsNone(result)
        self.assertIsNone(pop_rust_acceleration_warning())

    def test_missing_rust_module_keeps_setting_disabled(self) -> None:
        with patch("core.acceleration_settings.importlib.util.find_spec", return_value=None):
            set_rust_acceleration_enabled(True)

        self.assertFalse(current_acceleration_settings().rust_enabled)

    def test_enabled_rust_acceleration_preserves_grid_values(self) -> None:
        expected = grid.build_grid(2.0, [1.0, 1.0, 1.0], 8)
        grid._GRID_CACHE.clear()
        grid._RUST_GRID_BACKEND = _FakeRustGridBackend()
        with patch("core.acceleration_settings.importlib.util.find_spec", return_value=object()):
            set_rust_acceleration_enabled(True)

        actual = grid.build_grid(2.0, [1.0, 1.0, 1.0], 8)

        for left, right in zip(expected[:6], actual[:6]):
            np.testing.assert_allclose(left, right)

    def test_native_grid_preserves_exact_python_coordinates(self) -> None:
        """Native coordinates must not move topology-sensitive isosurfaces."""
        try:
            module = importlib.import_module("gitterburg_accel")
        except ImportError:
            self.skipTest("Rust acceleration module is not installed.")
        with patch("core.acceleration_settings.importlib.util.find_spec", return_value=object()):
            set_rust_acceleration_enabled(True)
        expected = grid._build_numpy_uniform_arrays(
            np.full(3, 2.0), np.full(3, 2.0), np.full(3, 31, dtype=np.int32),
        )
        actual = RustGridBackend(module).build_uniform_grid(
            np.full(3, 2.0), np.full(3, 2.0), np.full(3, 31, dtype=np.int32),
        )
        self.assertIsNotNone(actual)
        for left, right in zip(expected, actual[:6]):
            np.testing.assert_array_equal(left, right)

    def test_rust_backend_failure_reports_warning_and_falls_back(self) -> None:
        class BrokenModule:
            def build_uniform_grid(self, *_args):
                raise RuntimeError("native crash")

        with patch("core.acceleration_settings.importlib.util.find_spec", return_value=object()):
            set_rust_acceleration_enabled(True)
        backend = RustGridBackend(BrokenModule())

        result = backend.build_uniform_grid(2.0, [1.0, 1.0, 1.0], np.array([8, 8, 8]))

        self.assertIsNone(result)
        self.assertIn("native crash", pop_rust_acceleration_warning() or "")


if __name__ == "__main__":
    unittest.main()
