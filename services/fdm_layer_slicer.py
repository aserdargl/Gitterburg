from __future__ import annotations

from typing import Any

import numpy as np


def slice_model_layers(vertices: np.ndarray, layer_thickness: float) -> dict[str, Any]:
    """Return FDM layer slicing metrics without modifying geometry."""
    if vertices.size == 0 or layer_thickness <= 0.0:
        return {"enabled": False, "layer_count": 0, "slice_z": []}
    z_values = np.asarray(vertices[:, 2], dtype=np.float32)
    z_min = float(np.min(z_values))
    z_max = float(np.max(z_values))
    height = max(z_max - z_min, 0.0)
    layer_count = max(1, int(np.ceil(height / float(layer_thickness))))
    slice_z = [float(z_min + (index * layer_thickness)) for index in range(layer_count)]
    return {
        "enabled": True,
        "layer_thickness": float(layer_thickness),
        "z_min": z_min,
        "z_max": z_max,
        "height": height,
        "layer_count": layer_count,
        "slice_z": slice_z,
    }

