"""Regression checks for unsafe full-grid fallbacks and direct stream callers."""

from unittest.mock import patch

import pytest

from services.model_service import generate_model
from services.model_generation_context import build_model_generation_context
from services.model_generation_settings import resolve_generation_resolution
from services.model_partition_plan import build_model_partition_plan
from services.model_service_shape_fields import _boundary_layer_padding
from services.streaming_policy import validate_full_grid_fallback


def _values():
    return dict(length=100.0, width=100.0, height=100.0, mesh=0.001,
                boundary="Cuboid", radius=0.0, cell=2.0, density=30.0,
                tpms="Gyroid", lattice_family="tpms")


@pytest.mark.parametrize("blocked", [False, True])
def test_large_request_never_falls_back_to_full_grid(blocked):
    """Both unsupported settings and excessive block counts must fail safely."""
    values = _values()
    if blocked:
        values["mesh"] = 0.05
    with patch("services.model_service.streaming_supported", return_value=not blocked):
        with patch("services.model_service.build_model_grid") as grid:
            with pytest.raises(ValueError, match="unbounded full-grid fallback"):
                generate_model("Normal", values)
    grid.assert_not_called()


def test_explicit_small_budget_preserves_bounded_fallback():
    """An existing explicitly capped fallback stays available."""
    assert validate_full_grid_fallback(_values(), 0.001, 350_000, 2_000_000).is_success
    assert not validate_full_grid_fallback(_values(), 0.001, None, 2_000_000).is_success


def test_direct_partition_plan_rejects_excess_before_axis_allocation():
    """Direct streamed/export entrypoints share the partition-count guard."""
    values = {**_values(), "mesh": 0.5}
    context = build_model_generation_context(values, _boundary_layer_padding)
    resolution = resolve_generation_resolution(values, None, None, False)
    with patch("services.model_partition_plan.uniform_axes_mm") as axes:
        with pytest.raises(ValueError, match="too many generation blocks"):
            build_model_partition_plan(values, context, resolution, 100)
    axes.assert_not_called()
