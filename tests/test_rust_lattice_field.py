from __future__ import annotations

import unittest

import numpy as np

from core.acceleration_settings import (
    current_acceleration_settings,
    set_rust_acceleration_enabled,
)
from core.libraries import LATTICE_FUNCTIONS, lattice_library
from core.rust_backend import RustGridBackend


class RustLatticeFieldTests(unittest.TestCase):
    """Protect native strut-lattice evaluation and its NumPy fallback."""

    def setUp(self) -> None:
        """Remember the caller's acceleration state."""
        self._rust_was_enabled = current_acceleration_settings().rust_enabled

    def tearDown(self) -> None:
        """Restore the caller's acceleration state."""
        set_rust_acceleration_enabled(self._rust_was_enabled)

    def test_backend_uses_native_lattice_function(self) -> None:
        """The adapter must normalize arrays before calling the extension."""
        set_rust_acceleration_enabled(True)
        backend = RustGridBackend(_FakeRustModule())
        grid = np.zeros((2, 2, 2), dtype=np.float64)

        result = backend.evaluate_lattice_field("BCC", grid, grid, grid)

        np.testing.assert_array_equal(result, np.full(grid.shape, 7.0, dtype=np.float32))

    def test_supported_native_fields_match_numpy_formulas(self) -> None:
        """Every native strut formula must preserve the established field."""
        set_rust_acceleration_enabled(True)
        axis = np.linspace(-1.7, 7.2, 9, dtype=np.float32)
        grids = np.meshgrid(axis, axis, axis, indexing="ij")
        for name in LATTICE_FUNCTIONS:
            with self.subTest(name=name):
                expected = LATTICE_FUNCTIONS[name](*grids)
                actual = lattice_library(name, *grids)
                np.testing.assert_allclose(actual, expected, rtol=2e-5, atol=2e-5)


class _FakeRustModule:
    def evaluate_lattice_field(self, _name, x_grid, _y_grid, _z_grid):
        return np.full(x_grid.shape, 7.0, dtype=np.float32)


if __name__ == "__main__":
    unittest.main()
