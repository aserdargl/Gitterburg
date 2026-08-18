"""Pure state calculations for the Multiple workspace."""

from __future__ import annotations

from copy import deepcopy

from constants import DEFAULT_TPMS_ITEM
from services.multiple_design_constants import (
    MULTIPLE_DEFAULT_CELL_MM,
    MULTIPLE_DEFAULT_COLORS,
    MULTIPLE_DEFAULT_DENSITY,
    MULTIPLE_DEFAULT_HEIGHT_MM,
    MULTIPLE_DEFAULT_LENGTH_MM,
    MULTIPLE_DEFAULT_MESH_MM,
    MULTIPLE_DEFAULT_RANDOM_SEED,
    MULTIPLE_DEFAULT_SEED_COUNT,
    MULTIPLE_DEFAULT_SMOOTHING_SIGMA,
    MULTIPLE_DEFAULT_WIDTH_MM,
    MULTIPLE_ORIGIN_MATCH_TOLERANCE,
    MULTIPLE_SAMPLE_COLOR_KEY,
    MULTIPLE_SAMPLE_FAMILY_KEY,
    MULTIPLE_SAMPLE_MESH_KEY,
    MULTIPLE_SAMPLE_NAME_KEY,
    MULTIPLE_SAMPLE_OPERATION_CHAIN_KEY,
    MULTIPLE_SAMPLE_ORIGIN_AUTO,
    MULTIPLE_SAMPLE_ORIGIN_MANUAL,
    MULTIPLE_SAMPLE_ORIGIN_MODE_KEY,
    MULTIPLE_SAMPLE_ORIGIN_X_KEY,
    MULTIPLE_SAMPLE_ORIGIN_Y_KEY,
    MULTIPLE_SAMPLE_ORIGIN_Z_KEY,
    MULTIPLE_SAMPLE_STRUCTURE_KEY,
    MULTIPLE_SAMPLE_VARIANT_KEY,
    MULTIPLE_SAMPLE_VARIANT_NORMAL,
    MULTIPLE_FAMILY_TPMS,
)


def default_color(index: int) -> str:
    """Return the deterministic default color for a sample index."""
    return MULTIPLE_DEFAULT_COLORS[index % len(MULTIPLE_DEFAULT_COLORS)]


def grid_position(index: int, grid_x: int, grid_y: int) -> tuple[int, int, int]:
    """Return the column, row, and layer for a sample index."""
    columns = max(int(grid_x), 1)
    rows = max(int(grid_y), 1)
    return index % columns, (index // columns) % rows, index // (columns * rows)


def origin_cell(samples: list[dict], spacing: float) -> tuple[float, float, float]:
    """Return the cell dimensions needed to separate all samples."""
    return (
        _largest_dimension(samples, "length", MULTIPLE_DEFAULT_LENGTH_MM) + spacing,
        _largest_dimension(samples, "width", MULTIPLE_DEFAULT_WIDTH_MM) + spacing,
        _largest_dimension(samples, "height", MULTIPLE_DEFAULT_HEIGHT_MM) + spacing,
    )


def default_origin(
    index: int,
    grid_x: int,
    grid_y: int,
    samples: list[dict],
    spacing: float,
) -> dict[str, float]:
    """Return the automatic origin for a sample in the current grid."""
    column, row, layer = grid_position(index, grid_x, grid_y)
    cell_x, cell_y, cell_z = origin_cell(samples, spacing)
    return {
        MULTIPLE_SAMPLE_ORIGIN_X_KEY: column * cell_x,
        MULTIPLE_SAMPLE_ORIGIN_Y_KEY: row * cell_y,
        MULTIPLE_SAMPLE_ORIGIN_Z_KEY: layer * cell_z,
    }


def default_sample(index: int, origin: dict[str, float]) -> dict:
    """Build the default persisted state for a Multiple sample."""
    sample = _default_identity(index)
    sample.update(_default_geometry(index))
    sample.update(origin)
    return sample


def _default_identity(index: int) -> dict:
    return {
        MULTIPLE_SAMPLE_NAME_KEY: f"S{index + 1}",
        MULTIPLE_SAMPLE_FAMILY_KEY: MULTIPLE_FAMILY_TPMS,
        MULTIPLE_SAMPLE_STRUCTURE_KEY: DEFAULT_TPMS_ITEM,
        MULTIPLE_SAMPLE_VARIANT_KEY: MULTIPLE_SAMPLE_VARIANT_NORMAL,
        MULTIPLE_SAMPLE_OPERATION_CHAIN_KEY: [],
        MULTIPLE_SAMPLE_COLOR_KEY: default_color(index),
        MULTIPLE_SAMPLE_ORIGIN_MODE_KEY: MULTIPLE_SAMPLE_ORIGIN_AUTO,
    }


def _default_geometry(index: int) -> dict:
    return {
        "density": MULTIPLE_DEFAULT_DENSITY,
        "cell": MULTIPLE_DEFAULT_CELL_MM,
        "length": MULTIPLE_DEFAULT_LENGTH_MM,
        "width": MULTIPLE_DEFAULT_WIDTH_MM,
        "height": MULTIPLE_DEFAULT_HEIGHT_MM,
        MULTIPLE_SAMPLE_MESH_KEY: MULTIPLE_DEFAULT_MESH_MM,
        "seed_count": MULTIPLE_DEFAULT_SEED_COUNT,
        "random_seed": MULTIPLE_DEFAULT_RANDOM_SEED + index,
        "smoothing_sigma": MULTIPLE_DEFAULT_SMOOTHING_SIGMA,
    }


def sample_template(samples: list[dict], selected_index: int, index: int, default: dict) -> dict:
    """Copy the selected sample or return the default sample state."""
    source_index = max(0, min(int(selected_index), len(samples) - 1))
    if samples and isinstance(samples[source_index], dict):
        return deepcopy(samples[source_index])
    return default


def inferred_origin_mode(sample: dict, expected: dict[str, float]) -> str:
    """Classify legacy origin values as automatic or manual."""
    for key, expected_value in expected.items():
        if abs(_sample_float(sample, key, expected_value) - expected_value) > MULTIPLE_ORIGIN_MATCH_TOLERANCE:
            return MULTIPLE_SAMPLE_ORIGIN_MANUAL
    return MULTIPLE_SAMPLE_ORIGIN_AUTO


def _largest_dimension(samples: list[dict], key: str, default: float) -> float:
    return max((_sample_float(sample, key, default) for sample in samples), default=default)


def _sample_float(sample: dict, key: str, default: float) -> float:
    return float(sample.get(key, default) or default)
