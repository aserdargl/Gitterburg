from __future__ import annotations

import numpy as np
import pytest

from services.merge_methods import (
    MERGE_METHODS,
    get_merge_method,
    merge_method_key_from_display,
    merge_method_options,
)
from services.merge_methods.base_merge_method import MergeContext, MergeFieldState
from services.model_service_fields import _build_sequential_merge


BOOLEAN_EXPECTATIONS = {
    "union": np.asarray([-1.0, -1.0, 1.0]),
    "intersection": np.asarray([-1.0, 1.0, 1.0]),
    "difference": np.asarray([1.0, -1.0, 1.0]),
}
CORRIDOR_METHODS = {
    "lerp", "smoothstep", "iq_smin", "cosine", "threshold_grading",
    "gaussian_local", "periodic", "r_function", "masking_partition",
    "nothing", "gradient_normalized_distance", "wendland_c2",
}
SIGNED_VISUALIZATION_METHODS = (
    "iq_smin", "r_function", "masking_partition", "gradient_normalized_distance",
)


def test_registry_round_trips_every_hybrid_method() -> None:
    """Every selector label must resolve back to its single registry key."""
    assert len(merge_method_options()) == len(MERGE_METHODS)
    assert len(set(merge_method_options())) == len(MERGE_METHODS)
    for key, method in MERGE_METHODS.items():
        assert merge_method_key_from_display(method.display_name) == key


@pytest.mark.parametrize("method_key", tuple(MERGE_METHODS))
def test_every_hybrid_method_returns_finite_shape_preserving_fields(method_key: str) -> None:
    """Every registered method must execute with its declared defaults."""
    result = get_merge_method(method_key).apply(_left_state(), _right_state(), _context(), {})
    for values in (result.raw_field, result.threshold, result.as_signed()):
        assert values.shape == _coordinate().shape
        assert np.isfinite(values).all()


@pytest.mark.parametrize("method_key", tuple(CORRIDOR_METHODS))
def test_corridor_methods_preserve_left_and_right_sides(method_key: str) -> None:
    """Local Hybrid transitions must hand off to the selected endpoint fields."""
    result = get_merge_method(method_key).apply(_left_state(), _right_state(), _context(), {})
    assert np.signbit(result.as_signed()[0])
    assert not np.signbit(result.as_signed()[-1])


@pytest.mark.parametrize(("method_key", "expected"), tuple(BOOLEAN_EXPECTATIONS.items()))
def test_voxel_boolean_methods_follow_negative_inside_truth_table(
    method_key: str, expected: np.ndarray,
) -> None:
    """Boolean operators must use the documented negative-inside convention."""
    left = _signed_state(np.asarray([-1.0, -1.0, 1.0], dtype=np.float32))
    right = _signed_state(np.asarray([-1.0, 1.0, 1.0], dtype=np.float32))
    result = get_merge_method(method_key).apply(left, right, _context(3), {})
    np.testing.assert_array_equal(result.as_signed(), expected)


@pytest.mark.parametrize("operator_type", ("Union", "Intersection"))
@pytest.mark.parametrize("emphasis", (0.0, 1.0, 6.0))
def test_r_function_preserves_boolean_sign_at_all_saved_emphasis_values(
    operator_type: str, emphasis: float,
) -> None:
    """Legacy emphasis values must not invert R-function inside/outside signs."""
    left = _signed_state(np.asarray([-10.0, -10.0, 10.0], dtype=np.float32))
    right = _signed_state(np.asarray([-10.0, 10.0, 10.0], dtype=np.float32))
    params = {"operator_type": operator_type, "boundary_emphasis": emphasis, "sharpness": 64.0}
    result = get_merge_method("r_function").apply(left, right, _mid_context(3), params)
    expected = BOOLEAN_EXPECTATIONS[operator_type.lower()]
    np.testing.assert_array_equal(np.sign(result.as_signed()), expected)


@pytest.mark.parametrize("method_key", SIGNED_VISUALIZATION_METHODS)
def test_signed_merge_methods_preserve_gradient_ruler_values(method_key: str) -> None:
    """Signed-field merges must retain source thresholds for the Gradient ruler."""
    left = _signed_state_with_threshold(-1.0, 0.2)
    right = _signed_state_with_threshold(1.0, 0.8)
    result = get_merge_method(method_key).apply(left, right, _context(), {})
    assert float(np.ptp(result.threshold)) > 0.0


@pytest.mark.parametrize("method_key", SIGNED_VISUALIZATION_METHODS)
def test_real_hybrid_path_keeps_gradient_ruler_field(method_key: str) -> None:
    """The shared Hybrid/Fusion path must return a nonconstant ruler field."""
    x_grid, y_grid, z_grid = _regular_grids()
    result = _build_sequential_merge(
        "Hybrid", _hybrid_structures(), [{"method": method_key}], "X",
        x_grid, y_grid, z_grid, x_grid, y_grid, z_grid,
        [2.0, 2.0, 2.0], np.ones(x_grid.shape, dtype=bool),
    )
    assert float(np.ptp(result[1])) > 0.0


def test_periodic_modulation_vanishes_at_both_corridor_endpoints() -> None:
    """Frequency, phase, and amplitude must never corrupt endpoint ownership."""
    params = {"frequency": 2.75, "phase": 137.0, "amplitude": 3.0}
    result = get_merge_method("periodic").apply(_left_state(), _right_state(), _context(), params)
    assert result.raw_field[0] == pytest.approx(_left_state().raw_field[0])
    assert result.raw_field[-1] == pytest.approx(_right_state().raw_field[-1])


def test_parameter_defaults_match_their_declared_contracts() -> None:
    """Every default must belong to its advertised numeric or choice domain."""
    for method in MERGE_METHODS.values():
        for parameter in method.parameter_definitions():
            if parameter.kind == "choice":
                assert parameter.default in parameter.options
                continue
            assert parameter.minimum is None or parameter.default >= parameter.minimum
            assert parameter.maximum is None or parameter.default <= parameter.maximum


@pytest.mark.parametrize("method_key", tuple(MERGE_METHODS))
def test_hybrid_generation_routes_through_every_selected_method(method_key: str) -> None:
    """The real Hybrid field path must execute the selected registry method."""
    x_grid, y_grid, z_grid = _regular_grids()
    result = _build_sequential_merge(
        "Hybrid", _hybrid_structures(), [{"method": method_key}], "X",
        x_grid, y_grid, z_grid, x_grid, y_grid, z_grid,
        [2.0, 2.0, 2.0], np.ones(x_grid.shape, dtype=bool),
    )
    assert get_merge_method(method_key).display_name in result[4]
    for values in result[:3]:
        assert values.shape == x_grid.shape
        assert np.isfinite(values).all()


def _coordinate(count: int = 101) -> np.ndarray:
    return np.linspace(0.0, 1.0, count, dtype=np.float32)


def _context(count: int = 101) -> MergeContext:
    coordinate = _coordinate(count)
    return MergeContext("X", coordinate, coordinate, coordinate * 0.0, coordinate * 0.0, (1.0, 1.0, 1.0), 0.5, 0, 1)


def _mid_context(count: int) -> MergeContext:
    coordinate = np.full(count, 0.5, dtype=np.float32)
    return MergeContext("X", coordinate, coordinate, coordinate, coordinate, (1.0, 1.0, 1.0), 0.5, 0, 1)


def _left_state() -> MergeFieldState:
    return _signed_state(np.full(_coordinate().shape, -1.0, dtype=np.float32))


def _right_state() -> MergeFieldState:
    return _signed_state(np.full(_coordinate().shape, 1.0, dtype=np.float32))


def _signed_state(values: np.ndarray) -> MergeFieldState:
    zeros = np.zeros_like(values, dtype=np.float32)
    return MergeFieldState("Structure", "tpms", values, zeros, values)


def _signed_state_with_threshold(value: float, threshold: float) -> MergeFieldState:
    values = np.full(_coordinate().shape, value, dtype=np.float32)
    thresholds = np.full_like(values, threshold)
    return MergeFieldState("Structure", "tpms", values, thresholds, values)


def _regular_grids() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    axis = np.linspace(-1.0, 1.0, 9, dtype=np.float32)
    return np.meshgrid(axis, axis, axis, indexing="ij")


def _hybrid_structures() -> list[dict[str, object]]:
    return [
        {"name": "S1", "family": "tpms", "tpms": "Gyroid", "density": 30.0, "cell": 1.0},
        {"name": "S2", "family": "tpms", "tpms": "Diamond", "density": 35.0, "cell": 1.0},
    ]
