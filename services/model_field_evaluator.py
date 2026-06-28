from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np

from constants import GPU_FIELD_BACKEND_CPU
from core.auxetic_reentrant import reentrant_honeycomb_field
from core.libraries import evaluate_custom_equation, parse_custom_parameters
from core.porous import stochastic_foam_field, voronoi_distance_field
from services.custom_equation_evaluator import evaluate_saved_custom_equation
from services.gpu_field_backend import evaluate_lattice_field_on_gpu
from services.model_service_constants import FUSION_SEQUENTIAL_MODES
from services.model_service_fields import (
    _build_porous_custom_globals,
    _build_sequential_merge,
    _evaluate_family_field,
    _evaluate_porous_field,
    _evaluate_structure_field,
)
from services.rbf_equation_field import evaluate_default_rbf_field


POROUS_MODES = {"Voronoi Cell", "Advanced Voronoi", "Stochastic Foam"}


@dataclass(frozen=True)
class FieldEvaluationResult:
    """Scalar field evaluation output for model generation."""

    field_values: np.ndarray
    visualization_field: np.ndarray | float | None = None
    visualization_label: str | None = None
    thickness_field: np.ndarray | float | None = None
    signed_field_override: np.ndarray | None = None
    description: str | None = None
    backend: str = GPU_FIELD_BACKEND_CPU
    structure_thicknesses: tuple[float, ...] = ()


@dataclass(frozen=True)
class FieldEvaluationInput:
    """Inputs required to evaluate a scalar field."""

    mode: str
    values: dict[str, Any]
    lattice_family: str
    lattice_eval: Callable[[str, np.ndarray, np.ndarray, np.ndarray], np.ndarray]
    eval_x_grid: np.ndarray
    eval_y_grid: np.ndarray
    eval_z_grid: np.ndarray
    eval_real_x: np.ndarray
    eval_real_y: np.ndarray
    eval_real_z: np.ndarray
    real_x: np.ndarray
    real_y: np.ndarray
    real_z: np.ndarray
    lengths: list[float]
    mask: np.ndarray


def evaluate_model_field(input_data: FieldEvaluationInput) -> FieldEvaluationResult:
    """Evaluate the scalar field for a generation mode."""
    custom_parameters = parse_custom_parameters(input_data.values.get("custom_parameters", ""))
    custom_globals = _custom_globals(input_data, custom_parameters)
    if input_data.mode == "Equation":
        return _equation_surface_field(input_data, custom_parameters)
    if input_data.mode == "Custom Field":
        return _custom_field(input_data, custom_parameters)
    if input_data.values.get("custom_enabled") and input_data.mode != "Hybrid":
        return _enabled_custom_field(input_data, custom_parameters, custom_globals)
    return _standard_field(input_data)


def _custom_globals(input_data: FieldEvaluationInput, custom_parameters: dict[str, float]) -> dict[str, Any] | None:
    if input_data.mode not in POROUS_MODES:
        return None
    return _build_porous_custom_globals(input_data.values, input_data.real_x, input_data.real_y, input_data.real_z, input_data.lengths, input_data.eval_x_grid.shape, custom_parameters)


def _custom_field(input_data: FieldEvaluationInput, custom_parameters: dict[str, float]) -> FieldEvaluationResult:
    field = evaluate_custom_equation(input_data.values.get("custom_equation", ""), input_data.eval_x_grid, input_data.eval_y_grid, input_data.eval_z_grid, custom_parameters)
    return FieldEvaluationResult(field)


def _equation_surface_field(input_data: FieldEvaluationInput, custom_parameters: dict[str, float]) -> FieldEvaluationResult:
    equation_type = str(input_data.values.get("equation_type", "Implicit"))
    if equation_type == "RBF":
        field = _rbf_equation_field(input_data)
        description = "RBF Equation Surface: F(X,Y,Z)=0"
    elif equation_type in {"Parametric", "Discrete"}:
        raise ValueError(f"{equation_type} Equation type is defined, but its generate path is not implemented yet.")
    else:
        field = evaluate_custom_equation(input_data.values.get("custom_equation", ""), input_data.eval_x_grid, input_data.eval_y_grid, input_data.eval_z_grid, custom_parameters)
        description = "Custom Equation Surface: F(X,Y,Z)=0"
    return FieldEvaluationResult(
        field,
        visualization_field=field,
        visualization_label="Equation Field",
        thickness_field=0.0,
        signed_field_override=field,
        description=description,
    )


def _rbf_equation_field(input_data: FieldEvaluationInput) -> np.ndarray:
    sigma = max(float(input_data.values.get("rbf_sigma", 1.0)), 1e-6)
    level = float(input_data.values.get("rbf_level", 0.18))
    return evaluate_default_rbf_field(input_data.eval_x_grid, input_data.eval_y_grid, input_data.eval_z_grid, sigma, level)


def _enabled_custom_field(input_data: FieldEvaluationInput, custom_parameters: dict[str, float], custom_globals: dict[str, Any] | None) -> FieldEvaluationResult:
    field = evaluate_custom_equation(input_data.values.get("custom_equation", ""), input_data.eval_x_grid, input_data.eval_y_grid, input_data.eval_z_grid, custom_parameters, extra_globals=custom_globals)
    return FieldEvaluationResult(field)


def _standard_field(input_data: FieldEvaluationInput) -> FieldEvaluationResult:
    mode = input_data.mode
    if mode == "Auxetic":
        return _lattice_field(input_data)
    if mode == "Voronoi Cell":
        return _voronoi_field(input_data)
    if mode == "Stochastic Foam":
        return _stochastic_foam_field(input_data)
    if mode == "Advanced Voronoi":
        return _advanced_voronoi_field(input_data)
    if mode in FUSION_SEQUENTIAL_MODES | {"Fusion", "Fusion Studio", "Hybrid"}:
        return _sequential_field(input_data)
    if mode == "Shift":
        return _shift_field(input_data)
    if mode == "Hierarchic":
        return _hierarchic_field(input_data)
    return _lattice_field(input_data)


def _lattice_field(input_data: FieldEvaluationInput) -> FieldEvaluationResult:
    if input_data.lattice_family == "auxetic":
        angle = float(input_data.values.get("auxetic_angle", 60.0))
        field = reentrant_honeycomb_field(input_data.eval_x_grid, input_data.eval_y_grid, input_data.eval_z_grid, angle)
        return FieldEvaluationResult(field, description=f"Re-entrant honeycomb | angle={angle:g} deg")
    custom_field = _saved_custom_field(input_data, input_data.values["tpms"])
    if custom_field is not None:
        return FieldEvaluationResult(custom_field)
    gpu_result = evaluate_lattice_field_on_gpu(
        input_data.values["tpms"],
        input_data.lattice_eval,
        input_data.eval_x_grid,
        input_data.eval_y_grid,
        input_data.eval_z_grid,
    )
    if gpu_result.field_values is not None:
        return FieldEvaluationResult(gpu_result.field_values, backend=gpu_result.backend)
    field = input_data.lattice_eval(input_data.values["tpms"], input_data.eval_x_grid, input_data.eval_y_grid, input_data.eval_z_grid)
    return FieldEvaluationResult(field)


def _saved_custom_field(input_data: FieldEvaluationInput, name: str) -> np.ndarray | None:
    return evaluate_saved_custom_equation(
        input_data.lattice_family,
        name,
        input_data.eval_x_grid,
        input_data.eval_y_grid,
        input_data.eval_z_grid,
    )


def _voronoi_field(input_data: FieldEvaluationInput) -> FieldEvaluationResult:
    field = voronoi_distance_field(input_data.eval_real_x, input_data.eval_real_y, input_data.eval_real_z, input_data.lengths, input_data.values.get("seed_count", 24), input_data.values.get("random_seed", 42))
    return FieldEvaluationResult(field, visualization_field=field, visualization_label="Voronoi Metric")


def _stochastic_foam_field(input_data: FieldEvaluationInput) -> FieldEvaluationResult:
    field = stochastic_foam_field(input_data.eval_x_grid.shape, input_data.values.get("foam_sigma", 1.6), input_data.values.get("random_seed", 42))
    return FieldEvaluationResult(field, visualization_field=field, visualization_label="Foam Field")


def _advanced_voronoi_field(input_data: FieldEvaluationInput) -> FieldEvaluationResult:
    values = input_data.values
    field, label = _evaluate_porous_field(input_data.mode, input_data.eval_real_x, input_data.eval_real_y, input_data.eval_real_z, input_data.lengths, input_data.eval_x_grid.shape, seed_count=int(values.get("seed_count", 24)), random_seed=int(values.get("random_seed", 42)), foam_sigma=float(values.get("foam_sigma", 1.6)), scale=float(values.get("cell", 1.0)), weight_scale=float(values.get("weight_scale", 0.35)), centroidal_iterations=int(values.get("centroidal_iterations", 2)), weighted_voronoi=bool(values.get("weighted_voronoi", True)), centroidal_voronoi=bool(values.get("centroidal_voronoi", True)))
    return FieldEvaluationResult(field, visualization_field=field, visualization_label=label or input_data.mode)


def _sequential_field(input_data: FieldEvaluationInput) -> FieldEvaluationResult:
    axis_key = "blend_axis" if input_data.mode == "Hybrid" else "fusion_axis"
    fallback_axis = input_data.values.get(axis_key, "Z")
    axis = input_data.values.get("merge_axis", fallback_axis)
    field, thickness, signed, desc, _merge_equations, structure_thicknesses = _build_sequential_merge(input_data.mode, input_data.values.get("structures", []), input_data.values.get("merge_regions", []), axis, input_data.eval_x_grid, input_data.eval_y_grid, input_data.eval_z_grid, input_data.eval_real_x, input_data.eval_real_y, input_data.eval_real_z, input_data.lengths, input_data.mask)
    label = "Hybrid Merge" if input_data.mode == "Hybrid" else "Fusion Merge"
    return FieldEvaluationResult(field, visualization_field=thickness, visualization_label=label, thickness_field=thickness, signed_field_override=signed, description=desc, structure_thicknesses=structure_thicknesses)


def _shift_field(input_data: FieldEvaluationInput) -> FieldEvaluationResult:
    values = input_data.values
    shear = np.tan(np.radians(values["shift_angle"]))
    axis = values.get("shift_axis", "Z")
    field = _shifted_lattice(input_data, shear, axis)
    return FieldEvaluationResult(field)


def _shifted_lattice(input_data: FieldEvaluationInput, shear: float, axis: str) -> np.ndarray:
    x_grid, y_grid, z_grid = input_data.eval_x_grid, input_data.eval_y_grid, input_data.eval_z_grid
    if axis == "X":
        return _family_field(input_data, x_grid, y_grid + shear * x_grid, z_grid + shear * x_grid)
    if axis == "Y":
        return _family_field(input_data, x_grid + shear * y_grid, y_grid, z_grid + shear * y_grid)
    return _family_field(input_data, x_grid + shear * z_grid, y_grid + shear * z_grid, z_grid)


def _family_field(
    input_data: FieldEvaluationInput,
    x_grid: np.ndarray,
    y_grid: np.ndarray,
    z_grid: np.ndarray,
) -> np.ndarray:
    name = input_data.values["tpms"]
    custom = evaluate_saved_custom_equation(input_data.lattice_family, name, x_grid, y_grid, z_grid)
    return custom if custom is not None else input_data.lattice_eval(name, x_grid, y_grid, z_grid)


def _hierarchic_field(input_data: FieldEvaluationInput) -> FieldEvaluationResult:
    values = input_data.values
    ratio = values["primary_cell"] / values["secondary_cell"]
    field_a = _family_field(input_data, input_data.eval_x_grid, input_data.eval_y_grid, input_data.eval_z_grid)
    field_b, label = _secondary_hierarchic_field(input_data, ratio)
    field = (1 - values["blend_ratio"]) * field_a + values["blend_ratio"] * (field_a * np.sign(field_b))
    return FieldEvaluationResult(field, visualization_label=label)


def _secondary_hierarchic_field(input_data: FieldEvaluationInput, ratio: float) -> tuple[np.ndarray, str | None]:
    family = input_data.values.get("secondary_family", input_data.lattice_family)
    if family == "porous":
        return _evaluate_structure_field({"family": "porous", "name": input_data.values["tpms_secondary"], "scale": ratio}, input_data.eval_x_grid, input_data.eval_y_grid, input_data.eval_z_grid, input_data.eval_real_x, input_data.eval_real_y, input_data.eval_real_z, input_data.lengths)
    field = _evaluate_family_field(family, input_data.values["tpms_secondary"], input_data.eval_x_grid * ratio, input_data.eval_y_grid * ratio, input_data.eval_z_grid * ratio)
    return field, None

