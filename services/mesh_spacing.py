from __future__ import annotations

from constants import MESH_SPACING_MAX_MM, MESH_SPACING_MIN_MM

MESH_SPACING_UNITS = ("mm", "um", "nm", "cm", "m", "in")
MESH_SPACING_UNIT_TO_MM = {
    "mm": 1.0,
    "um": 0.001,
    "nm": 0.000001,
    "cm": 10.0,
    "m": 1000.0,
    "in": 25.4,
}


def normalized_mesh_spacing(value: object, unit: str = "mm") -> float:
    """Return a mesh spacing in millimeters, migrating old point-density values."""
    numeric = _float_value(value)
    if _unit_key(unit) == "mm" and numeric > MESH_SPACING_MAX_MM:
        numeric = 1.0 / numeric
    return _clamped_mm(numeric * _unit_factor(unit))


def mesh_spacing_text(value: object, unit: str = "mm") -> str:
    """Return compact text for a mesh spacing control."""
    return f"{mesh_spacing_from_mm(normalized_mesh_spacing(value, unit), unit):.4g}"


def mesh_spacing_from_mm(value_mm: object, unit: str = "mm") -> float:
    """Convert a millimeter mesh spacing into the selected display unit."""
    return _clamped_mm(_float_value(value_mm)) / _unit_factor(unit)


def mesh_spacing_unit_range(unit: str = "mm") -> tuple[float, float]:
    """Return the valid display range for the selected mesh spacing unit."""
    factor = _unit_factor(unit)
    return MESH_SPACING_MIN_MM / factor, MESH_SPACING_MAX_MM / factor


def mesh_spacing_unit_items() -> tuple[str, ...]:
    """Return supported mesh spacing unit labels."""
    return MESH_SPACING_UNITS


def _float_value(value: object) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return MESH_SPACING_MIN_MM


def _clamped_mm(value: float) -> float:
    return max(MESH_SPACING_MIN_MM, min(MESH_SPACING_MAX_MM, value))


def _unit_factor(unit: str) -> float:
    return MESH_SPACING_UNIT_TO_MM.get(_unit_key(unit), 1.0)


def _unit_key(unit: str) -> str:
    return str(unit or "mm").strip()
