from __future__ import annotations

from constants import (
    AUXETIC_ITEMS,
    LATTICE_ITEMS,
    LATTICE_STRUT_ITEMS,
    POROUS_ITEMS,
    RESEARCH_LATTICE_ITEMS,
    TPMS_ITEMS,
)
from core.libraries import AUXETIC_FUNCTIONS, LATTICE_FUNCTIONS, TPMS_FUNCTIONS
from services.advanced_porous_generators import ADVANCED_POROUS_MODES
from services.custom_equation_catalog import custom_equation_items_for_family
from services.research_visibility_settings import load_research_lattices_visible

_SOLID_FAMILY = "solid"
_TPMS_FAMILY = "tpms"
_LATTICE_FAMILY = "lattice"
_POROUS_FAMILY = "porous"
_AUXETIC_FAMILY = "auxetic"


def structure_items_for_family(
    family: str,
    research_visible: bool | None = None,
) -> list[str]:
    """Return structure names for a family, including saved custom equations."""
    normalized = (family or "").strip().lower()
    if normalized == _SOLID_FAMILY:
        return ["Solid"]
    if normalized == _LATTICE_FAMILY:
        return lattice_items(research_visible)
    if normalized == _POROUS_FAMILY:
        return _merged_items(POROUS_ITEMS, ADVANCED_POROUS_MODES, _POROUS_FAMILY)
    if normalized == _AUXETIC_FAMILY:
        return _merged_items(AUXETIC_ITEMS, AUXETIC_FUNCTIONS.keys(), _AUXETIC_FAMILY)
    return _merged_items(TPMS_ITEMS, TPMS_FUNCTIONS.keys(), _TPMS_FAMILY)


def lattice_items(research_visible: bool | None = None) -> list[str]:
    """Return the supported strut-based lattice names."""
    visible = load_research_lattices_visible() if research_visible is None else research_visible
    research_items = RESEARCH_LATTICE_ITEMS if visible else []
    return _merged_items(LATTICE_STRUT_ITEMS, research_items, _LATTICE_FAMILY)


def _merged_items(
    primary: list[str] | tuple[str, ...],
    secondary: object,
    family: str,
) -> list[str]:
    items = _unique_items(primary, secondary)
    return custom_equation_items_for_family(family, items)


def _unique_items(primary: object, secondary: object) -> list[str]:
    items: list[str] = []
    seen: set[str] = set()
    for group in (primary, secondary):
        _append_unique_items(items, seen, group)
    return items


def _append_unique_items(items: list[str], seen: set[str], group: object) -> None:
    for item in group:
        key = str(item).casefold()
        if key and key not in seen:
            items.append(str(item))
            seen.add(key)
