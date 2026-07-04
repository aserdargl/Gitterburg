from __future__ import annotations

import logging
import threading
from dataclasses import replace

import numpy as np

_log = logging.getLogger(__name__)
_stage_lock = threading.Lock()
_current_stage: str = ""
_stage_prefix: str = ""

from core.analysis import find_density_threshold
from core.libraries import auxetic_library, evaluate_custom_equation, lattice_library, parse_custom_parameters, tpms_library
from core.porous import (
    advanced_voronoi_field,
    stochastic_foam_field,
    voronoi_distance_field,
)
from services.core_layer_geometry import (
    core_layer_region_mask,
    core_layer_structures_have_physical_ranges,
    core_layer_structures_have_volumes,
    core_layer_volume_mask,
    core_layer_volume_coordinate,
)
from services.custom_equation_evaluator import evaluate_saved_custom_equation
from services.merge_methods import MergeContext, MergeFieldState, get_merge_method
from services.merge_coordinate import build_merge_coordinate
from services.model_service_constants import (
    CORE_LAYERS_MODE,
    DENSITY_CONTROL_MODE,
    FIELD_THICKNESS_KEY,
    HYBRID_MODE,
    THICKNESS_CONTROL_MODE,
    THICKNESS_CONTROL_MODE_KEY,
)
from services.model_physical_thickness import (
    physical_thickness_for_threshold,
    threshold_for_physical_thickness,
)
from services.negative_geometry_constants import NEGATIVE_GEOMETRY_KEY
from services.sequential_structure_boundaries import structure_boundaries as _sequential_boundaries
from typing import Any

def _float3(values: Any) -> tuple[float, float, float]:
    array = np.asarray(values, dtype=float).reshape(-1)
    return (float(array[0]), float(array[1]), float(array[2]))


def _float_value(value: Any, default: float = 0.0) -> float:
    try:
        return float(np.asarray(value, dtype=np.float64).reshape(-1)[0])
    except Exception:
        return default


class GenerationCancelledError(RuntimeError):
    pass

def set_generation_stage(stage: str) -> None:
    global _current_stage
    with _stage_lock:
        _current_stage = _stage_text(stage)

def current_generation_stage() -> str:
    with _stage_lock:
        return _current_stage

def set_generation_stage_prefix(prefix: str) -> None:
    """Apply a prefix to later generation stage updates."""
    global _stage_prefix
    with _stage_lock:
        _stage_prefix = str(prefix or "").strip()

def clear_generation_stage_prefix() -> None:
    """Clear the active generation stage prefix."""
    global _stage_prefix
    with _stage_lock:
        _stage_prefix = ""

def _stage_text(stage: str) -> str:
    stage_text = str(stage)
    if not _stage_prefix:
        return stage_text
    if stage_text.startswith(_stage_prefix):
        return stage_text
    return f"{_stage_prefix} | {stage_text}"

def _raise_if_cancelled(cancel_check: Any | None) -> None:
    if cancel_check is not None and bool(cancel_check()):
        from services.worker_messages import GENERATION_CANCELLED_MESSAGE

        raise GenerationCancelledError(GENERATION_CANCELLED_MESSAGE)

def _evaluate_family_field(
    family: str,
    name: str,
    x_grid: np.ndarray,
    y_grid: np.ndarray,
    z_grid: np.ndarray,
) -> np.ndarray:
    if family == "auxetic":
        return auxetic_library(name, x_grid, y_grid, z_grid)
    custom = evaluate_saved_custom_equation(family, name, x_grid, y_grid, z_grid)
    if custom is not None:
        return custom
    if family == "lattice":
        return lattice_library(name, x_grid, y_grid, z_grid)
    return tpms_library(name, x_grid, y_grid, z_grid)

def _evaluate_porous_field(
    name: str,
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: list[float] | tuple[float, float, float],
    shape: tuple[int, int, int],
    seed_count: int = 24,
    random_seed: int = 42,
    foam_sigma: float = 1.6,
    scale: float = 1.0,
    weight_scale: float = 0.35,
    centroidal_iterations: int = 2,
    weighted_voronoi: bool = True,
    centroidal_voronoi: bool = True,
) -> tuple[np.ndarray, str]:
    scale = max(float(scale), 1e-6)
    if name == "Stochastic Foam":
        sigma = max(float(foam_sigma) / scale, 0.25)
        return stochastic_foam_field(shape, sigma, random_seed), "Foam Field"
    if name == "Advanced Voronoi":
        return (
            advanced_voronoi_field(
                real_x * scale,
                real_y * scale,
                real_z * scale,
                (np.asarray(lengths, dtype=np.float32) * scale).tolist(),
                seed_count,
                random_seed,
                weight_scale=weight_scale,
                centroidal_iterations=centroidal_iterations,
                weighted=weighted_voronoi,
                centroidal=centroidal_voronoi,
            ),
            "Advanced Voronoi",
        )
    scaled_lengths = (np.asarray(lengths, dtype=np.float32) * scale).tolist()
    return (
        voronoi_distance_field(real_x * scale, real_y * scale, real_z * scale, scaled_lengths, seed_count, random_seed),
        "Voronoi Metric",
    )

def _evaluate_structure_field(
    structure: dict[str, Any],
    x_grid: np.ndarray,
    y_grid: np.ndarray,
    z_grid: np.ndarray,
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: list[float] | tuple[float, float, float],
) -> tuple[np.ndarray, str | None]:
    family = structure.get("family", "tpms")
    generator_name = str(structure.get("tpms", structure.get("name", "Gyroid")))
    if structure.get("custom_enabled") and structure.get("custom_equation", "").strip():
        return (
            evaluate_custom_equation(
                structure["custom_equation"],
                x_grid,
                y_grid,
                z_grid,
                parse_custom_parameters(structure.get("custom_parameters", "")),
            ),
            None,
        )
    saved_custom = evaluate_saved_custom_equation(family, generator_name, x_grid, y_grid, z_grid)
    if saved_custom is not None:
        return saved_custom, None
    if family == "porous":
        return _evaluate_porous_field(
            generator_name,
            real_x,
            real_y,
            real_z,
            lengths,
            x_grid.shape,
            seed_count=int(structure.get("seed_count", 24)),
            random_seed=int(structure.get("random_seed", 42)),
            foam_sigma=float(structure.get("foam_sigma", 1.6)),
            scale=float(structure.get("scale", 1.0)),
            weight_scale=float(structure.get("weight_scale", 0.35)),
            centroidal_iterations=int(structure.get("centroidal_iterations", 2)),
            weighted_voronoi=bool(structure.get("weighted_voronoi", True)),
            centroidal_voronoi=bool(structure.get("centroidal_voronoi", True)),
        )
    return _evaluate_family_field(family, generator_name, x_grid, y_grid, z_grid), None

def _evaluate_merge_structure(
    structure: dict[str, Any],
    eval_x_grid: np.ndarray,
    eval_y_grid: np.ndarray,
    eval_z_grid: np.ndarray,
    eval_real_x: np.ndarray,
    eval_real_y: np.ndarray,
    eval_real_z: np.ndarray,
    lengths: list[float] | tuple[float, float, float],
    mask: np.ndarray,
) -> MergeFieldState:
    cell = structure.get("cell")
    if cell is not None:
        local_cell = max(float(cell), 1e-9)
        eval_x_grid = (2.0 * np.pi * eval_real_x / local_cell).astype(np.float32, copy=False)
        eval_y_grid = (2.0 * np.pi * eval_real_y / local_cell).astype(np.float32, copy=False)
        eval_z_grid = (2.0 * np.pi * eval_real_z / local_cell).astype(np.float32, copy=False)
        if str(structure.get("family", "")).lower() == "porous" and "scale" not in structure:
            structure = {**structure, "scale": 1.0 / local_cell}
    field_values, porous_label = _evaluate_structure_field(
        structure,
        eval_x_grid,
        eval_y_grid,
        eval_z_grid,
        eval_real_x,
        eval_real_y,
        eval_real_z,
        lengths,
    )
    threshold = _structure_threshold(
        structure,
        field_values,
        mask,
        eval_real_x,
        eval_real_y,
        eval_real_z,
    )
    threshold_field = np.full(field_values.shape, threshold, dtype=np.float32)
    signed_field = np.abs(np.asarray(field_values, dtype=np.float32)) - threshold_field
    if structure.get(NEGATIVE_GEOMETRY_KEY):
        signed_field = np.negative(signed_field, dtype=np.float32)
    return MergeFieldState(
        name=str(structure.get("name", structure.get("tpms", "Structure"))),
        family=str(structure.get("family", "tpms")),
        raw_field=np.asarray(field_values, dtype=np.float32),
        threshold=threshold_field,
        signed_field=signed_field,
        description_lines=[porous_label] if porous_label else [],
    )


def _structure_threshold(
    structure: dict[str, Any],
    field_values: np.ndarray,
    mask: np.ndarray,
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
) -> float:
    if str(structure.get(THICKNESS_CONTROL_MODE_KEY, "density")) == THICKNESS_CONTROL_MODE:
        thickness = max(float(structure.get(FIELD_THICKNESS_KEY, 0.0) or 0.0), 0.0)
        return threshold_for_physical_thickness(field_values, mask, real_x, real_y, real_z, thickness)
    return find_density_threshold(field_values, mask, float(structure.get("density", 30.0)))


def _solid_merge_structure(
    template: MergeFieldState,
    *,
    name: str = "Solid Interphase",
) -> MergeFieldState:
    raw = np.zeros_like(template.raw_field, dtype=np.float32)
    signed = np.full_like(template.raw_field, -1.0, dtype=np.float32)
    return MergeFieldState(
        name=name,
        family="solid",
        raw_field=raw,
        threshold=np.ones_like(raw, dtype=np.float32),
        signed_field=signed,
    )


def _build_sequential_merge(
    mode: str,
    structures: list[dict[str, Any]],
    merge_regions: list[dict[str, Any]],
    axis: str,
    eval_x_grid: np.ndarray,
    eval_y_grid: np.ndarray,
    eval_z_grid: np.ndarray,
    eval_real_x: np.ndarray,
    eval_real_y: np.ndarray,
    eval_real_z: np.ndarray,
    lengths: list[float] | tuple[float, float, float],
    mask: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, str, str, tuple[float, ...]]:
    if len(structures) < 2:
        raise ValueError(f"{mode} requires at least 2 structures.")

    structure_states = [
        _evaluate_merge_structure(
            structure,
            eval_x_grid,
            eval_y_grid,
            eval_z_grid,
            eval_real_x,
            eval_real_y,
            eval_real_z,
            lengths,
            mask,
        )
        for structure in structures
    ]
    if mode == CORE_LAYERS_MODE and core_layer_structures_have_volumes(structures):
        return (*_build_physical_core_layer_volumes(
            structure_states, structures, merge_regions, eval_real_x, eval_real_y, eval_real_z, lengths
        ), ())
    if mode == CORE_LAYERS_MODE and core_layer_structures_have_physical_ranges(structures):
        return (*_build_physical_core_layers(structure_states, structures, eval_real_x, eval_real_y, eval_real_z, lengths), ())
    merge_coordinate = build_merge_coordinate(axis, eval_real_x, eval_real_y, eval_real_z, lengths)
    coord = merge_coordinate.values.astype(np.float32, copy=False)
    boundaries = _sequential_boundaries(merge_regions, len(structure_states) - 1)
    composite = structure_states[0]
    equation_blocks = []
    axis_length = max(float(merge_coordinate.physical_span), 1e-6)

    for index, right_state in enumerate(structure_states[1:]):
        region_config = merge_regions[index] if index < len(merge_regions) else {}
        method = get_merge_method(str(region_config.get("method", "smoothstep")))
        params = method.default_parameters()
        params.update(region_config.get("parameters", {}))
        params.setdefault("blend_width", region_config.get("blend_width", params.get("blend_width", 0.16)))
        interphase_enabled = bool(region_config.get("interphase_enabled", params.get("interphase_enabled", False)))
        interphase_thickness = max(float(region_config.get("interphase_thickness", params.get("interphase_thickness", 0.0)) or 0.0), 0.0)
        interphase_width = min(interphase_thickness / axis_length, 0.9) if interphase_enabled else 0.0
        for width_key in ("blend_width", "grading_width", "transition_width"):
            if width_key in params:
                params[width_key] = max(float(params[width_key]), interphase_width)
        params["interphase_enabled"] = interphase_enabled
        params["interphase_thickness"] = interphase_thickness
        params["interphase_width"] = interphase_width
        boundary_position = float(boundaries[index])
        base_context = MergeContext(
            axis=merge_coordinate.label,
            coord=coord,
            real_x=eval_real_x,
            real_y=eval_real_y,
            real_z=eval_real_z,
            lengths=_float3(lengths),
            boundary_position=boundary_position,
            region_index=index,
            total_regions=len(structure_states) - 1,
        )
        interphase_family = str(region_config.get("interphase_family", params.get("interphase_family", "solid")) or "solid").lower()
        if interphase_enabled and interphase_width > 0.0 and interphase_family not in {"", "blend"}:
            interphase_structure = str(region_config.get("interphase_structure", params.get("interphase_structure", "Solid")) or "Solid")
            if interphase_family == "solid":
                interphase_state = _solid_merge_structure(composite, name=f"Interphase {index + 1}")
            else:
                interphase_state = _evaluate_merge_structure(
                    {
                        "name": f"Interphase {index + 1}",
                        "family": interphase_family,
                        "tpms": interphase_structure,
                        "cell": float(region_config.get("interphase_cell", params.get("interphase_cell", structures[index].get("cell", 1.0)))),
                        "density": float(region_config.get("interphase_density", params.get("interphase_density", structures[index].get("density", 30.0)))),
                    },
                    eval_x_grid,
                    eval_y_grid,
                    eval_z_grid,
                    eval_real_x,
                    eval_real_y,
                    eval_real_z,
                    lengths,
                    mask,
                )
            half_params = dict(params)
            for width_key in ("blend_width", "grading_width", "transition_width"):
                if width_key in half_params:
                    half_params[width_key] = max(float(interphase_width) * 0.5, 0.001)
            left_context = replace(base_context, boundary_position=float(np.clip(boundary_position - interphase_width * 0.25, 0.0, 1.0)))
            right_context = replace(base_context, boundary_position=float(np.clip(boundary_position + interphase_width * 0.25, 0.0, 1.0)))
            composite = method.apply(composite, interphase_state, left_context, half_params)
            composite = method.apply(composite, right_state, right_context, half_params)
        else:
            composite = method.apply(composite, right_state, base_context, params)
        equation_blocks.append(
            method.description_block(
                f"Merge Region {index + 1}",
                structure_states[index].name,
                right_state.name,
                params,
            )
        )

    description, structure_thicknesses = _sequential_metadata(mode, structures, structure_states, mask, eval_real_x, eval_real_y, eval_real_z)
    return (
        composite.raw_field.astype(np.float32, copy=False),
        composite.threshold.astype(np.float32, copy=False),
        composite.as_signed().astype(np.float32, copy=False),
        description,
        "\n\n".join(equation_blocks),
        structure_thicknesses,
    )


def _sequential_metadata(
    mode: str,
    structures: list[dict[str, Any]],
    states: list[MergeFieldState],
    mask: np.ndarray,
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
) -> tuple[str, tuple[float, ...]]:
    if mode != HYBRID_MODE:
        return _core_layer_description(structures), ()
    thicknesses = tuple(_structure_physical_thickness(structure, state, mask, real_x, real_y, real_z) for structure, state in zip(structures, states))
    parts = [_structure_description(structure, thickness) for structure, thickness in zip(structures, thicknesses)]
    return " -> ".join(parts), thicknesses


def _structure_description(
    structure: dict[str, Any],
    thickness: float,
) -> str:
    mode = str(structure.get(THICKNESS_CONTROL_MODE_KEY, DENSITY_CONTROL_MODE))
    operator = "=" if mode == THICKNESS_CONTROL_MODE else "~"
    return f"{structure['name']} ({structure.get('family', 'tpms')}, thickness{operator}{thickness:.3g} mm)"


def _structure_physical_thickness(
    structure: dict[str, Any],
    state: MergeFieldState,
    mask: np.ndarray,
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
) -> float:
    if str(structure.get(THICKNESS_CONTROL_MODE_KEY, DENSITY_CONTROL_MODE)) == THICKNESS_CONTROL_MODE:
        return max(float(structure.get(FIELD_THICKNESS_KEY, 0.0) or 0.0), 0.0)
    threshold_values = state.threshold[np.asarray(mask, dtype=bool)]
    threshold = float(np.median(threshold_values)) if threshold_values.size else 0.0
    return physical_thickness_for_threshold(state.raw_field, mask, real_x, real_y, real_z, threshold)


def _build_physical_core_layers(
    states: list[MergeFieldState],
    structures: list[dict[str, Any]],
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: list[float] | tuple[float, float, float],
) -> tuple[np.ndarray, np.ndarray, np.ndarray, str, str]:
    raw, threshold, signed = _empty_core_layer_fields(states[0])
    for state, structure in zip(states, structures):
        mask = core_layer_region_mask(real_x, real_y, real_z, lengths, structure)
        raw, threshold, signed = _apply_core_layer_state(raw, threshold, signed, state, mask)
    return raw, threshold, signed, _core_layer_description(structures), ""


def _build_physical_core_layer_volumes(
    states: list[MergeFieldState],
    structures: list[dict[str, Any]],
    merge_regions: list[dict[str, Any]],
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: list[float] | tuple[float, float, float],
) -> tuple[np.ndarray, np.ndarray, np.ndarray, str, str]:
    composite = states[0]
    equation_blocks = []
    for index, right_state in enumerate(states[1:]):
        config = merge_regions[index] if index < len(merge_regions) else {}
        method = get_merge_method(str(config.get("method", "smoothstep")))
        params = {**method.default_parameters(), **config.get("parameters", {})}
        context = _core_layer_volume_merge_context(structures[index], real_x, real_y, real_z, lengths, index, len(states) - 1)
        composite = method.apply(composite, right_state, context, params)
        equation_blocks.append(method.description_block(f"Merge Region {index + 1}", states[index].name, right_state.name, params))
    domain_mask = np.logical_or.reduce([core_layer_volume_mask(real_x, real_y, real_z, item) for item in structures])
    raw, threshold, signed = _mask_core_layer_composite(composite, domain_mask)
    return raw, threshold, signed, _core_layer_description(structures), "\n\n".join(equation_blocks)


def _core_layer_volume_merge_context(
    structure: dict[str, Any], real_x: np.ndarray, real_y: np.ndarray, real_z: np.ndarray,
    lengths: list[float] | tuple[float, float, float], index: int, count: int,
) -> MergeContext:
    return MergeContext(
        axis="Core Volume", coord=core_layer_volume_coordinate(real_x, real_y, real_z, structure),
        real_x=real_x, real_y=real_y, real_z=real_z, lengths=_float3(lengths),
        boundary_position=1.0, region_index=index, total_regions=count,
    )


def _mask_core_layer_composite(state: MergeFieldState, mask: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    raw = np.where(mask, state.raw_field, 0.0).astype(np.float32, copy=False)
    threshold = np.where(mask, state.threshold, 0.0).astype(np.float32, copy=False)
    signed = np.where(mask, state.as_signed(), 1.0).astype(np.float32, copy=False)
    return raw, threshold, signed


def _empty_core_layer_fields(template: MergeFieldState) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    raw = np.zeros_like(template.raw_field, dtype=np.float32)
    threshold = np.zeros_like(template.threshold, dtype=np.float32)
    signed = np.ones_like(template.raw_field, dtype=np.float32)
    return raw, threshold, signed


def _apply_core_layer_state(
    raw: np.ndarray,
    threshold: np.ndarray,
    signed: np.ndarray,
    state: MergeFieldState,
    mask: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    return (
        np.where(mask, state.raw_field, raw).astype(np.float32, copy=False),
        np.where(mask, state.threshold, threshold).astype(np.float32, copy=False),
        np.where(mask, state.as_signed(), signed).astype(np.float32, copy=False),
    )


def _core_layer_description(structures: list[dict[str, Any]]) -> str:
    return " -> ".join(f"{structure['name']} ({structure.get('family', 'tpms')})" for structure in structures)


def _build_porous_custom_globals(
    values: dict[str, Any],
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: list[float] | tuple[float, float, float],
    shape: tuple[int, int, int],
    parameter_values: dict[str, float],
) -> dict[str, object]:
    seed_count = int(round(_float_value(parameter_values.get("seed_count", values.get("seed_count", 24)), 24.0)))
    random_seed = int(round(_float_value(parameter_values.get("random_seed", values.get("random_seed", 42)), 42.0)))
    foam_sigma = _float_value(parameter_values.get("sigma", values.get("foam_sigma", 1.6)), 1.6)

    nearest = None
    second = None
    foam_field = None

    def d1(_x=None, _y=None, _z=None):
        nonlocal nearest, second
        if nearest is None:
            rng = np.random.default_rng(random_seed)
            lengths_arr = np.asarray(lengths, dtype=np.float32)
            seeds = rng.random((int(seed_count), 3), dtype=np.float32) * lengths_arr
            nearest_local = np.full(real_x.shape, np.inf, dtype=np.float32)
            second_local = np.full(real_x.shape, np.inf, dtype=np.float32)
            for sx, sy, sz in seeds:
                dist = np.sqrt((real_x - sx) ** 2 + (real_y - sy) ** 2 + (real_z - sz) ** 2).astype(np.float32, copy=False)
                better = dist < nearest_local
                second_local = np.where(better, nearest_local, np.minimum(second_local, dist))
                nearest_local = np.where(better, dist, nearest_local)
            nearest = nearest_local
            second = second_local
        return nearest

    def d2(_x=None, _y=None, _z=None):
        nonlocal second
        if second is None:
            _ = d1()
        return second

    def foam(_x=None, _y=None, _z=None, sigma=None):
        nonlocal foam_field
        sigma_value = float(foam_sigma if sigma is None else sigma)
        if foam_field is None or sigma is not None:
            foam_field = stochastic_foam_field(shape, sigma_value, random_seed)
        return foam_field

    return {
        "d1": d1,
        "d2": d2,
        "foam": foam,
    }

def _resolution_profile(
    *,
    requested_mesh: int,
    dims: np.ndarray | list[float],
    point_counts: np.ndarray,
    point_budget: int | None,
    requested_spacing_mm: float | None = None,
    grid_lengths: np.ndarray | list[float] | None = None,
) -> dict[str, float]:
    dims_array = np.maximum(np.asarray(dims, dtype=float), 1e-9)
    requested_counts = _requested_resolution_counts(requested_mesh, dims_array, requested_spacing_mm, grid_lengths)
    applied_counts = np.maximum(np.asarray(point_counts, dtype=int), 1)
    requested_total = int(np.prod(requested_counts, dtype=np.int64))
    applied_total = int(np.prod(applied_counts, dtype=np.int64))
    applied_mesh_values = applied_counts.astype(float) / dims_array
    profile = {
        "resolution_requested_mesh": float(requested_mesh),
        "resolution_applied_mesh": float(np.min(applied_mesh_values)),
        "resolution_requested_x": float(requested_counts[0]),
        "resolution_requested_y": float(requested_counts[1]),
        "resolution_requested_z": float(requested_counts[2]),
        "resolution_applied_x": float(applied_counts[0]),
        "resolution_applied_y": float(applied_counts[1]),
        "resolution_applied_z": float(applied_counts[2]),
        "resolution_requested_points": float(requested_total),
        "resolution_applied_points": float(applied_total),
        "resolution_point_budget": float(point_budget or 0),
        "resolution_budget_limited": 1.0 if applied_total < requested_total else 0.0,
    }
    profile.update(_spacing_resolution_profile(requested_spacing_mm, grid_lengths, applied_counts))
    return profile


def _requested_resolution_counts(
    requested_mesh: int,
    dims_array: np.ndarray,
    requested_spacing_mm: float | None,
    grid_lengths: np.ndarray | list[float] | None,
) -> np.ndarray:
    if requested_spacing_mm is None or grid_lengths is None:
        return np.maximum(np.round(float(requested_mesh) * dims_array), 8).astype(int)
    spacing = max(float(requested_spacing_mm), 1e-9)
    lengths = np.maximum(np.asarray(grid_lengths, dtype=float), 0.0)
    return np.maximum(np.round(lengths / spacing), 8).astype(int)


def _spacing_resolution_profile(
    requested_spacing_mm: float | None,
    grid_lengths: np.ndarray | list[float] | None,
    applied_counts: np.ndarray,
) -> dict[str, float]:
    if requested_spacing_mm is None or grid_lengths is None:
        return {}
    lengths = np.maximum(np.asarray(grid_lengths, dtype=float), 0.0)
    spacing = lengths / np.maximum(applied_counts.astype(float), 1.0)
    return {
        "resolution_requested_spacing_mm": float(requested_spacing_mm),
        "resolution_applied_spacing_mm": float(np.max(spacing)),
    }

def _periodic_centered_distance(coord: np.ndarray, spacing: float) -> np.ndarray:
    spacing = max(float(spacing), 1e-6)
    return np.abs(((coord + 0.5 * spacing) % spacing) - 0.5 * spacing)

def _repeated_local_coordinate(coord: np.ndarray, span: float, repeat_count: float) -> np.ndarray:
    repeats = max(int(round(repeat_count)), 1)
    tile_span = max(float(span) / repeats, 1e-6)
    return np.mod(coord, tile_span)

def _repeated_normalized_coordinate(coord: np.ndarray, span: float, repeat_count: float) -> np.ndarray:
    tile_coord = _repeated_local_coordinate(coord, span, repeat_count)
    tile_span = max(float(span) / max(int(round(repeat_count)), 1), 1e-6)
    return ((tile_coord / tile_span) - 0.5) * 2.0

def _build_waffle_signed_field(
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    values: dict[str, Any],
) -> np.ndarray:
    length = float(values["length"])
    width = float(values["width"])
    height = float(values["height"])
    top_thickness = float(values["plate_thickness"])
    rib_width = float(values["rib_width"])
    rib_depth = float(values["rib_depth"])
    spacing_x = float(values["spacing_x"])
    spacing_y = float(values["spacing_y"])
    edge_margin = max(float(values.get("edge_margin", 0.0)), 0.0)
    repeat_x = max(int(round(values.get("pattern_repeat_x", 1))), 1)
    repeat_y = max(int(round(values.get("pattern_repeat_y", 1))), 1)

    top_bottom = height - top_thickness
    rib_bottom = max(top_bottom - rib_depth, 0.0)
    top_mid_z = height - 0.5 * top_thickness
    rib_mid_z = rib_bottom + 0.5 * rib_depth
    top_plate = np.abs(real_z - top_mid_z) - 0.5 * top_thickness
    within_height = np.abs(real_z - rib_mid_z) - 0.5 * rib_depth
    local_x = _repeated_local_coordinate(real_x, length, repeat_x)
    local_y = _repeated_local_coordinate(real_y, width, repeat_y)
    dx = _periodic_centered_distance(local_x - edge_margin, spacing_x)
    dy = _periodic_centered_distance(local_y - edge_margin, spacing_y)
    rib_x = np.maximum(dx - 0.5 * rib_width, within_height)
    rib_y = np.maximum(dy - 0.5 * rib_width, within_height)
    side_clip = np.maximum.reduce([
        -real_x,
        real_x - length,
        -real_y,
        real_y - width,
    ])
    return np.maximum(np.minimum.reduce([top_plate, rib_x, rib_y]), side_clip)

def _build_folded_signed_field(
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    values: dict[str, Any],
) -> np.ndarray:
    length = float(values["length"])
    width = float(values["width"])
    height = float(values["height"])
    thickness = float(values["plate_thickness"])
    fold_count = max(int(round(values["fold_count"])), 1)
    amplitude = float(values["fold_amplitude"])
    repeat_x = max(int(round(values.get("pattern_repeat_x", 1))), 1)

    tile_x = _repeated_local_coordinate(real_x, length, repeat_x)
    tile_span = max(length / repeat_x, 1e-6)
    period = tile_span / fold_count
    phase = np.mod(tile_x, period) / max(period, 1e-9)
    triangle = 1.0 - 4.0 * np.abs(phase - 0.5)
    mid = (0.5 * height) + amplitude * triangle
    shell_band = np.abs(real_z - mid) - 0.5 * thickness
    side_clip = np.maximum.reduce([
        -real_x,
        real_x - length,
        -real_y,
        real_y - width,
    ])
    return np.maximum(shell_band, side_clip)

def _build_shell_signed_field(
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    values: dict[str, Any],
) -> np.ndarray:
    length = float(values["length"])
    width = float(values["width"])
    height = float(values["height"])
    thickness = float(values["plate_thickness"])
    rise = float(values["shell_rise"])
    shell_type = str(values.get("shell_type", "Dome"))
    repeat_x = max(int(round(values.get("pattern_repeat_x", 1))), 1)
    repeat_y = max(int(round(values.get("pattern_repeat_y", 1))), 1)

    nx = _repeated_normalized_coordinate(real_x, length, repeat_x)
    ny = _repeated_normalized_coordinate(real_y, width, repeat_y)
    base_z = 0.5 * height

    if shell_type == "Barrel Vault":
        profile = np.clip(1.0 - nx**2, 0.0, None)
        mid = base_z + rise * profile
    elif shell_type == "Hypar":
        mid = base_z + rise * (nx * ny)
    else:
        profile = np.clip(1.0 - nx**2 - ny**2, 0.0, None)
        mid = base_z + rise * profile

    shell_band = np.abs(real_z - mid) - 0.5 * thickness
    side_clip = np.maximum.reduce([
        -real_x,
        real_x - length,
        -real_y,
        real_y - width,
    ])
    return np.maximum(shell_band, side_clip)

def _sandwich_signed_field(
    real_z: np.ndarray,
    sample_height: float,
    panel_thickness: float,
) -> np.ndarray:
    height = max(float(sample_height), 1e-9)
    thickness = min(max(float(panel_thickness), 0.0), height)
    if thickness <= 0.0:
        return np.ones_like(real_z, dtype=np.float32)

    bottom_panel = np.maximum(-real_z, real_z - thickness)
    top_start = max(height - thickness, 0.0)
    top_panel = np.maximum(top_start - real_z, real_z - height)
    return np.minimum(bottom_panel, top_panel).astype(np.float32, copy=False)

def _footprint_boundary_field(
    real_x: np.ndarray,
    real_y: np.ndarray,
    lengths: list[float] | tuple[float, float, float],
    boundary_type: str,
    radius_value: float,
) -> np.ndarray:
    boundary_type = str(boundary_type or "Cuboid")
    if boundary_type in {"Cylindrical", "Spherical"}:
        cx = float(lengths[0]) * 0.5
        cy = float(lengths[1]) * 0.5
        radius = float(radius_value) if float(radius_value) > 0 else min(float(lengths[0]), float(lengths[1])) * 0.5
        return (np.sqrt((real_x - cx) ** 2 + (real_y - cy) ** 2) - radius).astype(np.float32, copy=False)
    return np.maximum.reduce([
        -real_x,
        real_x - float(lengths[0]),
        -real_y,
        real_y - float(lengths[1]),
    ]).astype(np.float32, copy=False)

def _object_boundary_field(
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    lengths: list[float] | tuple[float, float, float],
    boundary_type: str,
    radius_value: float,
) -> np.ndarray:
    boundary_type = str(boundary_type or "Cuboid")
    z_caps = np.maximum(-real_z, real_z - float(lengths[2]))
    if boundary_type == "Cylindrical":
        radial = _footprint_boundary_field(real_x, real_y, lengths, boundary_type, radius_value)
        return np.maximum(radial, z_caps).astype(np.float32, copy=False)
    if boundary_type == "Spherical":
        cx = float(lengths[0]) * 0.5
        cy = float(lengths[1]) * 0.5
        cz = float(lengths[2]) * 0.5
        radius = float(radius_value) if float(radius_value) > 0 else min(float(lengths[0]), float(lengths[1]), float(lengths[2])) * 0.5
        sphere = np.sqrt((real_x - cx) ** 2 + (real_y - cy) ** 2 + (real_z - cz) ** 2) - radius
        return sphere.astype(np.float32, copy=False)
    return np.maximum.reduce([
        -real_x,
        real_x - float(lengths[0]),
        -real_y,
        real_y - float(lengths[1]),
        -real_z,
        real_z - float(lengths[2]),
    ]).astype(np.float32, copy=False)
