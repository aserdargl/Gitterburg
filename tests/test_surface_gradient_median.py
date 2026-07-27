from __future__ import annotations

import importlib
import unittest

import numpy as np

import services.model_physical_thickness as mpt
from core.acceleration_settings import (
    current_acceleration_settings,
    set_rust_acceleration_enabled,
)
from core.rust_backend import GRADIENT_UNAVAILABLE, RustGridBackend


def _rust_function():
    try:
        module = importlib.import_module("gitterburg_accel")
    except Exception:
        return None
    return getattr(module, "surface_gradient_median", None)


def _numpy_reference(field: np.ndarray, mask: np.ndarray, axes: tuple[np.ndarray, ...]) -> float | None:
    field_crop, mask_crop, axes_crop = mpt._crop_to_mask(field, mask, axes)
    gradient = mpt._gradient_magnitude(field_crop, axes_crop)
    return mpt._median_surface_gradient(field_crop, mask_crop, gradient)


def _sphere_field() -> tuple[np.ndarray, np.ndarray, tuple[np.ndarray, ...]]:
    n = 20
    axis = np.linspace(-2.0, 2.0, n, dtype=np.float32)
    gx, gy, gz = np.meshgrid(axis, axis, axis, indexing="ij")
    radius = np.sqrt(gx**2 + gy**2 + gz**2).astype(np.float32)
    field = (radius - 1.0).astype(np.float32)
    mask = np.ones_like(field, dtype=bool)
    return field, mask, (axis, axis, axis)


class SurfaceGradientMedianTests(unittest.TestCase):
    def test_wrapper_returns_sentinel_when_rust_disabled(self) -> None:
        field, mask, axes = _sphere_field()
        was_enabled = current_acceleration_settings().rust_enabled
        set_rust_acceleration_enabled(False)
        try:
            result = RustGridBackend().surface_gradient_median(field, mask, *axes)
        finally:
            set_rust_acceleration_enabled(was_enabled)
        self.assertIs(result, GRADIENT_UNAVAILABLE)

    def test_numpy_fallback_produces_finite_gradient(self) -> None:
        field, mask, axes = _sphere_field()
        value = _numpy_reference(field, mask, axes)
        self.assertIsNotNone(value)
        self.assertGreater(float(value), 0.0)

    @unittest.skipUnless(_rust_function() is not None, "Rust gradient kernel not built")
    def test_rust_matches_numpy(self) -> None:
        function = _rust_function()
        field, mask, axes = _sphere_field()
        actual = function(field, mask, *axes)
        expected = _numpy_reference(field, mask, axes)
        self.assertIsNotNone(actual)
        np.testing.assert_allclose(float(actual), float(expected), rtol=2e-3)


if __name__ == "__main__":
    unittest.main()
