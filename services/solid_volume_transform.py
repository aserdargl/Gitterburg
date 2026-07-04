from __future__ import annotations

from typing import Any

import numpy as np

from services.model_service_shape_fields import _apply_twist_to_vertices
from services.solid_volume_constants import (
    SOLID_TRANSFORM_ATTRIBUTE,
    SOLID_TRANSFORM_COMPONENTS_KEY,
    SOLID_TRANSFORM_LENGTHS_KEY,
    SOLID_TRANSFORM_SYSTEM_KEY,
)


def apply_solid_volume_transform(mesh: Any, model: object | None) -> Any:
    """Apply the generated-mesh point transform to a tetrahedral volume mesh."""
    transform = getattr(model, SOLID_TRANSFORM_ATTRIBUTE, None)
    if not isinstance(transform, dict):
        return mesh
    transformed = mesh.copy(deep=True)
    transformed.points = _apply_twist_to_vertices(
        np.asarray(transformed.points, dtype=np.float32),
        transform[SOLID_TRANSFORM_LENGTHS_KEY],
        str(transform[SOLID_TRANSFORM_SYSTEM_KEY]),
        dict(transform[SOLID_TRANSFORM_COMPONENTS_KEY]),
    )
    return transformed

