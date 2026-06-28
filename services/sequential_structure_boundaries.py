from __future__ import annotations

import numpy as np

from services.sequential_structure_constants import BOUNDARIES_KEY, BOUNDARY_POSITION_KEY


def structure_boundaries(merge_regions: list[dict], boundary_count: int) -> np.ndarray:
    """Return normalized boundaries shared by generation, rendering, and metrics."""
    if boundary_count <= 0:
        return np.asarray([], dtype=np.float32)
    regions = merge_regions or []
    explicit = [region.get(BOUNDARY_POSITION_KEY) for region in regions[:boundary_count]]
    if len(explicit) >= boundary_count and all(value is not None for value in explicit):
        return np.clip(np.asarray(explicit, dtype=np.float32), 0.0, 1.0)
    configured = np.asarray(regions[0].get(BOUNDARIES_KEY, []) if regions else [], dtype=np.float32)
    if configured.size >= boundary_count:
        return np.clip(configured[:boundary_count], 0.0, 1.0)
    return np.linspace(0.0, 1.0, boundary_count + 2, dtype=np.float32)[1:-1]
