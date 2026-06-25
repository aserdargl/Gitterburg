from __future__ import annotations

from typing import Any

import numpy as np

CAD_PRESERVED_SHELL_DEFAULT_THICKNESS_MM = 0.0


def normalized_preserved_shell_thickness(value: Any) -> float:
    """Return the preserved solid CAD wall thickness in millimeters."""
    try:
        thickness = float(value)
    except (TypeError, ValueError):
        thickness = CAD_PRESERVED_SHELL_DEFAULT_THICKNESS_MM
    return max(thickness, 0.0)


def preserved_geometry_shell_field(values: dict[str, Any], boundary_field: np.ndarray) -> np.ndarray | None:
    """Build a signed field for a preserved solid shell inside an imported CAD boundary."""
    thickness = normalized_preserved_shell_thickness(values.get("cad_preserve_shell_thickness"))
    if thickness <= 0.0:
        return None
    boundary = np.asarray(boundary_field, dtype=np.float32)
    return np.maximum(boundary, -boundary - float(thickness)).astype(np.float32, copy=False)
