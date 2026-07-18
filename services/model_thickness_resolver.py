from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy.ndimage import gaussian_filter

from services.model_service_constants import (
    FIELD_THICKNESS_KEY,
    LATTICE_FAMILY_KEY,
    TPMS_FAMILY,
    THICKNESS_CONTROL_MODE,
    THICKNESS_CONTROL_MODE_KEY,
)
from services.multiple_design_constants import MULTIPLE_CHAIN_GRADIENT_THICKNESS_KEY
from services.model_threshold_description import density_threshold_description


GradientCoordinates = Callable[[str, np.ndarray, np.ndarray, np.ndarray, list[float]], dict[str, tuple[str, np.ndarray]]]
PhysicalThickness = Callable[[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, float], float]
SandwichField = Callable[[np.ndarray, np.ndarray, np.ndarray, list[float], str, Any, float, str], np.ndarray]
SandwichDensity = Callable[[str, dict[str, Any]], float]
BoundarySides = Callable[[dict[str, Any], str], dict[str, bool]]
ThresholdForDensity = Callable[[float], float]


@dataclass(frozen=True)
class ThicknessInput:
    """Inputs needed to resolve generated model thickness."""

    mode: str
    values: dict[str, Any]
    field_values: np.ndarray
    existing_thickness_field: np.ndarray | float | None
    visualization_field: np.ndarray | float | None
    visualization_label: str
    description: str | None
    mask: np.ndarray
    real_x: np.ndarray
    real_y: np.ndarray
    real_z: np.ndarray
    object_real_z: np.ndarray
    eval_real_x: np.ndarray
    eval_real_y: np.ndarray
    eval_real_z: np.ndarray
    lengths: list[float]
    boundary_type: str
    radius_value: Any
    imported_geometry: Any
    sandwich_enabled: bool
    sandwich_thickness: float


@dataclass(frozen=True)
class ThicknessDependencies:
    """Dependency functions used by thickness resolution."""

    threshold_for_density: ThresholdForDensity
    gradient_coordinates: GradientCoordinates
    physical_thickness_threshold: PhysicalThickness
    outward_sandwich_signed_field: SandwichField
    sandwich_panel_density_pct: SandwichDensity
    normalized_boundary_layer_sides: BoundarySides


@dataclass(frozen=True)
class ThicknessResult:
    """Resolved thickness data and display metadata."""

    thickness_field: np.ndarray | float
    visualization_field: np.ndarray | float | None
    visualization_label: str
    description: str
    sandwich_panel_visual_scalar: float | None = None


def resolve_model_thickness(input_data: ThicknessInput, dependencies: ThicknessDependencies) -> ThicknessResult:
    """Resolve thickness field, visualization field, and description."""
    thickness_field, description, sandwich_scalar = _base_thickness(input_data, dependencies)
    visualization_field = _visualization_field(input_data, thickness_field)
    description = _append_description_details(input_data, description, dependencies)
    return ThicknessResult(thickness_field, visualization_field, input_data.visualization_label, description, sandwich_scalar)


def _base_thickness(input_data: ThicknessInput, dependencies: ThicknessDependencies) -> tuple[np.ndarray | float, str, float | None]:
    if input_data.mode == "Gradient" and input_data.values.get("gradient_mode") == "cell_pitch":
        return _cell_pitch_thickness(input_data, dependencies)
    if input_data.mode == "Gradient":
        return _gradient_thickness(input_data, dependencies)
    if input_data.values.get(MULTIPLE_CHAIN_GRADIENT_THICKNESS_KEY):
        return _gradient_thickness(input_data, dependencies)
    if input_data.mode == "Hybrid" or input_data.mode in {"Fusion", "Fusion Studio"} or input_data.existing_thickness_field is not None:
        return _existing_thickness(input_data)
    if input_data.mode in {"Voronoi Cell", "Advanced Voronoi", "Stochastic Foam"}:
        density = float(input_data.values["density"])
        return dependencies.threshold_for_density(density), f"rho={density:.1f}%", None
    return _thickness_for_values(input_data, dependencies, input_data.values)


def _cell_pitch_thickness(input_data: ThicknessInput, dependencies: ThicknessDependencies) -> tuple[float, str, None]:
    threshold = dependencies.threshold_for_density(input_data.values["cp_density"])
    axes = [key.upper() for key in ["x", "y", "z"] if input_data.values.get(f"grad_{key}")]
    desc = ", ".join(f"{key}[{input_data.values[f'{key.lower()}_start']:.0f}->{input_data.values[f'{key.lower()}_end']:.0f} cells]" for key in axes)
    return threshold, f"rho={input_data.values['cp_density']:.1f}% | {desc}", None


def _gradient_thickness(input_data: ThicknessInput, dependencies: ThicknessDependencies) -> tuple[np.ndarray, str, float | None]:
    coord_map = _gradient_coord_map(input_data, dependencies)
    axes = _gradient_axes(input_data, coord_map)
    if not axes:
        return np.full_like(input_data.field_values, dependencies.threshold_for_density(30.0), dtype=float), "Gradient (no axes)", None
    thickness_field, description = _average_gradient_axes(input_data, dependencies, axes)
    description = _append_helical_description(input_data, description)
    return _apply_sandwich_panel(input_data, dependencies, thickness_field, description)


def _gradient_coord_map(input_data: ThicknessInput, dependencies: ThicknessDependencies) -> dict[str, tuple[str, np.ndarray]]:
    coord_map = dependencies.gradient_coordinates(input_data.values.get("gradient_coord_system", "cartesian"), input_data.real_x, input_data.real_y, input_data.object_real_z, input_data.lengths)
    if not bool(input_data.values.get("gradient_helical_enabled", False)):
        return coord_map
    turns = max(float(input_data.values.get("gradient_helical_turns", 1.0)), 1e-6)
    cx = float(input_data.lengths[0]) / 2.0
    cy = float(input_data.lengths[1]) / 2.0
    z_norm = np.clip(input_data.object_real_z, 0.0, float(input_data.lengths[2])) / max(float(input_data.lengths[2]), 1e-9)
    azimuth = np.arctan2(input_data.real_y - cy, input_data.real_x - cx)
    expected = z_norm * turns * 2.0 * np.pi
    diff = np.arctan2(np.sin(azimuth - (expected % (2.0 * np.pi) - np.pi)), np.cos(azimuth - (expected % (2.0 * np.pi) - np.pi)))
    coord_map["z"] = ("Helical", (expected + diff) / (turns * 2.0 * np.pi))
    return coord_map


def _gradient_axes(input_data: ThicknessInput, coord_map: dict[str, tuple[str, np.ndarray]]) -> list[tuple[str, np.ndarray, float, float]]:
    helical_enabled = bool(input_data.values.get("gradient_helical_enabled", False))
    axes = []
    for axis_key in ["x", "y", "z"]:
        if input_data.values.get(f"grad_{axis_key}") or (helical_enabled and axis_key == "z"):
            label, coord = coord_map[axis_key]
            axes.append((label, coord, input_data.values.get(f"{axis_key}_start", 20.0), input_data.values.get(f"{axis_key}_end", 80.0)))
    return axes


def _average_gradient_axes(input_data: ThicknessInput, dependencies: ThicknessDependencies, axes: list[tuple[str, np.ndarray, float, float]]) -> tuple[np.ndarray, str]:
    t_field = np.zeros_like(input_data.field_values, dtype=float)
    desc_parts = []
    for label, coord, d_start, d_end in axes:
        norm = _normalized_coordinate(coord)
        if _should_soften_helical(input_data, label):
            norm = _softened_coordinate(norm, input_data)
        t_field += dependencies.threshold_for_density(d_start) + (dependencies.threshold_for_density(d_end) - dependencies.threshold_for_density(d_start)) * norm
        desc_parts.append(f"{label}[{d_start:.1f}%-> {d_end:.1f}%]".replace("-> ", "->"))
    return t_field / len(axes), ", ".join(desc_parts)


def _normalized_coordinate(coord: np.ndarray) -> np.ndarray:
    cmin = float(np.min(coord))
    cmax = float(np.max(coord))
    return (coord - cmin) / max(cmax - cmin, 1e-9)


def _should_soften_helical(input_data: ThicknessInput, label: str) -> bool:
    return bool(input_data.values.get("gradient_helical_enabled", False)) and bool(input_data.values.get("gradient_helical_soft", False)) and label == "Helical"


def _softened_coordinate(norm: np.ndarray, input_data: ThicknessInput) -> np.ndarray:
    softness = max(float(input_data.values.get("gradient_helical_softness", 1.1)), 0.1)
    softened = gaussian_filter(norm.astype(np.float32, copy=False), sigma=softness, mode="nearest")
    return _normalized_coordinate(softened)


def _append_helical_description(input_data: ThicknessInput, description: str) -> str:
    if not bool(input_data.values.get("gradient_helical_enabled", False)):
        return description
    turns = max(float(input_data.values.get("gradient_helical_turns", 1.0)), 1e-6)
    description = f"{description} | Helical turns={turns:.1f}"
    if bool(input_data.values.get("gradient_helical_soft", False)):
        description = f"{description} | Soft={max(float(input_data.values.get('gradient_helical_softness', 1.1)), 0.1):.2f}"
    return description


def _apply_sandwich_panel(input_data: ThicknessInput, dependencies: ThicknessDependencies, thickness_field: np.ndarray, description: str) -> tuple[np.ndarray, str, float | None]:
    if not input_data.sandwich_enabled:
        return thickness_field, description, None
    boundary_type = _effective_boundary_type(input_data)
    from services.sandwich_axis import normalized_sandwich_axis

    axis = normalized_sandwich_axis(input_data.values)
    panel_mask = dependencies.outward_sandwich_signed_field(input_data.real_x, input_data.real_y, input_data.real_z, input_data.lengths, boundary_type, input_data.radius_value, input_data.sandwich_thickness, axis) < 0.0
    panel_threshold = dependencies.threshold_for_density(dependencies.sandwich_panel_density_pct(input_data.mode, input_data.values))
    return np.where(panel_mask, panel_threshold, thickness_field), description, float(panel_threshold)


def _existing_thickness(input_data: ThicknessInput) -> tuple[np.ndarray | float, str, None]:
    return input_data.existing_thickness_field if input_data.existing_thickness_field is not None else 0.0, input_data.description or "", None


def _thickness_for_values(input_data: ThicknessInput, dependencies: ThicknessDependencies, values: dict[str, Any], density_key: str = "density") -> tuple[float, str, None]:
    if str(values.get(THICKNESS_CONTROL_MODE_KEY, "density")) == THICKNESS_CONTROL_MODE:
        thickness_mm = max(float(values.get(FIELD_THICKNESS_KEY, 0.0) or 0.0), 0.0)
        threshold = dependencies.physical_thickness_threshold(input_data.field_values, input_data.mask, input_data.eval_real_x, input_data.eval_real_y, input_data.eval_real_z, thickness_mm)
        return threshold, f"thickness~{thickness_mm:.3g} mm", None
    density_pct = float(values[density_key])
    threshold = dependencies.threshold_for_density(density_pct)
    family = str(values.get(LATTICE_FAMILY_KEY, TPMS_FAMILY))
    return threshold, density_threshold_description(density_pct, threshold, family), None


def _visualization_field(input_data: ThicknessInput, thickness_field: np.ndarray | float) -> np.ndarray | float | None:
    if input_data.visualization_field is not None:
        return input_data.visualization_field
    if isinstance(thickness_field, np.ndarray) and _has_variation(thickness_field):
        return thickness_field
    if _has_variation(input_data.field_values):
        return input_data.field_values.astype(np.float32, copy=False)
    return None


def _has_variation(values: np.ndarray) -> bool:
    finite = values[np.isfinite(values)]
    return bool(finite.size and float(np.max(finite) - np.min(finite)) > 1e-9)


def _append_description_details(input_data: ThicknessInput, description: str, dependencies: ThicknessDependencies) -> str:
    axis = str(input_data.values.get("sandwich_axis", "z")).upper()
    sandwich = f"Sandwich={float(input_data.values.get('sandwich_thickness', 0.0)):.3g} mm ({axis})"
    description = _append_if(input_data.values.get("sandwich_enabled"), description, sandwich)
    description = _append_if(input_data.values.get("twist_enabled"), description, "Twist")
    description = _append_if(input_data.values.get("twist_after_generated"), description, "Generated Twist")
    return _append_boundary_layers(input_data, description, dependencies)


def _append_if(condition: Any, description: str, text: str) -> str:
    return f"{description} | {text}" if condition else description


def _append_boundary_layers(input_data: ThicknessInput, description: str, dependencies: ThicknessDependencies) -> str:
    if not input_data.values.get("boundary_layers_enabled"):
        return description
    side_labels = {"xmin": "left", "xmax": "right", "ymin": "front", "ymax": "back", "zmin": "bottom", "zmax": "top", "radial": "side", "sphere": "shell"}
    sides = dependencies.normalized_boundary_layer_sides(input_data.values, _effective_boundary_type(input_data))
    selected = ", ".join(label for key, label in side_labels.items() if sides.get(key))
    return f"{description} | Boundary Layers {input_data.values.get('boundary_layer_direction', 'Outward').lower()} {float(input_data.values.get('boundary_layer_thickness', 0.0) or 0.0):.3g} mm ({selected or 'auto'})"


def _effective_boundary_type(input_data: ThicknessInput) -> str:
    return input_data.boundary_type if input_data.imported_geometry is None else "Cuboid"
