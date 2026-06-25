from __future__ import annotations

import unittest
from unittest.mock import patch

import numpy as np

from services.import_geometry import (
    ImportedGeometry,
    build_imported_boundary,
    clear_imported_boundary_cache,
)


class ImportedBoundaryCacheTests(unittest.TestCase):
    """Regression tests for CAD imported boundary caching."""

    def setUp(self) -> None:
        """Clear shared boundary cache before each test."""
        clear_imported_boundary_cache()

    def tearDown(self) -> None:
        """Clear shared boundary cache after each test."""
        clear_imported_boundary_cache()

    def test_reuses_boundary_for_same_geometry_and_grid(self) -> None:
        """Repeated CAD boundary requests must not recompute the expensive mask."""
        geometry = _geometry()
        grid = _grid(4)

        with patch("services.import_geometry._build_imported_boundary_uncached", side_effect=_fake_boundary) as build:
            first = build_imported_boundary(geometry, *grid, np.array([1.0, 1.0, 1.0]), 0.0)
            second = build_imported_boundary(geometry, *grid, np.array([1.0, 1.0, 1.0]), 0.0)

        self.assertIs(first, second)
        self.assertEqual(1, build.call_count)

    def test_grid_change_does_not_reuse_old_boundary(self) -> None:
        """Changing mesh spacing/grid must compute a fresh CAD boundary."""
        geometry = _geometry()

        with patch("services.import_geometry._build_imported_boundary_uncached", side_effect=_fake_boundary) as build:
            build_imported_boundary(geometry, *_grid(4), np.array([1.0, 1.0, 1.0]), 0.0)
            build_imported_boundary(geometry, *_grid(5), np.array([1.0, 1.0, 1.0]), 0.0)

        self.assertEqual(2, build.call_count)


def _geometry() -> ImportedGeometry:
    return ImportedGeometry("part.stl", "part.stl", _Mesh())


def _grid(count: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    axis = np.linspace(0.0, 1.0, count, dtype=np.float32)
    return np.meshgrid(axis, axis, axis, indexing="ij")


def _fake_boundary(_geometry, real_x, _real_y, _real_z, _lengths, _padding):
    mask = np.ones_like(real_x, dtype=bool)
    boundary = np.full_like(real_x, -1.0, dtype=np.float32)
    return mask, boundary, object()


class _Mesh:
    bounds = (0.0, 1.0, 0.0, 1.0, 0.0, 1.0)
    n_cells = 12
    n_points = 8


if __name__ == "__main__":
    unittest.main()
