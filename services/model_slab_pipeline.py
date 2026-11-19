"""Generate lattice fields through bounded XYZ blocks.

Large requests retain exact surface blocks on temporary disk storage. Small
requests can use existing materialized and accelerated generation paths.
"""

from __future__ import annotations

from services.node_sphere_field import node_spheres_enabled, union_node_spheres
from services.periodic_display_lifecycle import prepare_periodic_display, finish_periodic_display

from concurrent.futures import ThreadPoolExecutor
from threading import local
from contextlib import nullcontext
from dataclasses import dataclass, replace
from time import perf_counter
from typing import Any, Callable

import numpy as np

from math import prod
from services.bounded_mesh_accumulator import accumulate_bounded_mesh
from services.streamed_threshold_sampling import pooled_partition_samples
from services.streamed_model_features import (
    has_streamed_features, prepare_partition_grid, feature_signed_field,
    transform_partition_vertices,
)
from services.model_service_shape_fields import _apply_twist

from core.analysis import MeshStats
from core.tpms_surface_mesh import extract_tpms_surface_mesh

from core.mesh_extraction_constants import (
    STREAMED_EXPORT_VERTEX_DECIMALS,
)
from services.cad_region_mapping import preserved_geometry_shell_field
from services.compute_backend_constants import (
    CPU_STREAMED_COMPUTE_BACKEND,
    RUST_STREAMED_COMPUTE_BACKEND,
)
from constants import MODEL_FIELD_BACKEND_CPU, MODEL_FIELD_BACKEND_RUST
from services.field_compute_backend import FieldComputeBackend
from services.field_compute_composition import DEFAULT_FIELD_COMPUTE_SELECTOR
from services.fdm_layer_quantizer import quantize_vertices_to_fdm_layers
from services.generation_phase_profiler import GenerationPhaseProfiler
from services.grid_partitioning import GridPartition
from services.gradient_density_field import (
    CartesianGradientParameters,
    GradientAxis,
    StreamedGradientThreshold,
    build_cartesian_gradient_signed_field,
    create_streamed_gradient_threshold,
    gradient_coordinate_bounds,
    merge_gradient_coordinate_bounds,
    resolve_gradient_axes,
    streamed_cartesian_gradient_parameters,
    streamed_gradient_field,
)
from services.gradient_parallel_policy import (
    gradient_parallel_workers,
    gradient_parallel_runtime,
    gradient_partition_target,
    record_parallel_workers,
)
from services.negative_geometry_constants import NEGATIVE_GEOMETRY_KEY
from services.negative_geometry_field import complement_signed_field
from services.model_evaluation_grid import build_evaluation_grid
from services.model_field_evaluator import FieldEvaluationInput, evaluate_model_field
from services.model_generation_context import ModelGenerationContext, build_model_generation_context
from services.model_service_shape_fields import _boundary_layer_padding
from services.model_grid_builder import ModelGrid
from services.model_lattice_evaluator import resolve_lattice_evaluator
from services.mesh_chunk import MeshChunk
from services.mesh_chunk_constants import MESH_CHUNK_VECTOR_SIZE
from services.mesh_chunk_progress import MeshChunkProgress
from services.mesh_edge_manifold import has_nonmanifold_edges
from services.preview_generation_policy import memory_optimized_preview_requested
from services.model_threshold_description import density_threshold_description
from services.model_result_assembler import ModelAssemblyInput, assemble_generated_model
from services.model_physical_thickness import physical_thickness_for_threshold, threshold_for_physical_thickness
from services.model_service_shape_fields import _gradient_coordinates
from services.model_service_constants import (
    CENTER_GAP_ENABLED_KEY,
    CENTER_GAP_MM_KEY,
    CENTER_GAP_THRESHOLD_KEY,
    FIELD_THICKNESS_KEY,
    PHYSICAL_THICKNESS_APPROXIMATE_PROFILE_KEY,
    PHYSICAL_THICKNESS_PROFILE_KEY,
    RETAIN_MESH_CHUNKS_KEY,
)
from services.model_service_constants import THICKNESS_CONTROL_MODE, THICKNESS_CONTROL_MODE_KEY
from services.model_service_fields import _raise_if_cancelled
from services.model_partition_plan import (
    ModelPartitionPlan as _PartitionPlan,
    build_model_partition_plan,
)
from services.streamed_mesh_geometry import (
    combine_mesh_chunks as _combine_mesh_chunks,
    mesh_stats as _stats,
    offset_chunk_faces as _offset_chunk_faces,
    surface_area as _surface_area,
)
from services.streamed_partition_geometry import (
    empty_field_view as _empty_field_view,
    owned_partition_slices as _owned_partition_slices,
    partition_model_grid as _partition_model_grid,
    partition_view_indices as _partition_view_indices,
    plan_bounds as _plan_bounds,
    threshold_partition_slices as _threshold_partition_slices,
)
from services.conical_support_base_section import accumulate_base_section, completed_base_section, tpms_has_nominal_base
from services.streamed_pipeline_models import (
    ChunkAccumulator as _ChunkAccumulator,
    ChunkedPartition as _ChunkedPartition,
    FullMeshAccumulator as _FullMeshAccumulator,
    FullPartitionResult as _FullPartitionResult,
    GradientSampleAccumulator as _GradientSampleAccumulator,
    GradientSamples as _GradientSamples,
    MeshAccumulation as _MeshAccumulation,
)
from services.partition_mesh_extractor import (
    crop_partition_surface,
    extract_partition_surface,
)
from services.reported_physical_thickness import representative_threshold
from services.streamed_mesh_stitcher import stitch_streamed_mesh
from services.surface_compute_backend import SurfaceComputeBackend
from services.surface_compute_request import SurfaceComputeRequest
from services.streamed_field_cache import CachedStreamedField, StreamedFieldCache
from services.streamed_field_cache_key import streamed_field_cache_namespace
from services.streamed_field_cache_policy import streamed_field_cache_limit_bytes
from services.streamed_generation_profile_constants import (
    GRADIENT_FIELD_SECONDS_KEY,
    GRADIENT_MESH_EXTRACT_SECONDS_KEY,
    GRADIENT_MESH_STITCH_SECONDS_KEY,
    GRADIENT_PROFILE_SECONDS_KEYS,
    GRADIENT_PROFILE_COUNTER_KEYS,
    GRADIENT_SAMPLE_CACHE_BYTES_KEY,
    GRADIENT_SAMPLE_CACHE_HITS_KEY,
    GRADIENT_SAMPLE_CACHE_MISSES_KEY,
    GRADIENT_SIGNED_SECONDS_KEY,
    GRADIENT_THRESHOLD_SECONDS_KEY,
    GRADIENT_VIEW_SECONDS_KEY,
    STREAM_FINALIZATION_SECONDS_KEY,
    STREAM_FIELD_CACHE_BYTES_KEY,
    STREAM_FIELD_CACHE_HITS_KEY,
    STREAM_FIELD_CACHE_MISSES_KEY,
    STREAM_PERSISTENT_CACHE_BYTES_KEY,
    STREAM_PERSISTENT_CACHE_HITS_KEY,
    STREAM_PERSISTENT_CACHE_MISSES_KEY,
    STREAM_MESH_SECONDS_KEY,
    STREAM_PLAN_SECONDS_KEY,
    STREAM_THRESHOLD_SECONDS_KEY,
    STREAM_TOTAL_SECONDS_KEY,
)
from services.persistent_gradient_sample_cache import (
    PersistentGradientSamples,
    load_gradient_samples,
    store_gradient_samples,
)
from services.persistent_streamed_field_store import (
    PERSISTENT_STREAMED_FIELD_STORE,
)
from services.tpms_morphology import (
    is_zero_thickness_tpms_surface,
    morphology_density_threshold,
    morphology_signed_field,
    normalized_tpms_morphology,
    normalized_tpms_solid_phase,
)

# Modes whose scalar field is a pure per-voxel function and therefore safe to
# evaluate partition-by-partition without global context.
_STREAMABLE_MODES = {"Normal", "TPMS", "Lattice", "Wall Layers", "Gradient"}
_DENSITY_GRADIENT_MODE = "density"
_PARTITION_FIELD_STATE = local()

# Approximate sample budget for the global density-threshold pass.
_THRESHOLD_SAMPLE_BUDGET = 5_000_000

MeshChunkHandler = Callable[[np.ndarray, np.ndarray], None]
StreamedThreshold = float | StreamedGradientThreshold
MeshChunkProgressReporter = Callable[[MeshChunkProgress], None]


def warm_field_compute_backends() -> tuple[str, ...]:
    """Warm optional GPU backends without disabling the CPU fallback."""
    return DEFAULT_FIELD_COMPUTE_SELECTOR.warmup()


def streaming_supported(mode: str, values: dict[str, Any]) -> bool:
    """Return True when *mode*/*values* are handled by the streamed engine."""
    if mode not in _STREAMABLE_MODES:
        return False
    for blocker in (
        "wall_layers_enabled",
    ):
        if values.get(blocker):
            return False
    if mode == "Gradient":
        return _gradient_streaming_supported(values)
    control_mode = str(values.get(THICKNESS_CONTROL_MODE_KEY, "density"))
    if control_mode == THICKNESS_CONTROL_MODE:
        return FIELD_THICKNESS_KEY in values
    return "density" in values


def _gradient_streaming_supported(values: dict[str, Any]) -> bool:
    if str(values.get("gradient_mode", _DENSITY_GRADIENT_MODE)) != _DENSITY_GRADIENT_MODE:
        return False
    if values.get(CENTER_GAP_ENABLED_KEY):
        return False
    return not (
        values.get("gradient_helical_enabled")
        and values.get("gradient_helical_soft")
    )


def generate_model_streamed(
    mode: str,
    values: dict[str, Any],
    context: ModelGenerationContext,
    resolution: Any,
    cancel_check: Any | None,
    is_preview: bool,
    *,
    slab_target_voxels: int = 8_000_000,
    stage_reporter: Callable[[str], None] | None = None,
    mesh_chunk_reporter: MeshChunkProgressReporter | None = None,
) -> Any:
    """Generate a model through bounded XYZ grid partitions."""
    t_total = perf_counter()
    profiler = GenerationPhaseProfiler()
    _initialize_gradient_profile(mode, profiler)
    stage_started = perf_counter()
    plan = _build_generation_plan(
        mode, values, context, resolution, slab_target_voxels, is_preview,
    )
    plan_seconds = perf_counter() - stage_started
    lattice_family = str(values.get("lattice_family", "tpms"))
    lattice_eval = resolve_lattice_evaluator(lattice_family)
    compute_backend = DEFAULT_FIELD_COMPUTE_SELECTOR.select(
        mode, values, lattice_family,
    ).backend
    bounded = prod(int(n) for n in plan.point_counts) > int(slab_target_voxels)
    zero_surface = is_zero_thickness_tpms_surface(values)
    if has_streamed_features(values) or bounded or zero_surface:
        compute_backend = None
    field_cache = _generation_field_cache(mode, values, plan)

    try:
        stage_started = perf_counter()
        density_pct = float(values.get("density", 0.0) or 0.0)
        threshold = _streamed_outer_threshold(
            mode, values, lattice_family, lattice_eval, context, plan, density_pct,
            cancel_check, stage_reporter, compute_backend, field_cache, profiler,
        )
        physical_thickness = _streamed_outer_thickness(
            mode, values, lattice_family, lattice_eval, context, plan, threshold,
            cancel_check, stage_reporter, compute_backend, field_cache, profiler,
        )
        gap_threshold = _streamed_gap_threshold(values, threshold, physical_thickness)
        if gap_threshold is not None:
            values[CENTER_GAP_THRESHOLD_KEY] = gap_threshold

        threshold_seconds = perf_counter() - stage_started
        periodic_display = prepare_periodic_display(mode, values, plan, threshold, mesh_chunk_reporter)
        stage_started = perf_counter()
        if bounded or zero_surface:
            mesh = accumulate_bounded_mesh(
                plan,
                lambda partition: _chunked_partition(
                    mode, values, lattice_family, lattice_eval, context, plan,
                    threshold, gap_threshold, None, partition, field_cache, profiler,
                ),
                stage_reporter, cancel_check, not is_preview, zero_surface, mesh_chunk_reporter,
                block_point_target=slab_target_voxels, profiler=profiler,
            )
            mesh = replace(mesh, field_view=_final_field_view(
                mesh.field_view, threshold, values, plan, context, profiler,
            ))
        elif _retain_mesh_chunks(values) or mesh_chunk_reporter is not None:
            mesh = _stream_chunked_mesh(
                mode, values, lattice_family, lattice_eval, context, plan, threshold,
                gap_threshold, cancel_check, stage_reporter, compute_backend,
                mesh_chunk_reporter, include_surface_area=not is_preview,
                field_cache=field_cache, profiler=profiler,
            )
        else:
            mesh = _stream_mesh(
                mode, values, lattice_family, lattice_eval, context, plan, threshold,
                gap_threshold, cancel_check, stage_reporter, compute_backend,
                field_cache, profiler,
            )
        if zero_surface:
            mesh = replace(mesh, stats=MeshStats(0.0, 1.0, 0.0, mesh.stats.surface_area))
        mesh_seconds = perf_counter() - stage_started
        _report_stage(stage_reporter, "stream finalization")
        finalization_started = perf_counter()
        timings = {
            STREAM_TOTAL_SECONDS_KEY: perf_counter() - t_total,
            STREAM_PLAN_SECONDS_KEY: plan_seconds,
            STREAM_THRESHOLD_SECONDS_KEY: threshold_seconds,
            STREAM_MESH_SECONDS_KEY: mesh_seconds,
            STREAM_FIELD_CACHE_BYTES_KEY: field_cache.stored_bytes,
            "stream_field_cache_spilled_count": field_cache.spilled_count,
            "stream_field_cache_spilled_bytes": field_cache.spilled_bytes,
            "stream_field_cache_ram_bytes": field_cache.peak_ram_bytes,
            STREAM_FIELD_CACHE_HITS_KEY: field_cache.hits,
            STREAM_FIELD_CACHE_MISSES_KEY: field_cache.misses,
            STREAM_PERSISTENT_CACHE_HITS_KEY: field_cache.persistent_hits,
            STREAM_PERSISTENT_CACHE_MISSES_KEY: field_cache.persistent_misses,
            STREAM_PERSISTENT_CACHE_BYTES_KEY: PERSISTENT_STREAMED_FIELD_STORE.stored_bytes,
            "field_backend": mesh.compute_backend,
            "generation_blocks": len(plan.partitions),
            "generation_grid_points": prod(int(n) for n in plan.point_counts),
            "generation_block_point_target": int(slab_target_voxels),
            "generation_disk_backed": bounded,
            PHYSICAL_THICKNESS_PROFILE_KEY: physical_thickness,
            PHYSICAL_THICKNESS_APPROXIMATE_PROFILE_KEY: True,
        }
        timings.update(profiler.snapshot())

        model = assemble_generated_model(ModelAssemblyInput(
            mode=mode,
            values=values,
            vertices=mesh.vertices,
            faces=mesh.faces,
            stats=mesh.stats,
            thickness_field=_assembled_thickness_field(threshold, mesh.field_view),
            visualization_field=mesh.field_view,
            visualization_label="Density Gradient",
            description=_streamed_description(values, density_pct, threshold, lattice_family),
            timings=timings,
            sandwich_enabled=context.sandwich_enabled,
            sandwich_thickness=context.sandwich_thickness,
            sandwich_panel_visual_scalar=None,
            wall_layer_parts=None,
            mesh_points=resolution.mesh_points,
            mesh_spacing_mm=resolution.mesh_spacing_mm,
            dims=plan.dims,
            point_counts=plan.point_counts,
            point_budget=resolution.point_budget,
            real_x=plan.x_mm,
            real_y=plan.y_mm,
            real_z=plan.z_mm,
            field_values=mesh.field_view,
            mesh_chunks=mesh.mesh_chunks,
        ))
        model.display_mesh = mesh.display_mesh
        model.tpms_support_section = mesh.tpms_support_section
        finish_periodic_display(periodic_display, model, stage_reporter, cancel_check)
        if model.display_mesh is not None:
            vertices = transform_partition_vertices(model.display_mesh.vertices, values, context)
            model.display_mesh = MeshChunk(quantize_vertices_to_fdm_layers(vertices, values), model.display_mesh.faces)
        _finalize_stream_profile(model, t_total, finalization_started)
        _report_stage(stage_reporter, "completed")
        return model
    finally:
        field_cache.close()



def _finalize_stream_profile(model, total_started, finalization_started) -> None:
    model.profile[STREAM_FINALIZATION_SECONDS_KEY] = (
        perf_counter() - finalization_started
    )
    model.profile[STREAM_TOTAL_SECONDS_KEY] = perf_counter() - total_started


def _initialize_gradient_profile(
    mode: str,
    profiler: GenerationPhaseProfiler,
) -> None:
    if mode != "Gradient":
        return
    for key in GRADIENT_PROFILE_SECONDS_KEYS:
        profiler.set(key, 0.0)
    for key in GRADIENT_PROFILE_COUNTER_KEYS:
        profiler.set(key, 0.0)


def _assembled_thickness_field(
    threshold: StreamedThreshold,
    field_view: np.ndarray,
) -> float | np.ndarray:
    if isinstance(threshold, StreamedGradientThreshold):
        return field_view
    return float(threshold)


def stream_model_mesh_chunks(
    mode: str,
    values: dict[str, Any],
    context: ModelGenerationContext,
    resolution: Any,
    chunk_handler: MeshChunkHandler,
    cancel_check: Any | None,
    *,
    slab_target_voxels: int = 8_000_000,
    stage_reporter: Callable[[str], None] | None = None,
) -> int:
    """Emit an exact surface mesh one XYZ partition row at a time."""
    plan = _build_plan(values, context, resolution, slab_target_voxels)
    state = _stream_state(mode, values, context, plan, cancel_check, stage_reporter)
    return _emit_mesh_chunks(
        mode, values, context, plan, state, chunk_handler,
        cancel_check, stage_reporter,
    )


@dataclass(frozen=True)
class _StreamState:
    family: str
    evaluator: Any
    threshold: StreamedThreshold
    gap_threshold: float | None
    compute_backend: FieldComputeBackend | None


def _stream_state(
    mode, values, context, plan, cancel_check, stage_reporter,
) -> _StreamState:
    family = str(values.get("lattice_family", "tpms"))
    evaluator = resolve_lattice_evaluator(family)
    compute_backend = DEFAULT_FIELD_COMPUTE_SELECTOR.select(
        mode, values, family,
    ).backend
    if has_streamed_features(values) or is_zero_thickness_tpms_surface(values):
        compute_backend = None
    threshold = _streamed_outer_threshold(
        mode, values, family, evaluator, context, plan,
        float(values.get("density", 0.0) or 0.0), cancel_check,
        stage_reporter, compute_backend,
    )
    thickness = _streamed_outer_thickness(
        mode, values, family, evaluator, context, plan, threshold,
        cancel_check, stage_reporter, compute_backend,
    )
    gap = _streamed_gap_threshold(values, threshold, thickness)
    return _StreamState(family, evaluator, threshold, gap, compute_backend)


def _emit_mesh_chunks(
    mode, values, context, plan, state, handler, cancel_check, stage_reporter,
) -> int:
    face_count = 0
    for partition in plan.partitions:
        _report_stage(stage_reporter, _partition_stage("stream export brick", partition))
        vertices, faces = _export_partition(
            mode, values, context, plan, state, partition,
        )
        _raise_if_cancelled(cancel_check)
        if len(faces):
            handler(vertices, faces)
            face_count += len(faces)
    _report_stage(stage_reporter, "completed")
    return face_count


def _export_partition(
    mode, values, context, plan, state, partition,
) -> tuple[np.ndarray, np.ndarray]:
    result = _chunked_partition(
        mode, values, state.family, state.evaluator, context, plan,
        state.threshold, state.gap_threshold, state.compute_backend, partition,
    )
    if result.chunk is None:
        return np.empty((0, 3), np.float32), np.empty((0, 3), np.int32)
    vertices = np.round(result.chunk.vertices, STREAMED_EXPORT_VERTEX_DECIMALS)
    return vertices.astype(np.float32, copy=False), result.chunk.faces[:, (0, 2, 1)]


def _plan_axes(plan):
    return plan.x_mm, plan.y_mm, plan.z_mm


def _partition_stage(prefix: str, partition: GridPartition) -> str:
    return f"{prefix} {partition.index + 1}/{partition.total}"


def _streamed_outer_threshold(
    mode: str, values: dict[str, Any], family: str, evaluator: Any,
    context: ModelGenerationContext, plan: _PartitionPlan, density: float, cancel_check: Any,
    stage_reporter: Callable[[str], None] | None = None,
    compute_backend: FieldComputeBackend | None = None,
    field_cache: StreamedFieldCache | None = None,
    profiler: GenerationPhaseProfiler | None = None,
) -> StreamedThreshold:
    if is_zero_thickness_tpms_surface(values):
        return 0.0
    if mode == "Gradient":
        return _streamed_gradient_threshold(
            mode, values, family, evaluator, context, plan,
            cancel_check, stage_reporter, compute_backend, field_cache,
            profiler,
        )
    if str(values.get(THICKNESS_CONTROL_MODE_KEY, "density")) != THICKNESS_CONTROL_MODE:
        return _global_density_threshold(
            mode, values, family, evaluator, context, plan, density,
            cancel_check, stage_reporter, compute_backend, field_cache,
            profiler,
        )
    partition = _central_partition(plan)
    grid = _feature_partition_grid(plan, context, partition, values)
    field, used_accelerator = _accelerated_field(
        mode, values, family, evaluator, context, grid, compute_backend,
    )
    _cache_field(field_cache, partition, grid, field, used_accelerator)
    target = float(values.get(FIELD_THICKNESS_KEY, 0.0) or 0.0)
    return threshold_for_physical_thickness(field, grid.mask, grid.real_x, grid.real_y, grid.real_z, target)


def _streamed_outer_thickness(
    mode: str, values: dict[str, Any], family: str, evaluator: Any,
    context: ModelGenerationContext, plan: _PartitionPlan, threshold: StreamedThreshold,
    cancel_check: Any = None,
    stage_reporter: Callable[[str], None] | None = None,
    compute_backend: FieldComputeBackend | None = None,
    field_cache: StreamedFieldCache | None = None,
    profiler: GenerationPhaseProfiler | None = None,
) -> float:
    if is_zero_thickness_tpms_surface(values):
        return 0.0
    _report_stage(stage_reporter, "stream thickness estimate")
    _raise_if_cancelled(cancel_check)
    partition = _central_partition(plan)
    grid, field = _thickness_partition_field(
        mode, values, family, evaluator, context, plan, partition, field_cache,
    )
    threshold_value = _representative_streamed_threshold(threshold, values, grid, context)
    result = physical_thickness_for_threshold(
        field, grid.mask, grid.real_x, grid.real_y, grid.real_z, threshold_value
    )
    _raise_if_cancelled(cancel_check)
    return result


def _thickness_partition_field(
    mode, values, family, evaluator, context, plan, partition, field_cache,
):
    """Return the central field reused by physical-thickness reporting."""
    cached = field_cache.peek(partition.index, borrow=True) if field_cache is not None else None
    grid = _cached_or_new_grid(cached, plan, context, partition, values)
    if cached is not None:
        return grid, cached.values
    return grid, _partition_field(mode, values, family, evaluator, context, grid)


def _representative_streamed_threshold(
    threshold: StreamedThreshold,
    values: dict[str, Any],
    grid: ModelGrid,
    context: ModelGenerationContext,
) -> float:
    resolved = _resolved_threshold(threshold, values, grid, context)
    return representative_threshold(resolved, grid.mask)


def _central_partition(plan: _PartitionPlan) -> GridPartition:
    target = tuple(max((count - 1) // 2, 0) for count in plan.partitions[0].counts)
    nx, ny, _ = plan.partitions[0].counts
    return plan.partitions[(target[2] * ny + target[1]) * nx + target[0]]


def _streamed_gap_threshold(values: dict[str, Any], threshold: StreamedThreshold, thickness: float) -> float | None:
    if not values.get(CENTER_GAP_ENABLED_KEY):
        return None
    if isinstance(threshold, StreamedGradientThreshold):
        raise ValueError("Centered gap is not supported by streamed Gradient generation.")
    gap = max(float(values.get(CENTER_GAP_MM_KEY, 0.0) or 0.0), 0.0)
    if gap >= thickness:
        raise ValueError(f"Gap ({gap:.3g} mm) must be smaller than TPMS thickness ({thickness:.3g} mm).")
    return threshold * gap / max(thickness, 1e-9)


def _streamed_description(
    values: dict[str, Any],
    density: float,
    threshold: StreamedThreshold,
    family: str,
) -> str:
    if isinstance(threshold, StreamedGradientThreshold):
        return threshold.description
    if str(values.get(THICKNESS_CONTROL_MODE_KEY, "density")) == THICKNESS_CONTROL_MODE:
        base = f"thickness~{float(values.get(FIELD_THICKNESS_KEY, 0.0) or 0.0):.3g} mm"
    else:
        base = density_threshold_description(density, threshold, family)
    gap = float(values.get(CENTER_GAP_MM_KEY, 0.0) or 0.0)
    return f"{base} | centered gap={gap:.3g} mm" if values.get(CENTER_GAP_ENABLED_KEY) else base


def _build_plan(values: dict[str, Any], context: ModelGenerationContext, resolution: Any, slab_target_voxels: int) -> _PartitionPlan:
    return build_model_partition_plan(
        values, context, resolution, slab_target_voxels,
    )


def _build_generation_plan(
    mode, values, context, resolution, target_voxels, is_preview,
) -> _PartitionPlan:
    initial = _build_plan(values, context, resolution, target_voxels)
    total_voxels = int(np.prod(initial.point_counts))
    target = gradient_partition_target(
        mode, target_voxels, total_voxels, is_preview,
    )
    if target == int(target_voxels):
        return initial
    return _build_plan(values, context, resolution, target)


def _generation_field_cache(
    mode: str,
    values: dict[str, Any],
    plan: _PartitionPlan,
) -> StreamedFieldCache:
    namespace = streamed_field_cache_namespace(
        mode,
        values,
        _plan_axes(plan),
        (plan.partitions[0].bounds, plan.partitions[-1].bounds, plan.partitions[0].counts),
    )
    return StreamedFieldCache(
        streamed_field_cache_limit_bytes(), namespace,
    )


def _retain_mesh_chunks(values: dict[str, Any]) -> bool:
    return bool(
        memory_optimized_preview_requested(values)
        or values.get(RETAIN_MESH_CHUNKS_KEY)
    )


def _partition_field(mode: str, values: dict[str, Any], lattice_family: str, lattice_eval: Any, context: ModelGenerationContext, grid: ModelGrid) -> np.ndarray:
    evaluation_grid = build_evaluation_grid(values, context, grid, _apply_twist)
    result = evaluate_model_field(FieldEvaluationInput(
        mode=mode,
        values=values,
        lattice_family=lattice_family,
        lattice_eval=lattice_eval,
        eval_x_grid=evaluation_grid.eval_x_grid,
        eval_y_grid=evaluation_grid.eval_y_grid,
        eval_z_grid=evaluation_grid.eval_z_grid,
        eval_real_x=evaluation_grid.eval_real_x,
        eval_real_y=evaluation_grid.eval_real_y,
        eval_real_z=evaluation_grid.eval_real_z,
        real_x=grid.real_x,
        real_y=grid.real_y,
        real_z=grid.real_z,
        lengths=list(context.lengths),
        mask=grid.mask,
    ))
    _PARTITION_FIELD_STATE.backend = result.backend
    return np.asarray(result.field_values, dtype=np.float32)


def _partition_field_with_backend(
    mode, values, family, evaluator, context, grid,
) -> tuple[np.ndarray, bool]:
    _PARTITION_FIELD_STATE.backend = MODEL_FIELD_BACKEND_CPU
    field = _partition_field(mode, values, family, evaluator, context, grid)
    used_rust = _PARTITION_FIELD_STATE.backend == MODEL_FIELD_BACKEND_RUST
    return field, used_rust


def _feature_partition_grid(plan, context, partition, values):
    grid_context = replace(context, boundary_type="Cuboid") if context.sandwich_enabled or any(context.boundary_layer_pad) else context
    return prepare_partition_grid(
        _partition_model_grid(plan, grid_context, partition), context, values,
    )


def _streamed_gradient_threshold(
    mode, values, family, evaluator, context, plan,
    cancel_check, stage_reporter, compute_backend, field_cache=None,
    profiler=None,
) -> StreamedGradientThreshold:
    sampled = _sample_streamed_gradient(
        mode, values, family, evaluator, context, plan,
        cancel_check, stage_reporter, compute_backend, field_cache, profiler,
    )
    _report_stage(stage_reporter, "stream threshold reduction")
    _raise_if_cancelled(cancel_check)
    with _profile_measure(profiler, GRADIENT_THRESHOLD_SECONDS_KEY):
        return create_streamed_gradient_threshold(
            values, sampled.axes, sampled.values, sampled.bounds,
            normalized_tpms_morphology(values), normalized_tpms_solid_phase(values),
        )


def _sample_streamed_gradient(
    mode, values, family, evaluator, context, plan,
    cancel_check, stage_reporter, compute_backend, field_cache=None,
    profiler=None,
) -> _GradientSamples:
    cached = load_gradient_samples(
        field_cache.namespace if field_cache is not None else None,
        values,
    )
    if cached is not None:
        _record_gradient_sample_cache(profiler, cached, True)
        axes = _cached_gradient_axes(values, context, plan, field_cache)
        return _GradientSamples(cached.values, axes, cached.bounds)
    _record_gradient_sample_cache(profiler, None, False)
    budget = max(1, _THRESHOLD_SAMPLE_BUDGET // max(len(plan.partitions), 1))
    accumulator = _GradientSampleAccumulator([], {})
    for partition in plan.partitions:
        _append_gradient_sample(
            accumulator, mode, values, family, evaluator, context, plan,
            cancel_check, stage_reporter, compute_backend,
            partition, budget, field_cache, profiler,
        )
    result = _GradientSamples(
        _pooled_samples(accumulator.samples), accumulator.axes, accumulator.bounds,
    )
    store_gradient_samples(
        field_cache.namespace if field_cache is not None else None,
        values,
        PersistentGradientSamples(result.values, result.bounds),
    )
    return result


def _cached_gradient_axes(
    values, context, plan, field_cache,
) -> tuple[GradientAxis, ...]:
    partition = _central_partition(plan)
    cached = (
        field_cache.peek(partition.index, borrow=True)
        if field_cache is not None else None
    )
    grid = _cached_or_new_grid(cached, plan, context, partition, values)
    return resolve_gradient_axes(
        values, grid.real_x, grid.real_y, grid.real_z,
        plan.lengths, _gradient_coordinates,
    )


def _record_gradient_sample_cache(
    profiler: GenerationPhaseProfiler | None,
    cached: PersistentGradientSamples | None,
    hit: bool,
) -> None:
    if profiler is None:
        return
    profiler.add(
        GRADIENT_SAMPLE_CACHE_HITS_KEY if hit
        else GRADIENT_SAMPLE_CACHE_MISSES_KEY,
        1.0,
    )
    profiler.set(
        GRADIENT_SAMPLE_CACHE_BYTES_KEY,
        float(cached.values.nbytes) if cached is not None else 0.0,
    )


def _append_gradient_sample(
    accumulator, mode, values, family, evaluator, context, plan,
    cancel_check, stage_reporter, compute_backend,
    partition, budget, field_cache=None, profiler=None,
) -> None:
    _report_stage(stage_reporter, _partition_stage("stream gradient brick", partition))
    _raise_if_cancelled(cancel_check)
    grid, field = _threshold_partition_field(
        mode, values, family, evaluator, context, plan, partition,
        compute_backend, field_cache, profiler,
    )
    axes = resolve_gradient_axes(
        values, grid.real_x, grid.real_y, grid.real_z,
        plan.lengths, _gradient_coordinates,
    )
    accumulator.axes = axes
    accumulator.bounds = merge_gradient_coordinate_bounds(
        accumulator.bounds, gradient_coordinate_bounds(axes),
    )
    accumulator.samples.append(
        _owned_field_sample(field, grid.mask, plan, partition, budget),
    )


def _threshold_partition_field(
    mode, values, family, evaluator, context, plan, partition,
    compute_backend, field_cache, profiler,
) -> tuple[ModelGrid, np.ndarray]:
    cached = _take_cached_field(field_cache, partition)
    grid = _cached_or_new_grid(cached, plan, context, partition, values)
    if cached is not None:
        return grid, cached.values
    active_profiler = profiler if mode == "Gradient" else None
    with _profile_measure(active_profiler, GRADIENT_FIELD_SECONDS_KEY):
        field, accelerated = _accelerated_field(
            mode, values, family, evaluator, context, grid, compute_backend,
        )
    _cache_field(field_cache, partition, grid, field, accelerated)
    return grid, field


def _profile_measure(
    profiler: GenerationPhaseProfiler | None,
    key: str,
):
    return nullcontext() if profiler is None else profiler.measure(key)


def _owned_field_sample(
    field: np.ndarray,
    mask: np.ndarray,
    plan: _PartitionPlan,
    partition: GridPartition,
    budget: int,
) -> np.ndarray:
    owned = _owned_partition_slices(plan, partition)
    valid = field[owned][mask[owned]]
    stride = max(1, valid.size // max(int(budget), 1))
    return valid[::stride].astype(np.float32, copy=False)


def _pooled_samples(samples: list[np.ndarray]) -> np.ndarray:
    populated = [sample for sample in samples if sample.size]
    if not populated:
        raise ValueError("Boundary mask contains no valid voxels.")
    return np.concatenate(populated)


def _global_density_threshold(
    mode, values, lattice_family, lattice_eval, context, plan, density_pct,
    cancel_check, stage_reporter=None, compute_backend=None, field_cache=None,
    profiler=None,
) -> float:
    """Approximate the global |field| percentile from sampled partitions."""
    if density_pct <= 0 or density_pct >= 100:
        raise ValueError("Relative density must be between 0 and 100.")
    samples = pooled_partition_samples(
        plan.partitions, _THRESHOLD_SAMPLE_BUDGET,
        lambda partition: _threshold_partition_field(
            mode, values, lattice_family, lattice_eval, context, plan,
            partition, compute_backend, field_cache, profiler,
        ),
        lambda partition: _threshold_partition_slices(plan, partition),
        compute_backend, cancel_check,
        lambda partition: _report_stage(stage_reporter, _partition_stage("stream threshold brick", partition)),
    )
    if not samples:
        raise ValueError("Boundary mask contains no valid voxels.")
    pooled = np.concatenate(samples)
    mask = np.ones(pooled.shape, dtype=bool)
    _report_stage(stage_reporter, "stream threshold reduction")
    return morphology_density_threshold(
        pooled,
        mask,
        density_pct,
        normalized_tpms_morphology(values),
        normalized_tpms_solid_phase(values),
    )


def _stream_mesh(
    mode, values, lattice_family, lattice_eval, context, plan, threshold,
    gap_threshold, cancel_check, stage_reporter=None, compute_backend=None,
    field_cache=None, profiler=None,
) -> _MeshAccumulation:
    profiler = profiler if mode == "Gradient" else None
    workers = gradient_parallel_workers(mode, len(plan.partitions))
    record_parallel_workers(profiler, workers)
    results = _full_partition_results(
        mode, values, lattice_family, lattice_eval, context, plan, threshold,
        gap_threshold, compute_backend, field_cache, profiler, workers,
    )
    accumulator = _FullMeshAccumulator([], [], _empty_field_view(plan))
    for partition, result in zip(plan.partitions, results):
        _report_stage(stage_reporter, _partition_stage("stream mesh brick", partition))
        _raise_if_cancelled(cancel_check)
        _accumulate_full_partition(accumulator, result, plan, partition)
    return _finalize_full_mesh(
        accumulator, threshold, values, plan, context,
        compute_backend, profiler,
    )


def _full_partition_results(
    mode, values, family, evaluator, context, plan, threshold,
    gap_threshold, compute_backend, field_cache, profiler, workers,
) -> tuple[_FullPartitionResult, ...]:
    def generate(partition):
        return _full_partition(
            mode, values, family, evaluator, context, plan, threshold,
            gap_threshold, compute_backend, partition, field_cache, profiler,
        )

    results = _ordered_parallel_map(generate, plan.partitions, workers)
    if not _surface_batch_fell_back(compute_backend, results, plan):
        return results
    fallback = _ordered_parallel_map(
        lambda partition: _full_partition(
            mode, values, family, evaluator, context, plan, threshold,
            gap_threshold, None, partition, field_cache, profiler,
        ),
        plan.partitions,
        workers,
    )
    return _force_cpu_results(fallback)


def _full_partition(
    mode, values, family, evaluator, context, plan, threshold,
    gap_threshold, compute_backend, partition, field_cache, profiler,
) -> _FullPartitionResult:
    cached = _take_cached_field(field_cache, partition)
    grid = _cached_or_new_grid(cached, plan, context, partition, values)
    gpu_result = _gpu_chunked_partition(
        compute_backend, grid, plan, values, partition,
        threshold, gap_threshold, profiler,
    )
    if gpu_result is not None:
        return _full_result_from_gpu(gpu_result)
    surface_fallback = isinstance(compute_backend, SurfaceComputeBackend)
    field, signed, accelerated = _accelerated_signed_field(
        mode, values, family, evaluator, context, grid, threshold,
        gap_threshold, None if surface_fallback else compute_backend,
        cached, profiler,
    )
    accelerated = accelerated and not surface_fallback
    with _profile_measure(profiler, GRADIENT_MESH_EXTRACT_SECONDS_KEY):
        vertices, faces = extract_partition_surface(
            signed, grid, _plan_axes(plan), partition,
        )
    vertices = transform_partition_vertices(vertices, values, context)
    chunk = MeshChunk(vertices, faces) if len(faces) else None
    cpu_result = _cpu_chunked_result(
        chunk, _partition_view_field(field, threshold), signed,
        grid.mask, plan, partition, accelerated, capture_base=tpms_has_nominal_base(values),
    )
    return _full_result_from_gpu(cpu_result)


def _full_result_from_gpu(result: _ChunkedPartition) -> _FullPartitionResult:
    vertices = (
        result.chunk.vertices if result.chunk is not None
        else np.empty((0, 3), dtype=np.float32)
    )
    faces = (
        result.chunk.faces if result.chunk is not None
        else np.empty((0, 3), dtype=np.int32)
    )
    return _FullPartitionResult(
        vertices, faces, result.field_sample, result.output_indices,
        result.solid_count, result.total_valid, result.used_accelerator,
        result.tpms_support_section,
    )


def _accumulate_full_partition(
    accumulator, result, plan, partition,
) -> None:
    if len(result.vertices):
        accumulator.vertices.append(result.vertices)
        accumulator.faces.append(result.faces + accumulator.vertex_offset)
        accumulator.vertex_offset += len(result.vertices)
    accumulator.solid_count += result.solid_count
    accumulator.total_valid += result.total_valid
    accumulator.accelerator_fallback |= not result.used_accelerator
    accumulator.tpms_support_section = accumulate_base_section(
        accumulator.tpms_support_section, result.tpms_support_section, plan.point_counts, partition.bounds,
    )
    if result.field_sample is not None:
        accumulator.field_view[np.ix_(*result.output_indices)] = (
            result.field_sample
        )


def _finalize_full_mesh(
    accumulator, threshold, values, plan, context,
    compute_backend, profiler,
) -> _MeshAccumulation:
    vertices, faces = _combined_full_mesh(accumulator)
    with _profile_measure(profiler, GRADIENT_MESH_STITCH_SECONDS_KEY):
        vertices, faces = stitch_streamed_mesh(
            vertices, faces, _minimum_plan_spacing(plan),
        )
    vertices = quantize_vertices_to_fdm_layers(vertices, values)
    area = _surface_area(vertices, faces) if len(faces) else 0.0
    stats = _stats(
        accumulator.solid_count, accumulator.total_valid, area, plan,
    )
    view = _final_field_view(
        accumulator.field_view, threshold, values, plan, context, profiler,
    )
    label = _compute_label(compute_backend)
    if accumulator.accelerator_fallback:
        label = CPU_STREAMED_COMPUTE_BACKEND
    return _MeshAccumulation(vertices, faces, stats, view, label, (),
                             tpms_support_section=completed_base_section(accumulator.tpms_support_section))


def _combined_full_mesh(accumulator) -> tuple[np.ndarray, np.ndarray]:
    vertices = (
        np.concatenate(accumulator.vertices)
        if accumulator.vertices else np.empty((0, 3), dtype=np.float32)
    )
    faces = (
        np.concatenate(accumulator.faces)
        if accumulator.faces else np.empty((0, 3), dtype=np.int32)
    )
    return vertices, faces


def _stream_chunked_mesh(
    mode, values, family, evaluator, context, plan, threshold,
    gap_threshold, cancel_check, stage_reporter=None, compute_backend=None,
    mesh_chunk_reporter=None,
    include_surface_area=True,
    field_cache=None,
    profiler=None,
) -> _MeshAccumulation:
    profiler = profiler if mode == "Gradient" else None
    accumulator = _ChunkAccumulator(
        [], [], _empty_field_view(plan),
    )
    workers = gradient_parallel_workers(mode, len(plan.partitions))
    record_parallel_workers(profiler, workers)
    results = _chunked_partition_results(
        mode, values, family, evaluator, context, plan, threshold,
        gap_threshold, compute_backend, field_cache, profiler, workers,
    )
    for partition, result in zip(plan.partitions, results):
        _report_stage(stage_reporter, _partition_stage("stream mesh brick", partition))
        _raise_if_cancelled(cancel_check)
        _accumulate_chunked_partition(
            accumulator, result, plan, partition, include_surface_area,
        )
        _report_mesh_chunk(mesh_chunk_reporter, result.chunk, plan, partition)
    accumulator.field_view = _final_field_view(
        accumulator.field_view, threshold, values, plan, context, profiler,
    )
    return _chunked_accumulation_result(
        accumulator, plan, compute_backend, values,
    )


def _chunked_partition_results(
    mode, values, family, evaluator, context, plan, threshold,
    gap_threshold, compute_backend, field_cache, profiler, workers,
) -> tuple[_ChunkedPartition, ...]:
    def generate(partition):
        return _chunked_partition(
            mode, values, family, evaluator, context, plan, threshold,
            gap_threshold, compute_backend, partition, field_cache, profiler,
        )

    results = _ordered_parallel_map(generate, plan.partitions, workers)
    if not _surface_batch_fell_back(compute_backend, results, plan):
        return results
    fallback = _ordered_parallel_map(
        lambda partition: _chunked_partition(
            mode, values, family, evaluator, context, plan, threshold,
            gap_threshold, None, partition, field_cache, profiler,
        ),
        plan.partitions,
        workers,
    )
    return _force_cpu_results(fallback)


def _surface_batch_fell_back(backend, results, plan) -> bool:
    return (
        isinstance(backend, SurfaceComputeBackend)
        and (
            any(not result.used_accelerator for result in results)
            or _gpu_batch_is_nonmanifold(results, plan)
        )
    )


def _gpu_batch_is_nonmanifold(results, plan) -> bool:
    if len(results) < 2:
        return False
    chunks = tuple(_result_chunk(result) for result in results)
    populated = tuple(chunk for chunk in chunks if chunk is not None)
    if not populated:
        return False
    vertices = np.concatenate(tuple(chunk.vertices for chunk in populated))
    faces = _offset_chunk_faces(list(populated))
    vertices, faces = stitch_streamed_mesh(
        vertices, faces, _minimum_plan_spacing(plan),
    )
    return has_nonmanifold_edges(faces)


def _result_chunk(result) -> MeshChunk | None:
    if hasattr(result, "chunk"):
        return result.chunk
    if len(result.faces) == 0:
        return None
    return MeshChunk(result.vertices, result.faces)


def _force_cpu_results(results):
    return tuple(
        replace(result, used_accelerator=False)
        for result in results
    )


def _ordered_parallel_map(
    function: Callable[[Any], Any],
    items: tuple[Any, ...],
    worker_count: int,
) -> tuple[Any, ...]:
    if worker_count <= 1:
        return tuple(map(function, items))
    with gradient_parallel_runtime(worker_count):
        with ThreadPoolExecutor(
            max_workers=worker_count,
            thread_name_prefix="gradient-mesh",
        ) as executor:
            return tuple(executor.map(function, items))


def _chunked_partition(
    mode, values, family, evaluator, context, plan, threshold,
    gap_threshold, compute_backend, partition, field_cache=None,
    profiler=None,
) -> _ChunkedPartition:
    cached = _take_cached_field(field_cache, partition)
    grid = _cached_or_new_grid(cached, plan, context, partition, values)
    if is_zero_thickness_tpms_surface(values):
        field = _partition_field(mode, values, family, evaluator, context, grid)
        vertices, faces = extract_tpms_surface_mesh(
            field, grid.boundary_field, grid.real_x, grid.real_y, grid.real_z,
        )
        vertices, faces = crop_partition_surface(vertices, faces, _plan_axes(plan), partition)
        vertices = transform_partition_vertices(vertices, values, context)
        vertices = quantize_vertices_to_fdm_layers(vertices, values)
        chunk = MeshChunk(vertices, faces) if len(faces) else None
        return _cpu_chunked_result(chunk, field, field, grid.mask, plan, partition, False, grid.boundary_field)
    gpu_result = _gpu_chunked_partition(
        compute_backend, grid, plan, values, partition,
        threshold, gap_threshold, profiler,
    )
    if gpu_result is not None:
        return gpu_result
    surface_fallback = isinstance(compute_backend, SurfaceComputeBackend)
    field, signed, used_accelerator = _accelerated_signed_field(
        mode, values, family, evaluator, context, grid,
        threshold, gap_threshold,
        None if surface_fallback else compute_backend, cached, profiler,
    )
    used_accelerator = used_accelerator and not surface_fallback
    chunk = _extract_partition_chunk(
        signed, grid, plan, values, partition, profiler,
    )
    view = _partition_view_field(field, threshold)
    return _cpu_chunked_result(
        chunk, view, signed, grid.mask, plan, partition, used_accelerator, grid.boundary_field,
        capture_base=tpms_has_nominal_base(values),
    )


def _gpu_chunked_partition(
    backend, grid, plan, values, partition, threshold, gap_threshold, profiler,
) -> _ChunkedPartition | None:
    if not isinstance(backend, SurfaceComputeBackend):
        return None
    local, output = _partition_view_indices(plan, partition)
    request = SurfaceComputeRequest(
        grid, values, threshold, gap_threshold, partition.seal_flags(),
        _owned_partition_slices(plan, partition), local,
        capture_base_section=partition.position[2] == 0 and tpms_has_nominal_base(values),
    )
    with _profile_measure(profiler, GRADIENT_MESH_EXTRACT_SECONDS_KEY):
        result = backend.evaluate_surface(request)
    if not result.is_success or result.value is None:
        return None
    vertices, faces = crop_partition_surface(
        result.value.vertices, result.value.faces, _plan_axes(plan), partition,
    )
    vertices = quantize_vertices_to_fdm_layers(vertices, values)
    chunk = MeshChunk(vertices, faces) if len(faces) else None
    return _ChunkedPartition(
        chunk, result.value.field_sample, output,
        result.value.solid_count, result.value.total_valid, True,
        tpms_support_section=result.value.tpms_support_section,
    )


def _cpu_chunked_result(
    chunk, field, signed, mask, plan, partition, used_accelerator, boundary=None, *, capture_base=False,
) -> _ChunkedPartition:
    local, output = _partition_view_indices(plan, partition)
    sample = None if field is None else field[np.ix_(*local)]
    owned = _owned_partition_slices(plan, partition)
    owned_mask = mask[owned]
    solid = int(np.count_nonzero((signed[owned] <= 0.0) & owned_mask))
    base = None
    if capture_base and partition.position[2] == 0:
        base = signed[owned[0], owned[1], owned[2].start].copy()
    return _ChunkedPartition(
        chunk, sample, output, solid,
        int(np.count_nonzero(owned_mask)), used_accelerator,
        signed[np.ix_(*local)], None if boundary is None else boundary[np.ix_(*local)],
        base,
    )


def _extract_partition_chunk(
    signed: np.ndarray, grid: ModelGrid, plan: _PartitionPlan,
    values: dict[str, Any],
    partition: GridPartition,
    profiler: GenerationPhaseProfiler | None = None,
) -> MeshChunk | None:
    with _profile_measure(profiler, GRADIENT_MESH_EXTRACT_SECONDS_KEY):
        vertices, faces = extract_partition_surface(
            signed, grid, _plan_axes(plan), partition, precise=True,
        )
    vertices = transform_partition_vertices(vertices, values, build_model_generation_context(values, _boundary_layer_padding))
    vertices = quantize_vertices_to_fdm_layers(vertices, values)
    return MeshChunk(vertices, faces) if len(faces) else None


def _accumulate_chunked_partition(
    accumulator: _ChunkAccumulator,
    result: _ChunkedPartition,
    plan: _PartitionPlan,
    partition: GridPartition,
    include_surface_area: bool = True,
) -> MeshChunk | None:
    completed = _accumulate_partition_geometry(
        accumulator, result.chunk, partition, include_surface_area,
    )
    accumulator.solid_count += result.solid_count
    accumulator.total_valid += result.total_valid
    accumulator.accelerator_fallback |= not result.used_accelerator
    accumulator.tpms_support_section = accumulate_base_section(
        accumulator.tpms_support_section, result.tpms_support_section, plan.point_counts, partition.bounds,
    )
    if result.field_sample is not None:
        output = np.ix_(*result.output_indices)
        accumulator.field_view[output] = result.field_sample
    return completed


def _accumulate_partition_geometry(
    accumulator: _ChunkAccumulator,
    chunk: MeshChunk | None,
    partition: GridPartition,
    include_surface_area: bool = True,
) -> MeshChunk | None:
    if chunk is not None:
        accumulator.pending_chunks.append(chunk)
        if include_surface_area:
            accumulator.surface_area += _surface_area(chunk.vertices, chunk.faces)
    if partition.position[0] != partition.counts[0] - 1:
        return None
    completed = _combine_mesh_chunks(accumulator.pending_chunks)
    accumulator.pending_chunks.clear()
    if completed is not None:
        accumulator.chunks.append(completed)
    return completed


def _report_mesh_chunk(reporter, chunk, plan, partition) -> None:
    if reporter is None or chunk is None:
        return
    reporter(MeshChunkProgress(
        partition.index + 1,
        partition.total,
        chunk,
        _plan_bounds(plan),
    ))


def _chunked_accumulation_result(
    accumulator: _ChunkAccumulator,
    plan: _PartitionPlan,
    compute_backend: FieldComputeBackend | None,
    values: dict[str, Any],
) -> _MeshAccumulation:
    stats = _stats(
        accumulator.solid_count, accumulator.total_valid,
        accumulator.surface_area, plan,
    )
    backend = _compute_label(compute_backend)
    if accumulator.accelerator_fallback:
        backend = CPU_STREAMED_COMPUTE_BACKEND
    empty_vertices = np.empty((0, MESH_CHUNK_VECTOR_SIZE), dtype=np.float32)
    empty_faces = np.empty((0, MESH_CHUNK_VECTOR_SIZE), dtype=np.int32)
    return _MeshAccumulation(
        empty_vertices, empty_faces, stats, accumulator.field_view,
        backend, tuple(accumulator.chunks),
        tpms_support_section=completed_base_section(accumulator.tpms_support_section),
    )


def _accelerated_field(
    mode, values, family, evaluator, context, grid, compute_backend,
) -> tuple[np.ndarray, bool]:
    if compute_backend is not None:
        result = compute_backend.evaluate_field(grid, values)
        if result.is_success and result.value is not None:
            return result.value, True
    return _partition_field_with_backend(
        mode, values, family, evaluator, context, grid,
    )


def _compute_label(compute_backend: FieldComputeBackend | None) -> str:
    return (
        compute_backend.label
        if compute_backend is not None
        else RUST_STREAMED_COMPUTE_BACKEND
    )


def _accelerated_signed_field(
    mode, values, family, evaluator, context, grid, threshold, gap_threshold,
    compute_backend, cached: CachedStreamedField | None = None,
    profiler: GenerationPhaseProfiler | None = None,
) -> tuple[np.ndarray, np.ndarray, bool]:
    profiler = profiler if mode == "Gradient" else None
    parameters = _gradient_parameters(
        threshold, values, grid, context,
    )
    if cached is not None:
        signed = _gradient_or_standard_signed(
            cached.values, grid, values, threshold, gap_threshold,
            context, parameters, profiler,
        )
        return cached.values, signed, cached.used_accelerator
    if compute_backend is not None:
        result = _backend_signed_result(
            compute_backend, grid, values, threshold, gap_threshold,
            context, parameters, profiler,
        )
        if result.is_success and result.value is not None:
            return *result.value, True
    with _profile_measure(profiler, GRADIENT_FIELD_SECONDS_KEY):
        field, used_rust = _partition_field_with_backend(
            mode, values, family, evaluator, context, grid,
        )
    signed = _gradient_or_standard_signed(
        field, grid, values, threshold, gap_threshold,
        context, parameters, profiler,
    )
    return field, signed, used_rust


def _gradient_parameters(
    threshold, values, grid, context,
) -> CartesianGradientParameters | None:
    if not isinstance(threshold, StreamedGradientThreshold):
        return None
    return streamed_cartesian_gradient_parameters(
        threshold, values, grid.real_x, grid.real_y, grid.real_z,
        list(context.lengths), _gradient_coordinates,
    )


def _gradient_or_standard_signed(
    field, grid, values, threshold, gap_threshold,
    context, parameters, profiler,
) -> np.ndarray:
    with _profile_measure(profiler, GRADIENT_SIGNED_SECONDS_KEY):
        fused = _fused_cpu_gradient_signed(
            field, grid, values, gap_threshold, parameters,
        )
        if fused is not None:
            return fused
        resolved = _resolved_threshold(threshold, values, grid, context)
        if has_streamed_features(values):
            return feature_signed_field(field, resolved, grid, values, context)
        return _signed_field(field, resolved, gap_threshold, grid, values)


def _fused_cpu_gradient_signed(
    field, grid, values, gap_threshold, parameters,
) -> np.ndarray | None:
    if parameters is None or gap_threshold is not None or node_spheres_enabled(values):
        return None
    if values.get(NEGATIVE_GEOMETRY_KEY) or values.get("cad_preserve_shell_thickness"):
        return None
    return build_cartesian_gradient_signed_field(
        field, grid.boundary_field, parameters,
        normalized_tpms_morphology(values),
        normalized_tpms_solid_phase(values),
    )


def _backend_signed_result(
    backend, grid, values, threshold, gap_threshold,
    context, parameters, profiler,
):
    with _profile_measure(profiler, GRADIENT_SIGNED_SECONDS_KEY):
        gradient_call = getattr(
            backend, "evaluate_cartesian_gradient_signed_field", None,
        )
        if gradient_call is not None and parameters is not None:
            return gradient_call(grid, values, parameters)
        resolved = _resolved_threshold(threshold, values, grid, context)
        return backend.evaluate_signed_field(
            grid, values, resolved, gap_threshold,
        )


def _cache_field(cache, partition, grid, field, used_accelerator) -> None:
    if cache is not None:
        cache.store(partition.index, field, used_accelerator, grid)


def _take_cached_field(cache, partition) -> CachedStreamedField | None:
    if cache is None:
        return None
    return cache.take(partition.index, borrow=True)


def _cached_or_new_grid(cached, plan, context, partition, values) -> ModelGrid:
    if cached is not None and cached.grid is not None:
        return cached.grid
    return _feature_partition_grid(plan, context, partition, values)


def _resolved_threshold(
    threshold: StreamedThreshold,
    values: dict[str, Any],
    grid: ModelGrid,
    context: ModelGenerationContext,
) -> float | np.ndarray:
    if not isinstance(threshold, StreamedGradientThreshold):
        return float(threshold)
    return streamed_gradient_field(
        threshold, values, grid.real_x, grid.real_y, grid.real_z,
        list(context.lengths), _gradient_coordinates,
    )


def _streamed_view_field(
    field: np.ndarray,
    threshold: StreamedThreshold,
    values: dict[str, Any],
    grid: ModelGrid,
    context: ModelGenerationContext,
) -> np.ndarray:
    if not isinstance(threshold, StreamedGradientThreshold):
        return field
    resolved = _resolved_threshold(threshold, values, grid, context)
    return np.asarray(resolved, dtype=np.float32)


def _partition_view_field(
    field: np.ndarray,
    threshold: StreamedThreshold,
) -> np.ndarray | None:
    if isinstance(threshold, StreamedGradientThreshold):
        return None
    return field


def _final_field_view(
    current: np.ndarray,
    threshold: StreamedThreshold,
    values: dict[str, Any],
    plan: _PartitionPlan,
    context: ModelGenerationContext,
    profiler: GenerationPhaseProfiler | None,
) -> np.ndarray:
    if not isinstance(threshold, StreamedGradientThreshold):
        return current
    with _profile_measure(profiler, GRADIENT_VIEW_SECONDS_KEY):
        real_x, real_y, real_z = np.meshgrid(
            plan.x_mm[::plan.view_stride],
            plan.y_mm[::plan.view_stride],
            plan.z_mm[::plan.view_stride],
            indexing="ij",
        )
        return streamed_gradient_field(
            threshold, values, real_x, real_y, real_z,
            list(context.lengths), _gradient_coordinates,
        )


def _minimum_plan_spacing(plan: _PartitionPlan) -> float:
    spacings = (
        abs(float(axis[1] - axis[0]))
        for axis in (plan.x_mm, plan.y_mm, plan.z_mm)
        if len(axis) > 1
    )
    return min(spacings, default=1.0)


def _report_stage(reporter: Callable[[str], None] | None, stage: str) -> None:
    if reporter is not None:
        reporter(stage)


def _signed_field(field: np.ndarray, threshold: float | np.ndarray, gap_threshold: float | None, grid: ModelGrid, values: dict[str, Any]) -> np.ndarray:
    signed = morphology_signed_field(
        field,
        threshold,
        normalized_tpms_morphology(values),
        normalized_tpms_solid_phase(values),
    )
    if gap_threshold is not None:
        np.maximum(signed, np.float32(gap_threshold) - np.abs(field), out=signed)
    signed = union_node_spheres(signed, values, (grid.x_grid, grid.y_grid, grid.z_grid))
    np.maximum(signed, grid.boundary_field, out=signed)
    shell = preserved_geometry_shell_field(values, grid.boundary_field)
    if shell is not None:
        np.minimum(signed, shell, out=signed)
    if values.get(NEGATIVE_GEOMETRY_KEY):
        return complement_signed_field(signed, grid.boundary_field)
    return signed
