import unittest

import numpy as np

from services.merge_methods import MERGE_METHODS, get_merge_method
from services.merge_methods.advanced_blend_constants import DISTANCE_BLEND_KEY, WENDLAND_BLEND_KEY
from services.merge_methods.base_merge_method import MergeContext, MergeFieldState


class AdvancedMergeMethodTests(unittest.TestCase):
    """Regression tests for distance-normalized and compact RBF blends."""

    def test_new_methods_are_last_in_registry(self) -> None:
        """Requested advanced methods must remain at the bottom of merge selectors."""
        self.assertEqual([DISTANCE_BLEND_KEY, WENDLAND_BLEND_KEY], list(MERGE_METHODS)[-2:])

    def test_wendland_blend_preserves_endpoints_and_midpoint(self) -> None:
        """Normalized Wendland bases must form a symmetric partition of unity."""
        result = get_merge_method(WENDLAND_BLEND_KEY).apply(_state(0.0), _state(10.0), _context(), {})
        np.testing.assert_allclose(result.raw_field, np.asarray([0.0, 5.0, 10.0]), atol=1e-6)

    def test_distance_blend_normalizes_field_gradient(self) -> None:
        """Pseudo-distance blending must reduce dependence on algebraic field scale."""
        left = _array_state(np.asarray([-2.0, 0.0, 2.0], dtype=np.float32))
        right = _array_state(np.asarray([-20.0, 0.0, 20.0], dtype=np.float32))
        result = get_merge_method(DISTANCE_BLEND_KEY).apply(left, right, _context(), {})
        np.testing.assert_allclose(result.signed_field, np.asarray([-1.0, 0.0, 1.0]), atol=1e-5)


def _state(value: float) -> MergeFieldState:
    return _array_state(np.full(3, value, dtype=np.float32))


def _array_state(values: np.ndarray) -> MergeFieldState:
    return MergeFieldState("Structure", "tpms", values, np.zeros_like(values), values)


def _context() -> MergeContext:
    coordinate = np.asarray([0.0, 0.5, 1.0], dtype=np.float32)
    return MergeContext("X", coordinate, coordinate, coordinate, coordinate, (2.0, 1.0, 1.0), 0.5, 0, 1)


if __name__ == "__main__":
    unittest.main()

