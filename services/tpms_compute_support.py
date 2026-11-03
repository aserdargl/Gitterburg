from __future__ import annotations

from collections.abc import Container
from typing import Any

from services.negative_geometry_constants import NEGATIVE_GEOMETRY_KEY
from services.tpms_compute_constants import (
    TPMS_COMPUTE_SUPPORTED_FAMILY,
    TPMS_COMPUTE_SUPPORTED_MODES,
    TPMS_STRUCTURE_KEY,
)
from services.tpms_morphology import TPMS_PRESERVED_SHELL_KEY
from services.gradient_spatial_profile_constants import GRADIENT_PROFILE_ENABLED_KEY


def supports_accelerated_tpms(
    mode: str,
    values: dict[str, Any],
    family: str,
    supported_structures: Container[str],
) -> bool:
    """Return whether the request has the shared accelerated implementation."""
    return (
        mode in TPMS_COMPUTE_SUPPORTED_MODES
        and family == TPMS_COMPUTE_SUPPORTED_FAMILY
        and values.get(TPMS_STRUCTURE_KEY) in supported_structures
        and not values.get(NEGATIVE_GEOMETRY_KEY)
        and not values.get(TPMS_PRESERVED_SHELL_KEY)
        and not values.get(GRADIENT_PROFILE_ENABLED_KEY)
    )
