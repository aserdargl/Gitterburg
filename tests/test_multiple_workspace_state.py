from services.multiple_design_constants import (
    MULTIPLE_SAMPLE_ORIGIN_AUTO,
    MULTIPLE_SAMPLE_ORIGIN_MANUAL,
    MULTIPLE_SAMPLE_ORIGIN_X_KEY,
)
from services.multiple_workspace_state import (
    default_origin,
    default_sample,
    inferred_origin_mode,
    origin_cell,
)


def test_origin_cell_uses_largest_sample_dimension() -> None:
    samples = [{"length": 10.0}, {"length": 20.0}]

    assert origin_cell(samples, 2.0) == (22.0, 7.0, 7.0)


def test_default_origin_uses_grid_coordinates() -> None:
    origin = default_origin(3, 2, 2, [], 1.0)

    assert origin[MULTIPLE_SAMPLE_ORIGIN_X_KEY] == 6.0


def test_legacy_origin_mode_preserves_manual_positions() -> None:
    expected = default_origin(0, 1, 1, [], 0.0)
    sample = default_sample(0, expected)
    sample[MULTIPLE_SAMPLE_ORIGIN_X_KEY] = 2.0

    assert inferred_origin_mode(sample, expected) == MULTIPLE_SAMPLE_ORIGIN_MANUAL
    assert inferred_origin_mode(default_sample(0, expected), expected) == MULTIPLE_SAMPLE_ORIGIN_AUTO
