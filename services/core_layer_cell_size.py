from __future__ import annotations

from typing import Any

from services.model_service_constants import CORE_LAYER_GRID_CELL_FALLBACK, CORE_LAYER_STRUCTURE_CELL_KEY


def core_layer_grid_cell_size(structures: list[dict[str, Any]]) -> float:
    """Return the Core Layers grid cell size derived from structure cells."""
    cells = [
        float(structure[CORE_LAYER_STRUCTURE_CELL_KEY])
        for structure in structures
        if structure.get(CORE_LAYER_STRUCTURE_CELL_KEY) is not None
    ]
    positive_cells = [cell for cell in cells if cell > 0.0]
    return min(positive_cells, default=CORE_LAYER_GRID_CELL_FALLBACK)

