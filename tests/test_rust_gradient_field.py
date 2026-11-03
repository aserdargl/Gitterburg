from __future__ import annotations

import unittest

import numpy as np

from core.acceleration_settings import (
    current_acceleration_settings,
    set_rust_acceleration_enabled,
)
from core.rust_backend import RustGridBackend


class _LegacyRustModule:
    pass


class RustGradientFieldTests(unittest.TestCase):
    """Regression tests for the optional Cartesian Gradient Rust kernel."""

    def setUp(self) -> None:
        self._rust_was_enabled = current_acceleration_settings().rust_enabled
        set_rust_acceleration_enabled(True)

    def tearDown(self) -> None:
        set_rust_acceleration_enabled(self._rust_was_enabled)

    def test_legacy_module_uses_numpy_fallback(self) -> None:
        """An older extension must not break Gradient generation."""
        result = RustGridBackend(_LegacyRustModule()).build_cartesian_gradient_field(
            _normalized_axes(), _starts(), _middles(), _ends(), _active_axes(),
        )
        self.assertIsNone(result)

    def test_rust_cartesian_field_matches_vectorized_reference(self) -> None:
        """The fused Rust field must preserve multi-axis averaging."""
        result = RustGridBackend().build_cartesian_gradient_field(
            _normalized_axes(), _starts(), _middles(), _ends(), _active_axes(),
        )
        self.assertIsNotNone(result)
        np.testing.assert_allclose(result, _reference_field(), rtol=1.0e-6)

    def test_fused_signed_field_matches_threshold_reference(self) -> None:
        """The fused kernel must preserve Sheet morphology and boundary clipping."""
        field = np.linspace(-2.0, 2.0, 24, dtype=np.float32).reshape(2, 3, 4)
        boundary = np.full(field.shape, -0.5, dtype=np.float32)
        result = RustGridBackend().build_cartesian_gradient_signed_field(
            field, boundary, _normalized_axes(), _starts(), _middles(), _ends(),
            _active_axes(), "Sheet", "Phase A",
        )
        expected = np.maximum(np.abs(field) - _reference_field(), boundary)
        self.assertIsNotNone(result)
        np.testing.assert_allclose(result, expected, rtol=1.0e-6)


def _normalized_axes() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    return (
        np.linspace(0.0, 1.0, 2, dtype=np.float32),
        np.linspace(0.0, 1.0, 3, dtype=np.float32),
        np.linspace(0.0, 1.0, 4, dtype=np.float32),
    )


def _starts() -> np.ndarray:
    return np.array([1.0, 2.0, 3.0], dtype=np.float32)


def _ends() -> np.ndarray:
    return np.array([3.0, 4.0, 5.0], dtype=np.float32)


def _middles() -> np.ndarray:
    return np.array([4.0, 3.0, 2.0], dtype=np.float32)


def _active_axes() -> np.ndarray:
    return np.array([True, False, True], dtype=bool)


def _reference_field() -> np.ndarray:
    x_axis, _, z_axis = _normalized_axes()
    x_values = _piecewise(x_axis, 1.0, 4.0, 3.0)[:, None, None]
    z_values = _piecewise(z_axis, 3.0, 2.0, 5.0)[None, None, :]
    return np.broadcast_to((x_values + z_values) * 0.5, (2, 3, 4))


def _piecewise(axis: np.ndarray, start: float, middle: float, end: float) -> np.ndarray:
    return np.where(
        axis <= 0.5,
        start + (middle - start) * axis * 2.0,
        middle + (end - middle) * (axis - 0.5) * 2.0,
    )
