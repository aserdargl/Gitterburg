from __future__ import annotations

from typing import Any

from services.model_service_constants import FIELD_THICKNESS_KEY
from ui_components.mode_value_collectors import STRUCTURE_DENSITY_PROPERTY


def initialize_density_thickness_memory(
    control: Any,
    density_value: object,
    thickness_value: object,
) -> None:
    """Store separate first-use values for density and thickness modes."""
    control.setProperty(STRUCTURE_DENSITY_PROPERTY, _display_text(density_value))
    control.setProperty(FIELD_THICKNESS_KEY, _display_text(thickness_value))


def density_thickness_memory_text(control: Any, is_density: bool) -> str:
    """Return the remembered text for the active density/thickness mode."""
    value = control.property(density_thickness_memory_key(is_density))
    return str(value or "")


def remember_density_thickness_text(control: Any, is_density: bool, text: str) -> None:
    """Remember user-entered text for the active density/thickness mode."""
    control.setProperty(density_thickness_memory_key(is_density), str(text or "").strip())


def density_thickness_memory_key(is_density: bool) -> str:
    """Return the property key used for density or thickness memory."""
    return STRUCTURE_DENSITY_PROPERTY if is_density else FIELD_THICKNESS_KEY


def _display_text(value: object) -> str:
    return str(value if value is not None else "")

