from __future__ import annotations

from constants import (
    LATTICE_STRUT_ITEMS,
    POROUS_ITEMS,
    RESEARCH_LATTICE_ITEMS,
    TPMS_ITEM_TOOLTIPS,
    TPMS_LEGACY_ALIASES,
    TPMS_ITEMS,
)
from core.libraries import TPMS_FUNCTIONS
from services.advanced_porous_generators import ADVANCED_POROUS_MODES
from services.custom_equation_catalog import custom_equation_items_for_family
from services.region_project_domain import DEFAULT_STRUCTURE_BY_FAMILY

_SOLID_FAMILY = "solid"
_TPMS_FAMILY = "tpms"
_LATTICE_FAMILY = "lattice"
_POROUS_FAMILY = "porous"


def structure_items_for_family(family: str) -> list[str]:
    """Return structure names for a family, including saved custom equations."""
    normalized = (family or "").strip().lower()
    if normalized == _SOLID_FAMILY:
        return ["Solid"]
    if normalized == _LATTICE_FAMILY:
        return lattice_items()
    if normalized == _POROUS_FAMILY:
        return _merged_items(POROUS_ITEMS, ADVANCED_POROUS_MODES, _POROUS_FAMILY)
    return _merged_items(TPMS_ITEMS, TPMS_FUNCTIONS.keys(), _TPMS_FAMILY)


def lattice_items() -> list[str]:
    """Return the supported strut-based lattice names."""
    return _merged_items(LATTICE_STRUT_ITEMS, RESEARCH_LATTICE_ITEMS, _LATTICE_FAMILY)


def default_structure_item(family: str) -> str:
    """Return the central default structure for a family."""
    normalized = (family or _TPMS_FAMILY).strip().lower()
    items = structure_items_for_family(normalized)
    preferred = DEFAULT_STRUCTURE_BY_FAMILY.get(normalized)
    return preferred if preferred in items else (items[0] if items else "")


def canonical_structure_item(name: str) -> str:
    """Return the current display name for a persisted structure name."""
    return TPMS_LEGACY_ALIASES.get(str(name).strip(), str(name).strip())


def structure_item_tooltip(name: str) -> str:
    """Return the expanded scientific name for an abbreviated structure item."""
    canonical = canonical_structure_item(name)
    return TPMS_ITEM_TOOLTIPS.get(canonical, "")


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
