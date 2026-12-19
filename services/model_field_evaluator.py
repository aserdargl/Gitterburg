from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from math import tau
from typing import Any

import numpy as np

from constants import MODEL_FIELD_BACKEND_CPU, SCHWARZ_PRIMITIVE_NAME
from core.libraries import (
    _tpms_lookup_name,
    evaluate_custom_equation,
    lattice_library,
    lattice_library_with_backend,
    parse_custom_parameters,
    tpms_library,
    tpms_library_with_backend,
)
from services.custom_equation_evaluator import evaluate_saved_custom_equation
from constants import CUSTOM_STRUT_ITEM
from services.custom_strut_graph import load_custom_strut_edges
from core.research_lattice_fields import periodic_graph_distance
from services.model_service_constants import CORE_LAYER_COORDINATES_ENABLED_KEY, FUSION_SEQUENTIAL_MODES
from services.lattice_variant import apply_lattice_variant
from services.lattice_variant_constants import LATTICE_VARIANT_KEY
from services.porous_field_compute_composition import (
    DEFAULT_POROUS_FIELD_COMPUTE_SERVICE,
)
from services.porous_field_request import PorousFieldRequest
from services.fusion_mode_constants import FUSION_ARRANGEMENT_KEY
from services.fusion_field_compute_constants import FUSION_BACKEND_SEPARATOR
from services.existing_hybrid_source import ExistingHybridSource
from services.existing_hybrid_source_constants import EXISTING_HYBRID_SOURCE_KEY
from services.generation_phase_profiler import GenerationPhaseProfiler
from services.compute_backend_constants import (
    COMPUTE_BACKEND_AUTO,
    COMPUTE_BACKEND_PREFERENCE_KEY,
)
from services.model_service_fields import (
    _build_porous_custom_globals,
    _build_sequential_merge,
    _evaluate_family_field,
    _evaluate_porous_field,
    _evaluate_structure_field,
)
from services.rbf_equation_field import evaluate_default_rbf_field
from services.unit_cell_metric import transform_lattice_phase_coordinates
from services.phase_origin import shifted_phase_coordinates
from services.truss_chain import SIMPLE, shear_coordinates
from services.weierstrass_surfaces import (
    WEIERSTRASS_IMPLICIT_MODE,
    WEIERSTRASS_PARAMETRIC_MODE,
    parametric_distance_field,
)
from services.weierstrass_repetition import repeat_counts, repeated_local_coordinates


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
    backend: str = MODEL_FIELD_BACKEND_CPU
    structure_thicknesses: tuple[float, ...] = ()
    profile: dict[str, float] = field(default_factory=dict)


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
    assembly_object_axes: tuple[np.ndarray, np.ndarray, np.ndarray] | None = None
    object_offset: tuple[float, float, float] = (0.0, 0.0, 0.0)


def evaluate_model_field(input_data: FieldEvaluationInput) -> FieldEvaluationResult:
    """Evaluate the scalar field for a generation mode."""
    custom_parameters = parse_custom_parameters(input_data.values.get("custom_parameters", ""))
    custom_globals = _custom_globals(input_data, custom_parameters)
    chain = input_data.values.get("truss_chain", ())
    if chain and input_data.mode in SIMPLE:
        coords = _lattice_phase_coordinates(input_data)
        if "Shift" in chain:
            coords = shear_coordinates(*coords, input_data.values)
        transformed = replace(input_data, eval_x_grid=coords[0], eval_y_grid=coords[1], eval_z_grid=coords[2])
        if input_data.values.get("custom_enabled"):
            result = _enabled_custom_field(transformed, custom_parameters, custom_globals)
        else:
            result = _lattice_field_at(transformed, *coords)
        if "Hierarchic" in chain:
            return _hierarchic_field(transformed, result.field_values)
        return result
    if input_data.mode == "Equation":
        return _equation_surface_field(input_data, custom_parameters)
    if input_data.mode == WEIERSTRASS_PARAMETRIC_MODE:
        return _weierstrass_parametric_field(input_data)
    if input_data.mode == WEIERSTRASS_IMPLICIT_MODE:
        return _weierstrass_implicit_field(input_data, custom_parameters)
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


def _weierstrass_parametric_field(input_data: FieldEvaluationInput) -> FieldEvaluationResult:
    values = input_data.values
    field = parametric_distance_field(
        str(values.get("weierstrass_surface", "Enneper")),
        input_data.eval_real_x,
        input_data.eval_real_y,
        input_data.eval_real_z,
        float(values.get("parameter_min", -1.5)),
        float(values.get("parameter_max", 1.5)),
        int(values.get("parameter_samples", 48)),
        float(values.get("surface_scale", 1.0)),
        repeat_counts(values),
    )
    return FieldEvaluationResult(field, thickness_field=float(values.get("surface_thickness", 0.12)), visualization_field=field, visualization_label="Parametric Distance", description="Weierstrass parametric sampled shell")


def _weierstrass_implicit_field(input_data: FieldEvaluationInput, parameters: dict[str, float]) -> FieldEvaluationResult:
    values = input_data.values
    grids = (input_data.eval_real_x, input_data.eval_real_y, input_data.eval_real_z)
    lengths = tuple(float(length) for length in input_data.lengths)
    counts = repeat_counts(values)
    x_grid, y_grid, z_grid = repeated_local_coordinates(grids, lengths, counts)
    implicit_field = evaluate_custom_equation(values.get("custom_equation", ""), x_grid, y_grid, z_grid, parameters)
    distance_field = _weierstrass_implicit_distance(values, parameters, (x_grid, y_grid, z_grid), implicit_field, lengths, counts)
    return FieldEvaluationResult(distance_field, thickness_field=float(values.get("surface_thickness", 0.12)), visualization_field=implicit_field, visualization_label="Implicit Field", description="Weierstrass implicit custom equation shell")


def _weierstrass_implicit_distance(values, parameters, grids, field, lengths, counts) -> np.ndarray:
    if counts == (1, 1, 1):
        return _implicit_distance_approximation(field, list(lengths))
    equation = values.get("custom_equation", "")
    epsilon = min(length / max(size - 1, 1) for length, size in zip(lengths, field.shape))
    derivatives = [_implicit_axis_derivative(equation, parameters, grids, axis, epsilon) for axis in range(3)]
    gradient_norm = np.sqrt(sum(derivative * derivative for derivative in derivatives))
    return np.asarray(np.abs(field) / np.maximum(gradient_norm, 1e-9), dtype=np.float32)


def _implicit_axis_derivative(equation, parameters, grids, axis, epsilon) -> np.ndarray:
    positive = list(grids)
    negative = list(grids)
    positive[axis] = positive[axis] + epsilon
    negative[axis] = negative[axis] - epsilon
    high = evaluate_custom_equation(equation, *positive, parameters)
    low = evaluate_custom_equation(equation, *negative, parameters)
    return (high - low) / (2.0 * epsilon)


def _implicit_distance_approximation(field: np.ndarray, lengths: list[float]) -> np.ndarray:
    from core.tiled_generation_context import tiled_generation_state

    tiled = tiled_generation_state()
    shape = field.shape if tiled is None else tiled.shape
    spacing = [length / max(size - 1, 1) for length, size in zip(lengths, shape)]
    gradients = np.gradient(np.asarray(field, dtype=np.float64), *spacing)
    gradient_norm = np.sqrt(sum(component * component for component in gradients))
    distance = np.abs(field) / np.maximum(gradient_norm, 1e-9)
    return np.asarray(distance, dtype=np.float32)


def _enabled_custom_field(input_data: FieldEvaluationInput, custom_parameters: dict[str, float], custom_globals: dict[str, Any] | None) -> FieldEvaluationResult:
    field = evaluate_custom_equation(input_data.values.get("custom_equation", ""), input_data.eval_x_grid, input_data.eval_y_grid, input_data.eval_z_grid, custom_parameters, extra_globals=custom_globals)
    return FieldEvaluationResult(field)


def _standard_field(input_data: FieldEvaluationInput) -> FieldEvaluationResult:
    mode = input_data.mode
    if mode in ("Voronoi Cell", "Advanced Voronoi") and input_data.values.get("porous_shift"):
        # Shear sample coordinates while retaining the original seeds and envelope.
        coords = (input_data.eval_real_x, input_data.eval_real_y, input_data.eval_real_z)
        center = tuple(length * 0.5 for length in input_data.lengths)
        shifted = shear_coordinates(*(v - c for v, c in zip(coords, center)), input_data.values)
        x, y, z = (v + c for v, c in zip(shifted, center))
        input_data = replace(input_data, eval_real_x=x, eval_real_y=y, eval_real_z=z)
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
    return _lattice_field_at(input_data, *_lattice_phase_coordinates(input_data))


def _lattice_field_at(input_data, x_grid, y_grid, z_grid):
    custom_field = _saved_custom_field(input_data, input_data.values["tpms"], x_grid, y_grid, z_grid)
    if custom_field is not None:
        return FieldEvaluationResult(_with_lattice_variant(input_data, custom_field))
    if input_data.values["tpms"] == CUSTOM_STRUT_ITEM:
        field = periodic_graph_distance(x_grid, y_grid, z_grid, load_custom_strut_edges())
        return FieldEvaluationResult(_with_lattice_variant(input_data, field))
    field, backend = _standard_lattice_field(input_data, x_grid, y_grid, z_grid)
    return FieldEvaluationResult(
        _with_lattice_variant(input_data, field), backend=backend,
    )


def _standard_lattice_field(input_data, x_grid, y_grid, z_grid):
    if input_data.lattice_eval is lattice_library:
        evaluator = lattice_library_with_backend
    elif input_data.lattice_eval is tpms_library:
        evaluator = tpms_library_with_backend
    else:
        field = input_data.lattice_eval(
            input_data.values["tpms"], x_grid, y_grid, z_grid,
        )
        return field, MODEL_FIELD_BACKEND_CPU
    return evaluator(input_data.values["tpms"], x_grid, y_grid, z_grid)


def _with_lattice_variant(input_data: FieldEvaluationInput, field: np.ndarray) -> np.ndarray:
    if input_data.lattice_family != "lattice":
        return field
    return apply_lattice_variant(field, input_data.values.get(LATTICE_VARIANT_KEY))


def _lattice_phase_coordinates(input_data: FieldEvaluationInput) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    values = input_data.values
    coordinates = shifted_phase_coordinates(
        values,
        (input_data.eval_x_grid, input_data.eval_y_grid, input_data.eval_z_grid),
    )
    if (
        input_data.mode in {"Normal", "TPMS"}
        and input_data.lattice_family == "tpms"
        and values.get("sandwich_enabled")
        and _tpms_lookup_name(values["tpms"]) == SCHWARZ_PRIMITIVE_NAME
    ):
        # Panel padding moves the sampling grid origin away from the core.
        radians_per_mm = tau / float(values["cell"])
        return tuple(
            coordinate - radians_per_mm * offset if offset else coordinate
            for coordinate, offset in zip(coordinates, input_data.object_offset, strict=True)
        )
    if input_data.lattice_family != "lattice":
        return coordinates
    return transform_lattice_phase_coordinates(values, *coordinates)


def _saved_custom_field(
    input_data: FieldEvaluationInput,
    name: str,
    x_grid: np.ndarray | None = None,
    y_grid: np.ndarray | None = None,
    z_grid: np.ndarray | None = None,
) -> np.ndarray | None:
    return evaluate_saved_custom_equation(
        input_data.lattice_family,
        name,
        input_data.eval_x_grid if x_grid is None else x_grid,
        input_data.eval_y_grid if y_grid is None else y_grid,
        input_data.eval_z_grid if z_grid is None else z_grid,
    )


def _voronoi_field(input_data: FieldEvaluationInput) -> FieldEvaluationResult:
    result = DEFAULT_POROUS_FIELD_COMPUTE_SERVICE.evaluate(PorousFieldRequest(
        mode=input_data.mode,
        values=input_data.values,
        shape=input_data.eval_x_grid.shape,
        real_coordinates=(
            input_data.eval_real_x, input_data.eval_real_y, input_data.eval_real_z,
        ),
        lengths=tuple(input_data.lengths),
    ))
    return FieldEvaluationResult(
        result.field, result.field, "Voronoi Metric", backend=result.backend,
    )


def _stochastic_foam_field(input_data: FieldEvaluationInput) -> FieldEvaluationResult:
    result = DEFAULT_POROUS_FIELD_COMPUTE_SERVICE.evaluate(PorousFieldRequest(
        input_data.mode, input_data.values, input_data.eval_x_grid.shape,
    ))
    return FieldEvaluationResult(
        result.field, result.field, "Foam Field", backend=result.backend,
    )


def _advanced_voronoi_field(input_data: FieldEvaluationInput) -> FieldEvaluationResult:
    values = input_data.values
    field, label, backend = _evaluate_porous_field(input_data.mode, input_data.eval_real_x, input_data.eval_real_y, input_data.eval_real_z, input_data.lengths, input_data.eval_x_grid.shape, seed_count=int(values.get("seed_count", 24)), random_seed=int(values.get("random_seed", 42)), foam_sigma=float(values.get("foam_sigma", 1.6)), scale=float(values.get("cell", 1.0)), weight_scale=float(values.get("weight_scale", 0.35)), centroidal_iterations=int(values.get("centroidal_iterations", 2)), weighted_voronoi=bool(values.get("weighted_voronoi", True)), centroidal_voronoi=bool(values.get("centroidal_voronoi", True)))
    return FieldEvaluationResult(field, visualization_field=field, visualization_label=label or input_data.mode, backend=backend)


def _sequential_field(input_data: FieldEvaluationInput) -> FieldEvaluationResult:
    axis_key = "blend_axis" if input_data.mode == "Hybrid" else "fusion_axis"
    fallback_axis = input_data.values.get(axis_key, "Z")
    axis = input_data.values.get("merge_axis", fallback_axis)
    coordinates_enabled = input_data.values.get(CORE_LAYER_COORDINATES_ENABLED_KEY)
    arrangement = input_data.values.get(FUSION_ARRANGEMENT_KEY)
    backends: list[str] = []
    profiler = GenerationPhaseProfiler()
    source = input_data.values.get(EXISTING_HYBRID_SOURCE_KEY)
    source = source if isinstance(source, ExistingHybridSource) else None
    field, thickness, signed, desc, _merge_equations, structure_thicknesses = _build_sequential_merge(input_data.mode, input_data.values.get("structures", []), input_data.values.get("merge_regions", []), axis, input_data.eval_x_grid, input_data.eval_y_grid, input_data.eval_z_grid, input_data.eval_real_x, input_data.eval_real_y, input_data.eval_real_z, input_data.lengths, input_data.mask, coordinates_enabled, arrangement, str(input_data.values.get(COMPUTE_BACKEND_PREFERENCE_KEY, COMPUTE_BACKEND_AUTO)), backends.append, profiler, source, input_data.assembly_object_axes, input_data.values.get("assembly_feature_order", ()))
    label = "Hybrid Merge" if input_data.mode == "Hybrid" else "Fusion Merge"
    return FieldEvaluationResult(field, visualization_field=thickness, visualization_label=label, thickness_field=thickness, signed_field_override=signed, description=desc, backend=_combined_backend(backends), structure_thicknesses=structure_thicknesses, profile=profiler.snapshot())


def _combined_backend(backends: list[str]) -> str:
    unique = tuple(dict.fromkeys(backends))
    if not unique:
        return MODEL_FIELD_BACKEND_CPU
    return FUSION_BACKEND_SEPARATOR.join(unique)


def _shift_field(input_data: FieldEvaluationInput) -> FieldEvaluationResult:
    values = input_data.values
    coordinates = shear_coordinates(input_data.eval_x_grid, input_data.eval_y_grid,
                                    input_data.eval_z_grid, values)
    field = _family_field(input_data, *coordinates)
    return FieldEvaluationResult(field)


def _family_field(
    input_data: FieldEvaluationInput,
    x_grid: np.ndarray,
    y_grid: np.ndarray,
    z_grid: np.ndarray,
) -> np.ndarray:
    name = input_data.values["tpms"]
    custom = evaluate_saved_custom_equation(input_data.lattice_family, name, x_grid, y_grid, z_grid)
    field = custom if custom is not None else input_data.lattice_eval(name, x_grid, y_grid, z_grid)
    return _with_lattice_variant(input_data, field)


def _hierarchic_field(input_data: FieldEvaluationInput, field_a=None) -> FieldEvaluationResult:
    values = input_data.values
    ratio = values["primary_cell"] / values["secondary_cell"]
    if field_a is None:
        field_a = _family_field(input_data, input_data.eval_x_grid, input_data.eval_y_grid, input_data.eval_z_grid)
    field_b, label = _secondary_hierarchic_field(input_data, ratio)
    field = (1 - values["blend_ratio"]) * field_a + values["blend_ratio"] * (field_a * np.sign(field_b))
    return FieldEvaluationResult(field, visualization_label=label)


def _secondary_hierarchic_field(input_data: FieldEvaluationInput, ratio: float) -> tuple[np.ndarray, str | None]:
    family = input_data.values.get("secondary_family", input_data.lattice_family)
    if family == "porous":
        return _evaluate_structure_field({"family": "porous", "name": input_data.values["tpms_secondary"], "scale": ratio}, input_data.eval_x_grid, input_data.eval_y_grid, input_data.eval_z_grid, input_data.eval_real_x, input_data.eval_real_y, input_data.eval_real_z, input_data.lengths)
    field = _evaluate_family_field(family, input_data.values["tpms_secondary"], input_data.eval_x_grid * ratio, input_data.eval_y_grid * ratio, input_data.eval_z_grid * ratio)
    if family == "lattice":
        variant = input_data.values.get("secondary_lattice_variant")
        field = apply_lattice_variant(field, variant)
    return field, None

