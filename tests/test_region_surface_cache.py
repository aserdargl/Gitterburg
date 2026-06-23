from __future__ import annotations

import unittest

from services.region_surface_cache import cached_region_surface, clear_region_surface_cache


class FakeSurface:
    """Small surface test double with PyVista-like chaining."""

    n_points = 3
    n_cells = 1

    def triangulate(self):
        """Return the triangulated surface."""
        return self

    def clean(self):
        """Return the cleaned surface."""
        return self


class FakeMesh:
    """Small mesh test double that counts surface extraction calls."""

    n_points = 3
    n_cells = 1

    def __init__(self) -> None:
        self.extract_count = 0
        self.surface = FakeSurface()

    def extract_surface(self, algorithm: str):
        """Return a fake extracted surface."""
        self.extract_count += 1
        return self.surface


class RegionSurfaceCacheTest(unittest.TestCase):
    """Regression tests for Region Studio surface normalization caching."""

    def tearDown(self) -> None:
        clear_region_surface_cache()

    def test_cached_surface_reuses_normalized_mesh(self) -> None:
        """The same region mesh must not repeat the expensive surface pipeline."""
        mesh = FakeMesh()

        first = cached_region_surface(mesh)
        second = cached_region_surface(mesh)

        self.assertIs(first, second)
        self.assertEqual(1, mesh.extract_count)


if __name__ == "__main__":
    unittest.main()

