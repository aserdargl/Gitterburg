from __future__ import annotations

import numpy as np
import pytest
from scipy.integrate import cumulative_trapezoid

from core.grid import build_graded_grid
from services.model_generation_context import ModelGenerationContext
from services.model_grid_builder import build_model_grid
from services.model_value_validator import _validate_cell_pitch_gradient_values


def _values():
    return dict(cell=2.0, height=12.0, gradient_mode="cell_pitch", cp_density=30.0,
                grad_x=False, grad_y=False, grad_z=True, z_start=3.0, z_end=6.0)


def _grid(values):
    context = ModelGenerationContext([12.0] * 3, False, 0.0, "Cuboid", 0.0,
                                     (0.0,) * 6, [12.0] * 3, (0.0,) * 3)
    return build_model_grid("Gradient", values, context, 10, None, 1.0)


def test_middle_controls_phase_and_local_pitch_in_shared_grid():
    grid = _grid({**_values(), "z_middle": 12.0})
    z = grid.real_z[0, 0, :]
    expected_pitch = np.interp(z, [0.0, 6.0, 12.0], [4.0, 1.0, 2.0])
    expected_phase = cumulative_trapezoid(2 * np.pi / expected_pitch, x=z, initial=0)
    np.testing.assert_allclose(grid.z_grid[0, 0, :], expected_phase, rtol=2e-7)
    np.testing.assert_allclose(grid.visualization_field[0, 0, :], np.cbrt(4 * expected_pitch), rtol=2e-7)
    baseline = _grid(_values())
    assert not np.allclose(grid.z_grid, baseline.z_grid)
    np.testing.assert_array_equal(grid.x_grid, baseline.x_grid)


def test_auto_keeps_original_grid_and_cache_separates_middle():
    baseline = build_graded_grid(np.array([2., 2., 4.]), np.array([2., 2., 2.]),
                                 [12.] * 3, 10, target_spacing_mm=1.0)
    actual = _grid(_values())
    np.testing.assert_array_equal(actual.z_grid, baseline[2])
    explicit = _grid({**_values(), "z_middle": 12.0})
    different = _grid({**_values(), "z_middle": 2.0})
    assert not np.allclose(explicit.z_grid, different.z_grid)
    np.testing.assert_array_equal(_grid(_values()).z_grid, baseline[2])


@pytest.mark.parametrize("middle", [0., -1., float("nan"), float("inf")])
def test_invalid_middle_cell_count_is_rejected(middle):
    with pytest.raises(ValueError, match="Middle Z cell count"):
        _validate_cell_pitch_gradient_values({**_values(), "z_middle": middle})


def test_middle_cell_count_can_exceed_density_percentage_range():
    _validate_cell_pitch_gradient_values({**_values(), "z_middle": 150.0})
    _validate_cell_pitch_gradient_values(_values())


def test_disabled_axis_middle_does_not_change_geometry():
    baseline = _grid(_values())
    actual = _grid({**_values(), "x_middle": 9.0})
    np.testing.assert_array_equal(actual.x_grid, baseline.x_grid)
    np.testing.assert_array_equal(actual.z_grid, baseline.z_grid)
