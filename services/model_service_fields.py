from __future__ import annotations

import logging
from collections.abc import Callable
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import replace
from functools import partial

import numpy as np

from constants import DEFAULT_TPMS_ITEM, MODEL_FIELD_BACKEND_CPU
_log = logging.getLogger(__name__)
from services.generation_progress import DEFAULT_GENERATION_PROGRESS
from services.generation_performance_log import record_generation_stage
from services.lattice_variant import apply_lattice_variant
from services.lattice_variant_constants import LATTICE_VARIANT_KEY

from core.libraries import (
    evaluate_custom_equation,
    lattice_library as _lattice_library,
    lattice_library_cpu,
    lattice_library_with_backend,
    parse_custom_parameters,
    tpms_library as _tpms_library,
    tpms_library_cpu,
    tpms_library_with_backend,
)
from core.advanced_voronoi_field import build_advanced_voronoi_field_with_backend
from core.porous import (
    stochastic_foam_field,
    voronoi_distance_field,
)
from core.rust_backend import RustGridBackend
from core.tiled_generation_context import active_fusion_tile_generator
from services.core_layer_geometry import (
    core_layer_region_mask,
    core_layer_structures_have_physical_ranges,
    core_layer_structures_have_volumes,
    core_layer_volume_mask,
    core_layer_volume_coordinate,
)
from services.custom_equation_evaluator import evaluate_saved_custom_equation
from services.compute_backend_constants import (
    COMPUTE_BACKEND_CUDA,
    COMPUTE_BACKEND_OPENCL,
)
from services.fusion_volume_contact import build_fusion_volume_contact_context, fusion_contact_merge_parameters
from services.fusion_field_compute_composition import (
    DEFAULT_FUSION_FIELD_COMPUTE_SERVICE,
)
from services.fusion_porous_compute_composition import (
    DEFAULT_FUSION_POROUS_COMPUTE_SERVICE,
)
from services.fusion_mode_constants import (
    FUSION_ARRANGEMENT_NESTED,
    FUSION_NESTED_MASKING_METHOD_KEY,
    FUSION_NESTED_MERGE_AXIS,
    FUSION_NESTED_PARTITION_CENTER_DEFAULT,
    FUSION_NESTED_PARTITION_CENTER_KEY,
)
from services.fusion_parallel_constants import (
    FUSION_STRUCTURE_CONCURRENCY_PROFILE_KEY,
    FUSION_STRUCTURE_SECONDS_PROFILE_KEY,
    FUSION_STRUCTURE_TASK_SECONDS_PROFILE_KEY,
    FUSION_STRUCTURE_WORKERS_PROFILE_KEY,
)
from services.fusion_structure_executor import (
    FusionStructureBatch,
    evaluate_fusion_structures,
)
from services.generation_phase_profiler import GenerationPhaseProfiler
from services.existing_hybrid_source import ExistingHybridSource
from services.existing_hybrid_resampling import resample_existing_fields
from services.merge_methods import MergeContext, MergeFieldState, get_merge_method
from services.merge_coordinate import build_merge_coordinate
from services.model_service_constants import (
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
from services.tpms_morphology import (
    morphology_density_threshold,
    morphology_signed_field,
    normalized_tpms_morphology,
    normalized_tpms_solid_phase,
    TPMS_SOLID,
)
from services.sequential_structure_boundaries import structure_boundaries as _sequential_boundaries
from services.advanced_assembly_gradient import apply_advanced_gradients
from typing import Any

lattice_library = _lattice_library
tpms_library = _tpms_library
_RUST_MERGE = RustGridBackend()
_progress_suppressed = ContextVar("generation_progress_suppressed", default=False)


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


@contextmanager
def suppress_generation_progress():
    """Allow a coordinator to report on behalf of a nested generator."""
    token = _progress_suppressed.set(True)
    try:
        yield
    finally:
        _progress_suppressed.reset(token)


def set_generation_stage(stage: str) -> None:
    """Record the active generation stage in the composed reporter."""
    if _progress_suppressed.get():
        return
    DEFAULT_GENERATION_PROGRESS.set_stage(stage)
    record_generation_stage(DEFAULT_GENERATION_PROGRESS.current_stage())


def set_generation_progress(stage: str, percent: int, *, phase: str | None = None) -> None:
    """Record explicit progress and optionally start a named diagnostic phase."""
    if _progress_suppressed.get():
        return
    DEFAULT_GENERATION_PROGRESS.set_progress(stage, percent)
    if phase is not None:
        record_generation_stage(phase)


def current_generation_stage() -> str:
    """Return the stage recorded by the default generation reporter."""
    return DEFAULT_GENERATION_PROGRESS.current_stage()

def set_generation_stage_prefix(prefix: str) -> None:
    """Apply a prefix to later generation stage updates."""
    DEFAULT_GENERATION_PROGRESS.set_prefix(prefix)

def clear_generation_stage_prefix() -> None:
    """Clear the active generation stage prefix."""
    DEFAULT_GENERATION_PROGRESS.clear_prefix()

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
    return _evaluate_family_field_with_backend(
        family, name, x_grid, y_grid, z_grid,
    )[0]


def _evaluate_family_field_with_backend(
    family: str,
    name: str,
    x_grid: np.ndarray,
    y_grid: np.ndarray,
    z_grid: np.ndarray,
    force_cpu: bool = False,
) -> tuple[np.ndarray, str, str]:
    custom = evaluate_saved_custom_equation(family, name, x_grid, y_grid, z_grid)
    if custom is not None:
        return custom, MODEL_FIELD_BACKEND_CPU
    if family == "lattice":
        if lattice_library is not _lattice_library:
            return lattice_library(name, x_grid, y_grid, z_grid), MODEL_FIELD_BACKEND_CPU
        if force_cpu:
            return lattice_library_cpu(name, x_grid, y_grid, z_grid), MODEL_FIELD_BACKEND_CPU
        return lattice_library_with_backend(name, x_grid, y_grid, z_grid)
    if tpms_library is not _tpms_library:
        return tpms_library(name, x_grid, y_grid, z_grid), MODEL_FIELD_BACKEND_CPU
    if force_cpu:
        return tpms_library_cpu(name, x_grid, y_grid, z_grid), MODEL_FIELD_BACKEND_CPU
    return tpms_library_with_backend(name, x_grid, y_grid, z_grid)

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
        return stochastic_foam_field(shape, sigma, random_seed), "Foam Field", MODEL_FIELD_BACKEND_CPU
    if name == "Advanced Voronoi":
        field, backend = build_advanced_voronoi_field_with_backend(
            (real_x * scale, real_y * scale, real_z * scale),
            tuple(np.asarray(lengths, dtype=np.float32) * scale),
            seed_count, random_seed, weight_scale, centroidal_iterations,
            weighted_voronoi, centroidal_voronoi,
        )
        return field, "Advanced Voronoi", backend
    scaled_lengths = (np.asarray(lengths, dtype=np.float32) * scale).tolist()
    return (
        voronoi_distance_field(real_x * scale, real_y * scale, real_z * scale, scaled_lengths, seed_count, random_seed),
        "Voronoi Metric",
        MODEL_FIELD_BACKEND_CPU,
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
    mask: np.ndarray | None = None,
    compute_backend_preference: str | None = None,
    backend_reporter: Callable[[str], None] | None = None,
) -> tuple[np.ndarray, str | None]:
    family = structure.get("family", "tpms")
    generator_name = str(structure.get("tpms", structure.get("name", DEFAULT_TPMS_ITEM)))
    if structure.get("custom_enabled") and structure.get("custom_equation", "").strip():
        field = evaluate_custom_equation(
            structure["custom_equation"], x_grid, y_grid, z_grid,
            parse_custom_parameters(structure.get("custom_parameters", "")),
        )
        _report_backend(backend_reporter, MODEL_FIELD_BACKEND_CPU)
        return _with_structure_variant(structure, field), None
    saved_custom = evaluate_saved_custom_equation(family, generator_name, x_grid, y_grid, z_grid)
    if saved_custom is not None:
        _report_backend(backend_reporter, MODEL_FIELD_BACKEND_CPU)
        return _with_structure_variant(structure, saved_custom), None
    accelerated = None
    if not _family_evaluator_overridden(family):
        accelerated = _accelerated_structure_field(
            structure, x_grid, y_grid, z_grid, real_x, real_y, real_z,
            mask, compute_backend_preference,
        )
    if accelerated is not None:
        _report_backend(backend_reporter, accelerated.backend)
        return accelerated.field, None
    if family == "porous":
        porous = _accelerated_porous_structure_field(
            structure, real_x, real_y, real_z, lengths,
            x_grid.shape, compute_backend_preference,
        )
        if porous is not None:
            _report_backend(backend_reporter, porous.backend)
            return porous.field, None
        field, label, backend = _evaluate_porous_field(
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
        _report_backend(backend_reporter, backend)
        return field, label
    field, backend = _evaluate_family_field_with_backend(
        family, generator_name, x_grid, y_grid, z_grid,
        force_cpu=_requires_exact_cpu_fallback(compute_backend_preference),
    )
    _report_backend(backend_reporter, backend)
    return _with_structure_variant(structure, field), None


def _requires_exact_cpu_fallback(preference: str | None) -> bool:
    return preference in {
        COMPUTE_BACKEND_CUDA, COMPUTE_BACKEND_OPENCL,
    }


def _family_evaluator_overridden(family: str) -> bool:
    if family == "lattice":
        return lattice_library is not _lattice_library
    return family == "tpms" and tpms_library is not _tpms_library


def _accelerated_structure_field(
    structure, x_grid, y_grid, z_grid, real_x, real_y, real_z,
    mask, preference,
):
    if preference is None or mask is None:
        return None
    result = DEFAULT_FUSION_FIELD_COMPUTE_SERVICE.evaluate(
        structure, (x_grid, y_grid, z_grid),
        (real_x, real_y, real_z), mask, preference,
    )
    return result.value if result.is_success else None


def _report_backend(
    reporter: Callable[[str], None] | None,
    backend: str,
) -> None:
    if reporter is not None:
        reporter(backend)


def _accelerated_porous_structure_field(
    structure, real_x, real_y, real_z, lengths, shape, preference,
):
    if preference is None:
        return None
    result = DEFAULT_FUSION_POROUS_COMPUTE_SERVICE.evaluate(
        structure, (real_x, real_y, real_z), _float3(lengths),
        shape, preference,
    )
    return result.value if result.is_success else None


def _with_structure_variant(structure: dict[str, Any], field: np.ndarray) -> np.ndarray:
    if structure.get("family") != "lattice":
        return field
    return apply_lattice_variant(field, structure.get(LATTICE_VARIANT_KEY))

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
    compute_backend_preference: str | None = None,
    backend_reporter: Callable[[str], None] | None = None,
) -> MergeFieldState:
    cell = structure.get("cell")
    if cell is not None:
        local_cell = max(float(cell), 1e-9)
        eval_x_grid = (2.0 * np.pi * eval_real_x / local_cell).astype(np.float32, copy=False)
        eval_y_grid = (2.0 * np.pi * eval_real_y / local_cell).astype(np.float32, copy=False)
        eval_z_grid = (2.0 * np.pi * eval_real_z / local_cell).astype(np.float32, copy=False)
        if str(structure.get("family", "")).lower() == "porous" and "scale" not in structure:
            structure = {**structure, "scale": 1.0 / local_cell}
    if structure.get("truss_shift"):
        from services.truss_chain import shear_coordinates
        eval_x_grid, eval_y_grid, eval_z_grid = shear_coordinates(
            eval_x_grid, eval_y_grid, eval_z_grid, structure["truss_shift"]
        )
    field_values, porous_label = _evaluate_structure_field(
        structure,
        eval_x_grid,
        eval_y_grid,
        eval_z_grid,
        eval_real_x,
        eval_real_y,
        eval_real_z,
        lengths,
        mask,
        compute_backend_preference,
        backend_reporter,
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
    morphology = normalized_tpms_morphology(structure)
    phase = normalized_tpms_solid_phase(structure)
    negative = bool(structure.get(NEGATIVE_GEOMETRY_KEY))
    field_values = np.asarray(field_values, dtype=np.float32)
    signed_field = None
    if active_fusion_tile_generator() is not None:
        kind = phase if morphology == TPMS_SOLID else morphology
        signed_field = _RUST_MERGE.fusion_component_signed(field_values, float(threshold), kind, negative)
    if signed_field is None:
        signed_field = morphology_signed_field(field_values, threshold_field, morphology, phase)
        if negative:
            signed_field = np.negative(signed_field, dtype=np.float32)
    return MergeFieldState(
        name=str(structure.get("name", structure.get("tpms", "Structure"))),
        family=str(structure.get("family", "tpms")),
        raw_field=field_values,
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
    return morphology_density_threshold(
        field_values,
        mask,
        float(structure.get("density", 30.0)),
        normalized_tpms_morphology(structure),
        normalized_tpms_solid_phase(structure),
    )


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


def _evaluate_merge_structure_batch(
    structures, x_grid, y_grid, z_grid, real_x, real_y, real_z,
    lengths, mask, compute_backend_preference,
) -> FusionStructureBatch:
    task = partial(
        _evaluate_merge_structure_task,
        grids=(x_grid, y_grid, z_grid),
        real_grids=(real_x, real_y, real_z),
        lengths=lengths,
        mask=mask,
        preference=compute_backend_preference,
    )
    return evaluate_fusion_structures(structures, x_grid.size, task)


def _evaluate_merge_structure_task(
    structure, *, grids, real_grids, lengths, mask, preference,
):
    backends: list[str] = []
    state = _evaluate_merge_structure(
        structure, *grids, *real_grids, lengths, mask,
        preference, backends.append,
    )
    return state, tuple(backends)


def _report_batch_backends(
    batch: FusionStructureBatch,
    reporter: Callable[[str], None] | None,
) -> None:
    for backend in batch.backends:
        _report_backend(reporter, backend)


def _record_fusion_batch(
    batch: FusionStructureBatch,
    profiler: GenerationPhaseProfiler | None,
) -> None:
    if profiler is None:
        return
    profiler.set(FUSION_STRUCTURE_WORKERS_PROFILE_KEY, batch.worker_count)
    profiler.set(FUSION_STRUCTURE_SECONDS_PROFILE_KEY, batch.elapsed_seconds)
    profiler.set(FUSION_STRUCTURE_TASK_SECONDS_PROFILE_KEY, batch.task_seconds)
    ratio = batch.task_seconds / max(batch.elapsed_seconds, 1e-9)
    profiler.set(FUSION_STRUCTURE_CONCURRENCY_PROFILE_KEY, ratio)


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
    coordinates_enabled: bool | None = None,
    fusion_arrangement: str | None = None,
    compute_backend_preference: str | None = None,
    backend_reporter: Callable[[str], None] | None = None,
    profiler: GenerationPhaseProfiler | None = None,
    existing_source: ExistingHybridSource | None = None,
    assembly_object_axes: tuple[np.ndarray, np.ndarray, np.ndarray] | None = None,
    assembly_feature_order: tuple[str, ...] | list[str] = (),
) -> tuple[np.ndarray, np.ndarray, np.ndarray, str, str, tuple[float, ...]]:
    if len(structures) < 2:
        raise ValueError(f"{mode} requires at least 2 structures.")

    source_index = next((index for index, item in enumerate(structures)
                         if item.get("family") == "existing"), 0)
    evaluated_structures = (
        [item for index, item in enumerate(structures) if index != source_index]
        if existing_source is not None else structures
    )
    batch = _evaluate_merge_structure_batch(
        evaluated_structures, eval_x_grid, eval_y_grid, eval_z_grid,
        eval_real_x, eval_real_y, eval_real_z, lengths, mask,
        compute_backend_preference,
    )
    structure_states = list(batch.states)
    if existing_source is not None:
        structure_states.insert(source_index, _existing_source_state(
            existing_source, structures[source_index],
            (eval_real_x, eval_real_y, eval_real_z),
        ))
    evaluated_axes = (eval_real_x, eval_real_y, eval_real_z)
    feature_order = tuple(assembly_feature_order)
    field_twist = "Twist" in feature_order and feature_order[-1] != "Twist"
    def axes_after_twist(feature: str):
        if field_twist and feature in feature_order and feature_order.index("Twist") < feature_order.index(feature):
            return assembly_object_axes or evaluated_axes
        return evaluated_axes

    gradient_axes = axes_after_twist("Gradient")
    merge_axes = axes_after_twist("Hybrid")
    structure_states = apply_advanced_gradients(
        structure_states, structures, gradient_axes, mask, axis,
    )
    _report_batch_backends(batch, backend_reporter)
    _record_fusion_batch(batch, profiler)
    if core_layer_structures_have_volumes(structures):
        return (*_build_physical_core_layer_volumes(
            structure_states, structures, merge_regions, eval_real_x, eval_real_y, eval_real_z, lengths,
            contact_aware=(
                coordinates_enabled is not None
                and fusion_arrangement != FUSION_ARRANGEMENT_NESTED
            ),
            arrangement=fusion_arrangement,
        ), ())
    if core_layer_structures_have_physical_ranges(structures):
        return (*_build_physical_core_layers(structure_states, structures, eval_real_x, eval_real_y, eval_real_z, lengths), ())
    merge_coordinate = build_merge_coordinate(axis, *merge_axes, lengths)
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
            real_x=merge_axes[0],
            real_y=merge_axes[1],
            real_z=merge_axes[2],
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
                    compute_backend_preference,
                    backend_reporter,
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
    signed_field = _sequential_signed_field(composite, structures)
    return (
        composite.raw_field.astype(np.float32, copy=False),
        composite.threshold.astype(np.float32, copy=False),
        signed_field.astype(np.float32, copy=False),
        description,
        "\n\n".join(equation_blocks),
        structure_thicknesses,
    )


def _existing_source_state(
    source: ExistingHybridSource, structure: dict[str, Any],
    coordinates: tuple[np.ndarray, np.ndarray, np.ndarray],
) -> MergeFieldState:
    if core_layer_structures_have_volumes([structure]):
        raw, threshold, signed = resample_existing_fields(source, structure, coordinates)
    else:
        from core.tiled_generation_context import tiled_generation_state

        tiled=tiled_generation_state()
        if tiled is not None:
            fields=tuple(value.volume.read(tiled.slices) if hasattr(value,"volume") else
                         value.read(tiled.slices) if hasattr(value,"read") else value[tiled.slices]
                         for value in (source.raw_field,source.threshold_field,source.signed_field))
            return MergeFieldState(name=source.name,family="existing",raw_field=fields[0],threshold=fields[1],signed_field=fields[2])
        if source.raw_field.shape != coordinates[0].shape:
            raise ValueError("Existing Hybrid source grid does not match the conversion grid.")
        raw, threshold, signed = source.raw_field, source.threshold_field, source.signed_field
    return MergeFieldState(
        name=source.name, family="existing",
        raw_field=raw, threshold=threshold, signed_field=signed,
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
    contact_aware: bool = False,
    arrangement: str | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, str, str]:
    composite = states[0]
    equation_blocks = []
    for index, right_state in enumerate(states[1:]):
        left_state = composite
        config = merge_regions[index] if index < len(merge_regions) else {}
        method = get_merge_method(str(config.get("method", "smoothstep")))
        params = {**method.default_parameters(), **config.get("parameters", {})}
        params = _nested_merge_parameters(params, method.key, config, arrangement)
        context = _physical_volume_merge_context(
            structures, index, real_x, real_y, real_z, lengths,
            len(states) - 1, contact_aware, arrangement,
        )
        params = fusion_contact_merge_parameters(method.key, params, context)
        composite = method.apply(left_state, right_state, context, params)
        if arrangement == FUSION_ARRANGEMENT_NESTED:
            composite = _nested_volume_owned_state(
                composite, left_state, right_state, structures, index, real_x, real_y, real_z,
            )
        equation_blocks.append(method.description_block(f"Merge Region {index + 1}", states[index].name, right_state.name, params))
    domain_mask = np.logical_or.reduce([core_layer_volume_mask(real_x, real_y, real_z, item) for item in structures])
    fields = None
    if active_fusion_tile_generator() is not None:
        kind = None
        if not composite.signed_field_authoritative and _has_shared_tpms_morphology(structures):
            morphology = normalized_tpms_morphology(structures[0])
            kind = normalized_tpms_solid_phase(structures[0]) if morphology == TPMS_SOLID else morphology
        fields = _RUST_MERGE.mask_fusion_fields(
            (composite.raw_field, composite.threshold, composite.as_signed()), domain_mask, kind,
        )
    if fields is None:
        composite.signed_field = _sequential_signed_field(composite, structures)
        fields = _mask_core_layer_composite(composite, domain_mask)
    raw, threshold, signed = fields
    return raw, threshold, signed, _core_layer_description(structures), "\n\n".join(equation_blocks)


def _nested_merge_parameters(
    params: dict[str, Any], method_key: str, config: dict[str, Any], arrangement: str | None,
) -> dict[str, Any]:
    if arrangement != FUSION_ARRANGEMENT_NESTED or method_key != FUSION_NESTED_MASKING_METHOD_KEY:
        return params
    provided = config.get("parameters", {}) or {}
    if FUSION_NESTED_PARTITION_CENTER_KEY in provided:
        return params
    adjusted = dict(params)
    adjusted[FUSION_NESTED_PARTITION_CENTER_KEY] = FUSION_NESTED_PARTITION_CENTER_DEFAULT
    return adjusted


def _physical_volume_merge_context(
    structures: list[dict[str, Any]], index: int, real_x: np.ndarray, real_y: np.ndarray,
    real_z: np.ndarray, lengths, count: int, contact_aware: bool, arrangement: str | None,
) -> MergeContext:
    if arrangement == FUSION_ARRANGEMENT_NESTED:
        return _nested_volume_merge_context(structures[index], real_x, real_y, real_z, lengths, index, count)
    if contact_aware:
        return build_fusion_volume_contact_context(
            structures[index], structures[index + 1], (real_x, real_y, real_z), _float3(lengths), index, count
        )
    return _core_layer_volume_merge_context(structures[index], real_x, real_y, real_z, lengths, index, count)


def _nested_volume_merge_context(
    structure: dict[str, Any], real_x: np.ndarray, real_y: np.ndarray,
    real_z: np.ndarray, lengths, index: int, count: int,
) -> MergeContext:
    return MergeContext(
        axis=FUSION_NESTED_MERGE_AXIS,
        coord=core_layer_volume_coordinate(real_x, real_y, real_z, structure),
        real_x=real_x, real_y=real_y, real_z=real_z, lengths=_float3(lengths),
        boundary_position=1.0, region_index=index, total_regions=count,
    )


def _nested_volume_owned_state(
    merged: MergeFieldState, left: MergeFieldState, right: MergeFieldState,
    structures: list[dict[str, Any]], index: int,
    real_x: np.ndarray, real_y: np.ndarray, real_z: np.ndarray,
) -> MergeFieldState:
    """Keep each Nested field inside its own height while blending on XY overlap."""
    left_mask = _combined_volume_mask(structures[:index + 1], real_x, real_y, real_z)
    right_mask = core_layer_volume_mask(real_x, real_y, real_z, structures[index + 1])
    raw = _owned_values(merged.raw_field, left.raw_field, right.raw_field, left_mask, right_mask)
    threshold = _owned_values(merged.threshold, left.threshold, right.threshold, left_mask, right_mask)
    signed = _owned_values(merged.as_signed(), left.as_signed(), right.as_signed(), left_mask, right_mask)
    return MergeFieldState(right.name, right.family, raw, threshold, signed, signed_field_authoritative=True)


def _combined_volume_mask(
    structures: list[dict[str, Any]], real_x: np.ndarray,
    real_y: np.ndarray, real_z: np.ndarray,
) -> np.ndarray:
    masks = [core_layer_volume_mask(real_x, real_y, real_z, item) for item in structures]
    return np.logical_or.reduce(masks)


def _owned_values(
    merged: np.ndarray, left: np.ndarray, right: np.ndarray,
    left_mask: np.ndarray, right_mask: np.ndarray,
) -> np.ndarray:
    native = _RUST_MERGE.merge_owned_values(merged, left, right, left_mask, right_mask)
    if native is not None:
        return native
    values = np.where(left_mask & ~right_mask, left, merged)
    values = np.where(right_mask & ~left_mask, right, values)
    return values.astype(np.float32, copy=False)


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


def _sequential_signed_field(state: MergeFieldState, structures: list[dict[str, Any]]) -> np.ndarray:
    """Apply one shared TPMS morphology after mathematical field blending."""
    if state.signed_field_authoritative:
        return state.as_signed()
    if not _has_shared_tpms_morphology(structures):
        return state.as_signed()
    values = structures[0]
    return morphology_signed_field(
        state.raw_field,
        state.threshold,
        normalized_tpms_morphology(values),
        normalized_tpms_solid_phase(values),
    )


def _has_shared_tpms_morphology(structures: list[dict[str, Any]]) -> bool:
    if not structures or any(str(item.get("family", "tpms")) != "tpms" for item in structures):
        return False
    morphologies = {normalized_tpms_morphology(item) for item in structures}
    phases = {normalized_tpms_solid_phase(item) for item in structures}
    return len(morphologies) == 1 and len(phases) == 1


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
