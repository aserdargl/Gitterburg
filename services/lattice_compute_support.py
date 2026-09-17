from typing import Any

from services.node_sphere_field import node_spheres_enabled
from services.negative_geometry_constants import NEGATIVE_GEOMETRY_KEY
from services.tpms_compute_constants import (
    TPMS_COMPUTE_SUPPORTED_MODES,
    TPMS_STRUCTURE_KEY,
)
from services.tpms_morphology import TPMS_PRESERVED_SHELL_KEY


def supports_accelerated_lattice(
    mode: str,
    values: dict[str, Any],
    family: str,
    structures: frozenset[str],
) -> bool:
    """Return whether a built-in lattice request can use a GPU field backend."""
    return (
        mode in TPMS_COMPUTE_SUPPORTED_MODES
        and family == "lattice"
        and not node_spheres_enabled(values)
        and values.get(TPMS_STRUCTURE_KEY) in structures
        and not values.get(NEGATIVE_GEOMETRY_KEY)
        and not values.get(TPMS_PRESERVED_SHELL_KEY)
        and not values.get("custom_enabled")
    )

