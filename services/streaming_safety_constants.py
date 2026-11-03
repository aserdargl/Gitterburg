"""Limits and user-facing failures for bounded grid generation."""

MIN_TILE_AXIS_POINTS = 2
MIN_TILE_POINTS = MIN_TILE_AXIS_POINTS ** 3
MIN_HALO_AXIS_POINTS = MIN_TILE_AXIS_POINTS + 2
MIN_HALO_POINTS = MIN_HALO_AXIS_POINTS ** 3
FULL_GRID_FALLBACK_ERROR = (
    "This model exceeds the full-grid memory target and cannot use bounded "
    "generation with these settings. Increase mesh spacing or reduce model "
    "dimensions; an unbounded full-grid fallback was prevented."
)
PARTITION_LIMIT_ERROR = (
    "The model requires too many generation blocks. Increase mesh spacing "
    "or reduce model dimensions."
)
