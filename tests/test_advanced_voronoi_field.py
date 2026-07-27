from __future__ import annotations

import unittest
from unittest.mock import patch

import numpy as np
from scipy.spatial import cKDTree

from core.advanced_voronoi_field import build_advanced_voronoi_field


class AdvancedVoronoiFieldTests(unittest.TestCase):
    """Protect exact and multicore Advanced Voronoi evaluation."""

    def test_weighted_field_matches_exact_power_distance_order(self) -> None:
        """Weights must participate before the nearest seeds are selected."""
        axes = _grid_axes(5)
        with patch(
            "core.advanced_voronoi_field._RUST_BACKEND.evaluate_weighted_voronoi_field",
            return_value=None,
        ):
            actual = build_advanced_voronoi_field(
                axes, (1.0, 1.0, 1.0), 5, 17, 0.35, 0, True, False,
            )
        np.testing.assert_allclose(actual, _expected_weighted_field(axes), rtol=1e-6, atol=1e-6)

    def test_unweighted_field_queries_tree_once(self) -> None:
        """The removed weighted re-query path must not return."""
        _RecordingTree.query_count = 0
        with patch("core.advanced_voronoi_field.cKDTree", _RecordingTree):
            build_advanced_voronoi_field(
                _grid_axes(4), (1.0, 1.0, 1.0), 5, 17, 0.35, 0, False, False,
            )
        self.assertEqual(1, _RecordingTree.query_count)


class _RecordingTree:
    query_count = 0

    def __init__(self, seeds: np.ndarray) -> None:
        self._tree = cKDTree(seeds)

    def query(self, *args, **kwargs):
        type(self).query_count += 1
        return self._tree.query(*args, **kwargs)


def _grid_axes(size: int):
    axis = np.linspace(0.0, 1.0, size, dtype=np.float32)
    return np.meshgrid(axis, axis, axis, indexing="ij")


def _expected_weighted_field(axes) -> np.ndarray:
    rng = np.random.default_rng(17)
    seeds = rng.random((5, 3), dtype=np.float32)
    weights = rng.uniform(0.0, 0.35, size=5).astype(np.float32)
    points = np.column_stack(tuple(axis.ravel() for axis in axes))
    delta = points[:, None, :] - seeds[None, :, :]
    power = np.sum(delta * delta, axis=2) - weights[None, :]
    nearest = np.sort(power, axis=1)[:, :2]
    return (nearest[:, 1] - nearest[:, 0]).reshape(axes[0].shape)


if __name__ == "__main__":
    unittest.main()

