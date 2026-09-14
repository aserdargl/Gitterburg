from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from constants import TRUSS_LATTICE_LABEL

from services.mesh_spacing import normalized_mesh_spacing
from services.merge_methods import merge_method_key_from_display
from services.model_service_constants import (
    CORE_LAYER_CENTER_X_KEY,
    CORE_LAYER_CENTER_Y_KEY,
    CORE_LAYER_CENTER_Z_KEY,
    DEFAULT_FIELD_THICKNESS_MM,
    CORE_LAYER_HEIGHT_KEY,
    CORE_LAYER_HEIGHT_Z_KEY,
    CORE_LAYER_LENGTH_X_KEY,
    CORE_LAYER_RANGE_FROM_KEY,
    CORE_LAYER_RANGE_TO_KEY,
    CORE_LAYER_SUBTRACT_CENTER_X_KEY,
    CORE_LAYER_SUBTRACT_CENTER_Y_KEY,
    CORE_LAYER_SUBTRACT_CENTER_Z_KEY,
    CORE_LAYER_SUBTRACT_ENABLED_KEY,
    CORE_LAYER_SUBTRACT_HEIGHT_KEY,
    CORE_LAYER_SUBTRACT_LENGTH_X_KEY,
    CORE_LAYER_SUBTRACT_VOLUME_SHAPE_KEY,
    CORE_LAYER_SUBTRACT_WIDTH_Y_KEY,
    CORE_LAYER_VOLUME_SHAPE_KEY,
    CORE_LAYER_VOLUME_BOX,
    CORE_LAYER_WIDTH_Y_KEY,
    DENSITY_CONTROL_MODE,
    FIELD_THICKNESS_KEY,
    THICKNESS_CONTROL_MODE,
    THICKNESS_CONTROL_MODE_KEY,
)
from services.lattice_variant_constants import LATTICE_VARIANT_KEY
from services.structure_equation_choice import is_equation_structure


DEFAULT_STRUCTURE_DENSITY = 30.0
DEFAULT_STRUCTURE_CELL = 1.0
DEFAULT_STRUCTURE_THICKNESS = DEFAULT_FIELD_THICKNESS_MM
DEFAULT_INTERPHASE_CELL = 1.0
DEFAULT_INTERPHASE_DENSITY = 30.0
DEFAULT_INTERPHASE_FAMILY = "solid"
DEFAULT_INTERPHASE_STRUCTURE = "Solid"
STRUCTURE_DENSITY_MODE = DENSITY_CONTROL_MODE
STRUCTURE_THICKNESS_MODE = THICKNESS_CONTROL_MODE
STRUCTURE_DENSITY_PROPERTY = "density_value"


def collect_cuboid_base_values(mode: str, value_reader: Callable[[str], Any]) -> dict[str, Any]:
    """Collect common cuboid-only mode dimensions."""
    values = collect_dimension_values(mode, value_reader)
    values.update({"boundary": "Cuboid", "radius": 0.0})
    return values


def collect_boundary_base_values(
    mode: str,
    value_reader: Callable[[str], Any],
    inputs: dict[str, Any],
) -> dict[str, Any]:
    """Collect common mode dimensions and boundary controls."""
    values = collect_dimension_values(mode, value_reader)
    values.update({
        "boundary": inputs[f"{mode}_bound"].currentText(),
        "radius": value_reader(f"{mode}_radius"),
    })
    return values


def collect_core_layer_boundary_base_values(
    mode: str,
    value_reader: Callable[[str], Any],
    inputs: dict[str, Any],
) -> dict[str, Any]:
    """Collect Core Layers dimensions with the global Z height input."""
    values = _collect_core_layer_dimensions(mode, value_reader)
    values.update({
        "boundary": inputs[f"{mode}_bound"].currentText(),
        "radius": value_reader(f"{mode}_radius"),
    })
    return values


def _collect_core_layer_dimensions(mode: str, value_reader: Callable[[str], Any]) -> dict[str, Any]:
    return {
        "length": value_reader(f"{mode}_lx"),
        "width": value_reader(f"{mode}_ly"),
        "height": 1.0,
        "mesh": normalized_mesh_spacing(value_reader(f"{mode}_mesh")),
    }


def collect_density_boundary_base_values(
    mode: str,
    value_reader: Callable[[str], Any],
    inputs: dict[str, Any],
) -> dict[str, Any]:
    """Collect common boundary controls with the standard density field."""
    values = collect_boundary_base_values(mode, value_reader, inputs)
    values["density"] = value_reader(f"{mode}_dens")
    return values


def collect_dimension_values(mode: str, value_reader: Callable[[str], Any]) -> dict[str, Any]:
    """Collect common length, width, height, and mesh controls."""
    return {
        "length": value_reader(f"{mode}_lx"),
        "width": value_reader(f"{mode}_ly"),
        "height": value_reader(f"{mode}_lz"),
        "mesh": normalized_mesh_spacing(value_reader(f"{mode}_mesh")),
    }


def collect_structure_values(
    structure_widgets: Iterable[dict[str, Any]],
    family_resolver: Callable[[dict[str, Any]], str],
    color_resolver: Callable[[dict[str, Any], int], str],
    density_reader: Callable[[dict[str, Any]], float],
) -> list[dict[str, Any]]:
    """Collect sequential structure widget values into generation dictionaries."""
    structures: list[dict[str, Any]] = []
    for region in structure_widgets:
        structures.append(_structure_value(region, family_resolver, color_resolver, density_reader, len(structures)))
    return structures


def collect_merge_region_values(
    merge_widgets: Iterable[dict[str, Any]],
    parameter_reader: Callable[[Any], Any],
) -> list[dict[str, Any]]:
    """Collect merge widget values into generation dictionaries."""
    merge_regions: list[dict[str, Any]] = []
    for merge in merge_widgets:
        merge_regions.append(_merge_region_value(merge, parameter_reader))
    return merge_regions


def normalize_family_text(family_text: str) -> str:
    """Normalize displayed structure family text to a generation family key."""
    normalized = str(family_text).strip().lower()
    if normalized == TRUSS_LATTICE_LABEL.lower():
        return "lattice"
    if normalized == "porous":
        return normalized
    return "tpms"


def family_from_main_tab(main_tab: str) -> str:
    """Resolve the default generation family from the active main tab."""
    if main_tab == "lattice":
        return "lattice"
    return "tpms"


def safe_float_text(text: str, default: float) -> float:
    """Return a float from text, or a default when conversion fails."""
    try:
        return float(text or default)
    except ValueError:
        return default


def structure_density_value(region: dict[str, Any], default: float = DEFAULT_STRUCTURE_DENSITY) -> float:
    """Return the density value stored for a sequential structure widget."""
    control = region.get("density")
    mode = structure_thickness_control_mode(region)
    if mode == STRUCTURE_THICKNESS_MODE:
        return _property_float(control, STRUCTURE_DENSITY_PROPERTY, default)
    return _control_float(control, default)


def structure_cell_value(region: dict[str, Any], default: float = DEFAULT_STRUCTURE_CELL) -> float:
    """Return the per-structure cell size when the card exposes one."""
    return _control_float(region.get("cell"), default)


def structure_field_thickness(region: dict[str, Any], default: float = DEFAULT_STRUCTURE_THICKNESS) -> float:
    """Return the physical thickness stored for a sequential structure."""
    control = region.get("density")
    if structure_thickness_control_mode(region) == STRUCTURE_THICKNESS_MODE:
        return _control_float(control, default)
    return _property_float(control, FIELD_THICKNESS_KEY, default)


def structure_thickness_control_mode(region: dict[str, Any]) -> str:
    """Return density or thickness mode for a sequential structure widget."""
    toggle = region.get("density_mode")
    checked = True if toggle is None or not hasattr(toggle, "isChecked") else bool(toggle.isChecked())
    return STRUCTURE_DENSITY_MODE if checked else STRUCTURE_THICKNESS_MODE


def _structure_value(
    region: dict[str, Any],
    family_resolver: Callable[[dict[str, Any]], str],
    color_resolver: Callable[[dict[str, Any], int], str],
    density_reader: Callable[[dict[str, Any]], float],
    index: int,
) -> dict[str, Any]:
    tpms_value = region["tpms"].currentData() or region["tpms"].currentText()
    value = {
        "name": region["name"].text().strip() or tpms_value,
        "family": family_resolver(region),
        "tpms": tpms_value,
        "density": density_reader(region),
        "custom_enabled": is_equation_structure(tpms_value),
        "custom_equation": region["eq"].toPlainText().strip(),
        "color": color_resolver(region, index),
    }
    _add_optional_structure_parameters(value, region)
    _add_optional_core_layer_volume(value, region)
    _add_optional_core_layer_range(value, region)
    return value


def _add_optional_structure_parameters(value: dict[str, Any], region: dict[str, Any]) -> None:
    if region.get(LATTICE_VARIANT_KEY) is not None:
        value[LATTICE_VARIANT_KEY] = region[LATTICE_VARIANT_KEY].currentText()
    if region.get("cell") is not None:
        value["cell"] = structure_cell_value(region)
    if region.get("density_mode") is not None:
        value[THICKNESS_CONTROL_MODE_KEY] = structure_thickness_control_mode(region)
        value[FIELD_THICKNESS_KEY] = structure_field_thickness(region)


def _add_optional_core_layer_range(value: dict[str, Any], region: dict[str, Any]) -> None:
    if region.get(CORE_LAYER_RANGE_FROM_KEY) is None or region.get(CORE_LAYER_RANGE_TO_KEY) is None:
        return
    value[CORE_LAYER_RANGE_FROM_KEY] = _optional_control_value(region, CORE_LAYER_RANGE_FROM_KEY)
    value[CORE_LAYER_RANGE_TO_KEY] = _optional_control_value(region, CORE_LAYER_RANGE_TO_KEY)
    if region.get(CORE_LAYER_HEIGHT_Z_KEY) is not None:
        value[CORE_LAYER_HEIGHT_Z_KEY] = _optional_control_value(region, CORE_LAYER_HEIGHT_Z_KEY)


def _add_optional_core_layer_volume(value: dict[str, Any], region: dict[str, Any]) -> None:
    if _has_fusion_size_controls(region):
        _add_fusion_size_volume(value, region)
        return
    if region.get(CORE_LAYER_CENTER_X_KEY) is None:
        return
    value[CORE_LAYER_VOLUME_SHAPE_KEY] = _optional_control_text(region, CORE_LAYER_VOLUME_SHAPE_KEY)
    value[CORE_LAYER_SUBTRACT_VOLUME_SHAPE_KEY] = _optional_control_text(region, CORE_LAYER_SUBTRACT_VOLUME_SHAPE_KEY)
    for key in _core_layer_volume_keys():
        value[key] = _optional_control_value(region, key)
    control = region.get(CORE_LAYER_SUBTRACT_ENABLED_KEY)
    value[CORE_LAYER_SUBTRACT_ENABLED_KEY] = bool(control.isChecked()) if control is not None else False


def _has_fusion_size_controls(region: dict[str, Any]) -> bool:
    keys = (CORE_LAYER_LENGTH_X_KEY, CORE_LAYER_WIDTH_Y_KEY, CORE_LAYER_HEIGHT_KEY)
    return region.get(CORE_LAYER_CENTER_X_KEY) is None and all(region.get(key) is not None for key in keys)


def _add_fusion_size_volume(value: dict[str, Any], region: dict[str, Any]) -> None:
    value[CORE_LAYER_VOLUME_SHAPE_KEY] = CORE_LAYER_VOLUME_BOX
    for key in (CORE_LAYER_LENGTH_X_KEY, CORE_LAYER_WIDTH_Y_KEY, CORE_LAYER_HEIGHT_KEY):
        value[key] = _optional_control_value(region, key)
    for key in (CORE_LAYER_CENTER_X_KEY, CORE_LAYER_CENTER_Y_KEY, CORE_LAYER_CENTER_Z_KEY):
        value[key] = 0.0
    value[CORE_LAYER_SUBTRACT_ENABLED_KEY] = False


def _core_layer_volume_keys() -> tuple[str, ...]:
    return (
        CORE_LAYER_CENTER_X_KEY, CORE_LAYER_CENTER_Y_KEY, CORE_LAYER_CENTER_Z_KEY,
        CORE_LAYER_LENGTH_X_KEY, CORE_LAYER_WIDTH_Y_KEY, CORE_LAYER_HEIGHT_KEY,
        CORE_LAYER_SUBTRACT_CENTER_X_KEY, CORE_LAYER_SUBTRACT_CENTER_Y_KEY,
        CORE_LAYER_SUBTRACT_CENTER_Z_KEY, CORE_LAYER_SUBTRACT_LENGTH_X_KEY,
        CORE_LAYER_SUBTRACT_WIDTH_Y_KEY, CORE_LAYER_SUBTRACT_HEIGHT_KEY,
    )


def _optional_control_value(region: dict[str, Any], key: str) -> float:
    control = region.get(key)
    return float(control.value()) if control is not None and hasattr(control, "value") else 0.0


def _optional_control_text(region: dict[str, Any], key: str) -> str:
    control = region.get(key)
    return str(control.currentText()) if control is not None and hasattr(control, "currentText") else ""


def _control_float(control: Any, default: float) -> float:
    try:
        return float(control.text() or default)
    except (AttributeError, TypeError, ValueError):
        return default


def _property_float(control: Any, key: str, default: float) -> float:
    try:
        return float(control.property(key) or default)
    except (AttributeError, TypeError, ValueError):
        return default


def _merge_region_value(merge: dict[str, Any], parameter_reader: Callable[[Any], Any]) -> dict[str, Any]:
    method_display = merge["method"].currentData() or merge["method"].currentText()
    value = {
        "method": merge_method_key_from_display(str(method_display)),
        "interphase_enabled": _optional_checked_value(merge, "interphase_enabled", False),
        "interphase_thickness": _optional_spin_value(merge, "interphase_thickness", 0.0),
        "interphase_family": _optional_combo_text(merge, "interphase_family", DEFAULT_INTERPHASE_FAMILY).lower(),
        "interphase_structure": _optional_combo_data_or_text(merge, "interphase_structure", DEFAULT_INTERPHASE_STRUCTURE),
        "interphase_cell": _optional_line_float(merge, "interphase_cell", DEFAULT_INTERPHASE_CELL),
        "interphase_density": _optional_line_float(merge, "interphase_density", DEFAULT_INTERPHASE_DENSITY),
        "parameters": _merge_parameter_values(merge, parameter_reader),
    }
    boundary = _optional_spin_float(merge, "boundary_position")
    if boundary is not None:
        value["boundary_position"] = boundary
    return value


def _merge_parameter_values(merge: dict[str, Any], parameter_reader: Callable[[Any], Any]) -> dict[str, Any]:
    return {key: parameter_reader(control) for key, control in merge.get("param_widgets", {}).items()}


def _optional_spin_value(merge: dict[str, Any], key: str, default: float) -> float:
    control = merge.get(key)
    return float(control.value()) if control is not None else default


def _optional_spin_float(merge: dict[str, Any], key: str) -> float | None:
    control = merge.get(key)
    return float(control.value()) if control is not None else None


def _optional_checked_value(merge: dict[str, Any], key: str, default: bool) -> bool:
    control = merge.get(key)
    return bool(control.isChecked()) if control is not None else default


def _optional_combo_text(merge: dict[str, Any], key: str, default: str) -> str:
    control = merge.get(key)
    return str(control.currentText()).strip() if control is not None else default


def _optional_combo_data_or_text(merge: dict[str, Any], key: str, default: str) -> Any:
    control = merge.get(key)
    return control.currentData() or control.currentText() if control is not None else default


def _optional_line_float(merge: dict[str, Any], key: str, default: float) -> float:
    control = merge.get(key)
    return _control_float(control, default) if control is not None else default
