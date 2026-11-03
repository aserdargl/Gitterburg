from __future__ import annotations

import numpy as np

from services.gradient_density_field import (
    GradientAxis,
    build_gradient_density_field,
    gradient_density_values,
)


def test_explicit_middle_creates_two_linear_density_segments() -> None:
    coordinate = np.linspace(0.0, 1.0, 5, dtype=np.float32)
    axis = GradientAxis("z", "Z", coordinate, 20.0, 40.0, 80.0)

    field, _ = build_gradient_density_field({}, coordinate.shape, (axis,), float)

    np.testing.assert_allclose(field, [20.0, 50.0, 80.0, 60.0, 40.0])


def test_automatic_middle_preserves_legacy_start_end_field() -> None:
    coordinate = np.linspace(0.0, 1.0, 5, dtype=np.float32)
    axis = GradientAxis("z", "Z", coordinate, 20.0, 80.0)

    field, _ = build_gradient_density_field({}, coordinate.shape, (axis,), float)

    np.testing.assert_allclose(field, [20.0, 35.0, 50.0, 65.0, 80.0])


def test_multiple_axes_average_their_midpoint_fields() -> None:
    coordinate = np.array([0.0, 0.5, 1.0], dtype=np.float32)
    x_axis = GradientAxis("x", "X", coordinate, 10.0, 30.0, 90.0)
    z_axis = GradientAxis("z", "Z", coordinate, 30.0, 50.0, 10.0)

    field, _ = build_gradient_density_field(
        {}, coordinate.shape, (x_axis, z_axis), float,
    )

    np.testing.assert_allclose(field, [20.0, 50.0, 40.0])


def test_midpoint_density_is_included_in_streamed_threshold_samples() -> None:
    coordinate = np.zeros(1, dtype=np.float32)
    axis = GradientAxis("z", "Z", coordinate, 20.0, 40.0, 80.0)

    assert gradient_density_values((axis,)) == (20.0, 40.0, 80.0)

