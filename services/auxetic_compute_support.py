from typing import Any

from services.negative_geometry_constants import NEGATIVE_GEOMETRY_KEY
from services.tpms_compute_constants import TPMS_COMPUTE_SUPPORTED_MODES
from services.tpms_morphology import TPMS_PRESERVED_SHELL_KEY


AUXETIC_STRUCTURE = "Re-entrant Honeycomb"


def supports_accelerated_auxetic(
    mode: str,
    values: dict[str, Any],
    family: str,
) -> bool:
    """Return whether a built-in auxetic request can use a GPU backend."""
    return (
        mode in TPMS_COMPUTE_SUPPORTED_MODES
        and family == "auxetic"
        and values.get("tpms") == AUXETIC_STRUCTURE
        and not values.get(NEGATIVE_GEOMETRY_KEY)
        and not values.get(TPMS_PRESERVED_SHELL_KEY)
        and not values.get("custom_enabled")
    )

