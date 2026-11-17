"""Regression checks for unsafe full-grid fallbacks and direct stream callers."""

from unittest.mock import patch

import pytest

from services.model_service import generate_model
from services.model_generation_context import build_model_generation_context
from services.model_generation_settings import resolve_generation_resolution
from services.model_partition_plan import build_model_partition_plan
from services.model_service_shape_fields import _boundary_layer_padding
from services.streaming_policy import validate_full_grid_fallback
from services.model_service_constants import STREAMED_GENERATION_REQUESTED_KEY


def _values():
    return dict(length=100.0, width=100.0, height=100.0, mesh=0.001,
                boundary="Cuboid", radius=0.0, cell=2.0, density=30.0,
                tpms="Gyroid", lattice_family="tpms")


def test_large_request_uses_streaming_without_block_count_limit():
    """Huge models route to bounded generation before any full-grid allocation."""
    marker = object()
    values = {**_values(), STREAMED_GENERATION_REQUESTED_KEY: True}
    with patch("services.tiled_model_generation.maybe_generate_tiled_model", return_value=marker):
        with patch("services.model_service.build_model_grid") as grid:
            assert generate_model("Normal", values) is marker
    grid.assert_not_called()


def test_unsupported_settings_do_not_allocate_unbounded_grid():
    values = {**_values(), STREAMED_GENERATION_REQUESTED_KEY: True}
    with patch("services.model_service.streaming_supported", return_value=False), \
            patch("services.tiled_model_generation.maybe_generate_tiled_model", return_value=None):
        with patch("services.model_service.build_model_grid") as grid:
            with pytest.raises(ValueError, match="unbounded full-grid fallback"):
                generate_model("Normal", values)
    grid.assert_not_called()


def test_large_request_with_toggle_off_never_selects_bounded_generation():
    values = {**_values(), STREAMED_GENERATION_REQUESTED_KEY: False}
    with patch("services.tiled_model_generation.maybe_generate_tiled_model") as tiled, \
            patch("services.model_service.generate_model_streamed") as streamed, \
            patch("services.model_service.build_model_grid") as grid:
        with pytest.raises(ValueError, match="unbounded full-grid fallback"):
            generate_model("Normal", values)
    tiled.assert_not_called()
    streamed.assert_not_called()
    grid.assert_not_called()


def test_explicit_small_budget_preserves_bounded_fallback():
    """An existing explicitly capped fallback stays available."""
    assert validate_full_grid_fallback(_values(), 0.001, 350_000, 2_000_000).is_success
    assert not validate_full_grid_fallback(_values(), 0.001, None, 2_000_000).is_success


def test_direct_partition_plan_has_no_block_count_limit():
    """Plans above the former cap remain lazy and retain requested spacing."""
    values = {**_values(), "mesh": 0.5}
    context = build_model_generation_context(values, _boundary_layer_padding)
    resolution = resolve_generation_resolution(values, None, None, False)
    plan = build_model_partition_plan(values, context, resolution, 100)
    assert len(plan.partitions) > 4096
    assert plan.partitions[-1].index == len(plan.partitions) - 1
    assert not isinstance(plan.partitions, tuple)
