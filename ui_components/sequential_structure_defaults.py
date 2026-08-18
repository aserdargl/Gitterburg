"""Shared defaults for Hybrid, Core Layers, and Fusion structure cards."""

from services.model_service_constants import HYBRID_MODE
from services.structure_family_visibility import VISIBLE_STRUCTURE_FAMILIES
from services.structure_item_catalog import default_structure_item


def sequential_structure_defaults(builder, mode: str, index: int) -> tuple[str, str]:
    """Return the default family and structure for one sequential card."""
    family = _default_family(builder, mode, index)
    return family, default_structure_item(family)


def _default_family(builder, mode: str, index: int) -> str:
    if builder._is_fusion_mode(mode):
        return VISIBLE_STRUCTURE_FAMILIES[index % len(VISIBLE_STRUCTURE_FAMILIES)]
    return builder._family_for_mode(HYBRID_MODE)

