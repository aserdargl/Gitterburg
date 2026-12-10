from __future__ import annotations

import logging
from functools import partial
from time import perf_counter
from threading import local

import numpy as np

_log = logging.getLogger(__name__)
_generation_context = local()

from core.analysis import MeshStats, calculate_mesh_stats
from core.surface_extraction_policy import surface_extraction_profile
from services.tpms_morphology import (
    TPMS_SHEET,
    is_zero_thickness_tpms_surface,
    morphology_density_threshold,
    normalized_tpms_morphology,
    normalized_tpms_solid_phase,
)
from services.tpms_surface_stats import calculate_tpms_surface_stats
from modules.porous.catalog import ADVANCED_POROUS_MODES
from modules.porous.generation import generate_advanced_porous
from services.import_geometry import build_imported_boundary
from services.hybrid_structure_metrics import HybridMetricsInput, calculate_hybrid_structure_metrics
from services.core_layer_geometry import apply_core_layer_dimensions
from services.core_layer_z_stack import apply_core_layer_z_stack
from services.model_entities import GeneratedModel
from services.model_generation_settings import (
    resolve_generation_resolution,
)
from services.model_generation_registry import (
    ModelGenerationCommand,
    ModelGenerationRegistry,
    ModelGenerationRoute,
)
from services.model_generation_context import build_model_generation_context
from services.model_evaluation_grid import build_evaluation_grid
from services.model_field_evaluator import FieldEvaluationInput, evaluate_model_field
from services.model_grid_builder import build_model_grid
from services.node_sphere_field import node_spheres_enabled
from services.model_lattice_evaluator import resolve_lattice_evaluator
from services.model_mesh_extractor import MeshExtractionDependencies, MeshExtractionInput, extract_model_mesh
from services.model_center_gap import center_gap_threshold
from services.model_plate_generator import generate_plate_model
from services.model_result_assembler import ModelAssemblyInput, assemble_generated_model
from services.model_thickness_resolver import ThicknessDependencies, ThicknessInput, resolve_model_thickness
from services.reported_physical_thickness import representative_threshold, reported_physical_thickness
from services.model_service_constants import (
    CENTER_GAP_THRESHOLD_KEY,
    CORE_LAYER_ENABLED_KEY,
    CORE_LAYERS_MODE,
    FUSION_RESULT_MODES,
    HYBRID_MODE,
    PLATE_MODES,
    PHYSICAL_THICKNESS_APPROXIMATE_PROFILE_KEY,
    PHYSICAL_THICKNESS_PROFILE_KEY,
    THICKNESS_CONTROL_MODE,
    THICKNESS_CONTROL_MODE_KEY,
)
from services.preview_generation_policy import memory_optimized_preview_requested
from services.multiple_design_constants import MULTIPLE_MODE
from services.multiple_design_model import generate_multiple_model
from services.model_slab_pipeline import generate_model_streamed, streaming_supported
from services.streamed_generation_settings import (
    streamed_generation_requested,
)
from services.streaming_policy import validate_full_grid_fallback
from constants import (
    PREVIEW_STREAMED_GENERATION_SLAB_TARGET_VOXELS,
    STREAMED_GENERATION_SLAB_TARGET_VOXELS,
)
from services.model_value_validator import (
    normalized_boundary_layer_sides as _normalized_boundary_layer_sides,
    validate_model_values as _validate_values,
)
from collections.abc import Callable
from typing import Any, Union, cast

from services.mesh_chunk_progress import MeshChunkProgress


# Preview mode reduces the grid resolution to give fast visual feedback.
# The multiplier is applied only when no explicit override is given, so
# callers that already set a low mesh_pts_override are not affected twice.
from services.model_service_fields import (
    GenerationCancelledError as GenerationCancelledError,
    _object_boundary_field,
    _raise_if_cancelled,
    current_generation_stage as current_generation_stage,
    set_generation_stage,
)
from services.bounded_parallel_policy import parallel_block_point_target
from services.performance_runtime import current_generation_target_voxels
from services.model_physical_thickness import threshold_for_physical_thickness
from services.negative_geometry_constants import NEGATIVE_GEOMETRY_KEY
from services.model_service_shape_fields import (
    _apply_twist,
    _apply_twist_to_vertices,
    _boundary_layer_padding,
    _boundary_layers_signed_field,
    _gradient_coordinates,
    _outward_sandwich_signed_field,
    _sandwich_panel_density_pct,
    _wall_layer_meshes_from_signed_field,
)


def _generate_multiple(command: ModelGenerationCommand) -> GeneratedModel:
    return generate_multiple_model(
        command.values,
        command.generator,
        command.mesh_pts_override,
        command.point_budget,
        command.cancel_check,
        command.is_preview,
        command.mesh_chunk_reporter,
    )


def _generate_advanced_porous(
    command: ModelGenerationCommand,
) -> GeneratedModel:
    return generate_advanced_porous(command, _validate_values, set_generation_stage)


def _generate_tpms_morph(command: ModelGenerationCommand) -> GeneratedModel:
    from services.tpms_morph_mesh import generate_morph_command
    return generate_morph_command(command)


DEFAULT_MODEL_GENERATION_REGISTRY = ModelGenerationRegistry((
    ModelGenerationRoute(
        lambda command: command.mode == "Gyroid-Diamond Morphing",
        _generate_tpms_morph,
    ),
    ModelGenerationRoute(
        lambda command: command.mode == MULTIPLE_MODE,
        _generate_multiple,
    ),
    ModelGenerationRoute(
        lambda command: command.mode in ADVANCED_POROUS_MODES,
        _generate_advanced_porous,
    ),
))


def generate_model(
    mode: str,
    values: dict[str, Any],
    mesh_pts_override: int | None = None,
    point_budget: int | None = None,
    cancel_check: Any | None = None,
    is_preview: bool = False,
    mesh_chunk_reporter: Callable[[MeshChunkProgress], None] | None = None,
    route_registry: ModelGenerationRegistry = DEFAULT_MODEL_GENERATION_REGISTRY,
    *, center_tiled_output: bool = False,
) -> GeneratedModel:
    """Generate with progressive extraction across all model strategies."""
    from services.progressive_generation import progressive_generation
    from core.surface_extraction_context import active_surface_extractor

    with progressive_generation(values, None if mode == MULTIPLE_MODE else mesh_chunk_reporter, cancel_check):
        extractor = active_surface_extractor()
        before = getattr(extractor, "completed", 0)
        before_surfaces = getattr(extractor, "surface_blocks", 0)
        if extractor is not None and extractor.reporter is not None and mode != MULTIPLE_MODE:
            mesh_chunk_reporter = extractor.report_external
        if extractor is None:
            mesh_chunk_reporter = None
        model = None
        if extractor is not None:
            from services.partition_mesh_extractor import RustTpmsContourError
            from services.tiled_model_generation import maybe_generate_tiled_model

            generate_tiled = partial(
                maybe_generate_tiled_model,
                mode, values, mesh_pts_override, point_budget, cancel_check, is_preview,
                mesh_chunk_reporter, route_registry, _generate_model, center_z_output=center_tiled_output,
            )
            try:
                model = generate_tiled()
            except RustTpmsContourError:
                # Tiled generation only publishes chunks after all contours succeed.
                model = generate_tiled(use_rust_contour=False)
        if model is None:
            model = _generate_model(mode, values, mesh_pts_override, point_budget,
                                    cancel_check, is_preview, mesh_chunk_reporter, route_registry)
        blocks = getattr(extractor, "completed", 0) - before
        if blocks:
            model.profile["generation_blocks"] = blocks
            model.profile["generation_stream_scope"] = (
                "surface" if getattr(extractor, "surface_blocks", 0) > before_surfaces else "field"
            )
        return model


def _generate_model(
    mode: str,
    values: dict[str, Any],
    mesh_pts_override: int | None = None,
    point_budget: int | None = None,
    cancel_check: Any | None = None,
    is_preview: bool = False,
    mesh_chunk_reporter: Callable[[MeshChunkProgress], None] | None = None,
    route_registry: ModelGenerationRegistry = DEFAULT_MODEL_GENERATION_REGISTRY,
) -> GeneratedModel:
    """Generate a lattice/TPMS/porous model.

    Parameters
    ----------
    is_preview:
        When True and *mesh_pts_override* is not set, the mesh density is
        automatically reduced to ``_PREVIEW_MESH_MULTIPLIER × mesh_pts`` for
        fast visual feedback.
    """
    command = ModelGenerationCommand(
        mode=mode,
        values=values,
        generator=partial(generate_model, route_registry=route_registry),
        mesh_pts_override=mesh_pts_override,
        point_budget=point_budget,
        cancel_check=cancel_check,
        is_preview=is_preview,
        mesh_chunk_reporter=mesh_chunk_reporter,
    )
    specialized = route_registry.resolve(command)
    if specialized.matched and specialized.model is not None:
        return specialized.model
    from services.advanced_assembly_geometry import apply_assembly_stack, apply_attached_assembly_parts
    values = apply_core_layer_z_stack(apply_attached_assembly_parts(apply_assembly_stack(values)))
    if mode == CORE_LAYERS_MODE or values.get(CORE_LAYER_ENABLED_KEY):
        values = apply_core_layer_dimensions(values)
    set_generation_stage("initialization")
    t_total = perf_counter()
    timings: dict[str, float] = {}
    set_generation_stage("input validation")
    _validate_values(mode, values)
    _raise_if_cancelled(cancel_check)
    context = build_model_generation_context(values, _boundary_layer_padding)
    lengths = context.lengths
    sandwich_enabled = context.sandwich_enabled
    sandwich_thickness = context.sandwich_thickness
    boundary_type = context.boundary_type
    radius_value = context.radius_value
    boundary_layer_pad = context.boundary_layer_pad

    # Resolve mesh resolution — apply preview reduction when is_preview=True
    # and the caller has not already supplied an explicit mesh_pts_override.
    resolution = resolve_generation_resolution(values, mesh_pts_override, point_budget, is_preview)
    mesh_pts = resolution.mesh_points
    mesh_spacing_mm = resolution.mesh_spacing_mm
    point_budget = resolution.point_budget

    if mode in PLATE_MODES:
        return generate_plate_model(mode, values, context, mesh_pts, point_budget, cancel_check, set_generation_stage, t_total, mesh_spacing_mm)

    slab_target_voxels = _slab_target_voxels(values)
    requested_streaming = _requested_streaming(
        values, mesh_spacing_mm, point_budget, slab_target_voxels,
        is_preview=is_preview,
    )
    use_streaming = requested_streaming
    from core.tiled_generation_context import tiled_generation_state

    tiled = tiled_generation_state()
    if tiled is None and use_streaming and streaming_supported(mode, values):
        from core.surface_extraction_context import use_surface_extractor

        set_generation_stage("streamed generation")
        # The bounded-field engine already emits its own surface blocks.
        with use_surface_extractor(None):
            return cast(GeneratedModel, generate_model_streamed(
                mode, values, context, resolution, cancel_check, is_preview,
                slab_target_voxels=parallel_block_point_target(slab_target_voxels),
                stage_reporter=set_generation_stage,
                mesh_chunk_reporter=mesh_chunk_reporter,
            ))

    from services.streaming_policy import full_grid_memory_point_limit

    fallback = validate_full_grid_fallback(values, mesh_spacing_mm, point_budget,
        slab_target_voxels if requested_streaming else full_grid_memory_point_limit())
    if tiled is None and not fallback.is_success:
        raise ValueError(fallback.error)
    imported_geometry = values.get("imported_geometry")
    lattice_family = values.get("lattice_family", "tpms")
    lattice_eval = resolve_lattice_evaluator(str(lattice_family))
    visualization_field: Union[np.ndarray, float, None] = None
    visualization_label = "Density Gradient"
    signed_field_override: np.ndarray | None = None
    sandwich_panel_visual_scalar: float | None = None

    # ── Build grid ──────────────────────────────────────────────────────────
    set_generation_stage("grid creation")
    t0 = perf_counter()
    model_grid = build_model_grid(mode, values, context, mesh_pts, point_budget, mesh_spacing_mm)
    x_grid, y_grid, z_grid = model_grid.x_grid, model_grid.y_grid, model_grid.z_grid
    real_x, real_y, real_z = model_grid.real_x, model_grid.real_y, model_grid.real_z
    mask, boundary_field, point_counts = model_grid.mask, model_grid.boundary_field, model_grid.point_counts
    cell_size, dims = model_grid.cell_size, model_grid.dims
    if model_grid.visualization_field is not None:
        visualization_field = model_grid.visualization_field
    if model_grid.visualization_label is not None:
        visualization_label = model_grid.visualization_label

    timings["grid"] = perf_counter() - t0
    _raise_if_cancelled(cancel_check)
    evaluation_grid = build_evaluation_grid(values, context, model_grid, _apply_twist)
    object_real_x = evaluation_grid.object_real_x
    object_real_y = evaluation_grid.object_real_y
    object_real_z = evaluation_grid.object_real_z

    if imported_geometry is not None:
        set_generation_stage("imported boundary mask")
        t0 = perf_counter()
        mask, boundary_field, _ = build_imported_boundary(
            imported_geometry,
            object_real_x,
            object_real_y,
            object_real_z,
            np.array(lengths, dtype=float),
            float(values.get("boundary_padding", 0.0)),
        )
        timings["imported_boundary"] = perf_counter() - t0
        _raise_if_cancelled(cancel_check)
    elif sandwich_enabled:
        boundary_field = _object_boundary_field(object_real_x, object_real_y, object_real_z, lengths, boundary_type, radius_value)
        mask = boundary_field <= 0
    if tiled is not None:
        tiled.mask=mask

    eval_x_grid = evaluation_grid.eval_x_grid
    eval_y_grid = evaluation_grid.eval_y_grid
    eval_z_grid = evaluation_grid.eval_z_grid
    eval_real_x = evaluation_grid.eval_real_x
    eval_real_y = evaluation_grid.eval_real_y
    eval_real_z = evaluation_grid.eval_real_z
    if values.get("twist_enabled"):
        _raise_if_cancelled(cancel_check)

    # ── Evaluate TPMS field ─────────────────────────────────────────────────
    set_generation_stage("scalar field evaluation")
    t0 = perf_counter()
    field_input = (
        FieldEvaluationInput(
            mode=mode,
            values=values,
            lattice_family=str(lattice_family),
            lattice_eval=lattice_eval,
            eval_x_grid=eval_x_grid,
            eval_y_grid=eval_y_grid,
            eval_z_grid=eval_z_grid,
            eval_real_x=eval_real_x,
            eval_real_y=eval_real_y,
            eval_real_z=eval_real_z,
            real_x=real_x,
            real_y=real_y,
            real_z=real_z,
            lengths=lengths,
            mask=mask,
            assembly_object_axes=(object_real_x, object_real_y, object_real_z),
            object_offset=context.object_offset,
        )
    )
    field_result = (evaluate_model_field(field_input) if tiled is None
                    else tiled.evaluate_field(field_input, evaluate_model_field))
    timings["field_backend"] = field_result.backend
    timings.update(field_result.profile)
    del eval_x_grid, eval_y_grid, eval_z_grid
    field_values = field_result.field_values
    if field_result.visualization_field is not None:
        visualization_field = field_result.visualization_field
    if field_result.visualization_label is not None:
        visualization_label = field_result.visualization_label
    if field_result.thickness_field is not None:
        thickness_field = field_result.thickness_field
    if field_result.signed_field_override is not None:
        signed_field_override = field_result.signed_field_override
    if field_result.description is not None:
        description = field_result.description
    threshold_cache: dict[float, float] = {}

    def threshold_for_density(density_pct: float) -> float:
        key = round(float(density_pct), 6)
        if key not in threshold_cache:
            threshold_cache[key] = morphology_density_threshold(
                field_values, mask, float(density_pct),
                normalized_tpms_morphology(values), normalized_tpms_solid_phase(values),
            )
        return threshold_cache[key]

    # ── Compute thickness field ─────────────────────────────────────────────
    timings["field"] = perf_counter() - t0
    _raise_if_cancelled(cancel_check)
    set_generation_stage("thickness field calculation")
    t0 = perf_counter()
    thickness_result = resolve_model_thickness(
        ThicknessInput(
            mode=mode,
            values=values,
            field_values=field_values,
            existing_thickness_field=field_result.thickness_field,
            visualization_field=visualization_field,
            visualization_label=visualization_label,
            description=description if "description" in locals() else None,
            mask=mask,
            real_x=real_x,
            real_y=real_y,
            real_z=real_z,
            object_real_z=object_real_z,
            eval_real_x=eval_real_x,
            eval_real_y=eval_real_y,
            eval_real_z=eval_real_z,
            lengths=lengths,
            boundary_type=boundary_type,
            radius_value=radius_value,
            imported_geometry=imported_geometry,
            sandwich_enabled=sandwich_enabled,
            sandwich_thickness=sandwich_thickness,
        ),
        ThicknessDependencies(
            threshold_for_density=threshold_for_density,
            gradient_coordinates=_gradient_coordinates,
            physical_thickness_threshold=threshold_for_physical_thickness,
            outward_sandwich_signed_field=_outward_sandwich_signed_field,
            sandwich_panel_density_pct=_sandwich_panel_density_pct,
            normalized_boundary_layer_sides=_normalized_boundary_layer_sides,
        ),
    )
    thickness_field = thickness_result.thickness_field
    visualization_field = thickness_result.visualization_field
    visualization_label = thickness_result.visualization_label
    description = thickness_result.description
    sandwich_panel_visual_scalar = thickness_result.sandwich_panel_visual_scalar
    gap_threshold = center_gap_threshold(
        values, field_values, mask, real_x, real_y, real_z, representative_threshold(thickness_field, mask)
    )
    if gap_threshold is not None:
        values[CENTER_GAP_THRESHOLD_KEY] = gap_threshold

    # Resolve global reporting reductions before producing any tile mesh.
    # Otherwise a missing gradient discards an already extracted mesh.
    if tiled is not None and mode not in FUSION_RESULT_MODES and not is_preview:
        timings[PHYSICAL_THICKNESS_PROFILE_KEY] = reported_physical_thickness(
            values, field_values, thickness_field, mask, real_x, real_y, real_z
        )
        timings[PHYSICAL_THICKNESS_APPROXIMATE_PROFILE_KEY] = (
            str(values.get(THICKNESS_CONTROL_MODE_KEY, "density")) != THICKNESS_CONTROL_MODE
        )

    # ── Extract mesh and stats ──────────────────────────────────────────────
    timings["thickness"] = perf_counter() - t0
    del eval_real_x, eval_real_y, eval_real_z
    _raise_if_cancelled(cancel_check)
    set_generation_stage("mesh extraction")
    t0 = perf_counter()
    mesh_result = extract_model_mesh(
        MeshExtractionInput(
            values=values,
            field_values=field_values,
            thickness_field=thickness_field,
            boundary_field=boundary_field,
            signed_field_override=signed_field_override,
            object_real_x=object_real_x,
            object_real_y=object_real_y,
            object_real_z=object_real_z,
            real_x=real_x,
            real_y=real_y,
            real_z=real_z,
            lengths=lengths,
            boundary_type=boundary_type,
            radius_value=radius_value,
            imported_geometry=imported_geometry,
            sandwich_thickness=sandwich_thickness,
            cancel_check=cancel_check,
            lattice_phase_coordinates=(model_grid.x_grid, model_grid.y_grid, model_grid.z_grid),
        ),
        MeshExtractionDependencies(
            boundary_layers_signed_field=_boundary_layers_signed_field,
            outward_sandwich_signed_field=_outward_sandwich_signed_field,
            wall_layer_meshes_from_signed_field=_wall_layer_meshes_from_signed_field,
            apply_twist_to_vertices=_apply_twist_to_vertices,
        ),
        field_backend=field_result.backend,
    )
    signed_field = mesh_result.signed_field
    vertices = mesh_result.vertices
    faces = mesh_result.faces
    wall_layer_parts = mesh_result.wall_layer_parts
    timings["mesh_extract"] = perf_counter() - t0
    if not is_zero_thickness_tpms_surface(values):
        timings.update(surface_extraction_profile(signed_field.shape[2]))
    del object_real_x, object_real_y, object_real_z
    _raise_if_cancelled(cancel_check)
    set_generation_stage("mesh statistics")
    t0 = perf_counter()
    zero_thickness_surface = is_zero_thickness_tpms_surface(values)
    stats = calculate_tpms_surface_stats(
        vertices, faces, not is_preview,
    ) if zero_thickness_surface else calculate_mesh_stats(
        field_values,
        thickness_field,
        mask,
        cell_size,
        dims,
        point_counts,
        faces,
        vertices,
        signed_field_override=signed_field
        if (
            signed_field_override is not None
            or node_spheres_enabled(values)
            or wall_layer_parts
            or values.get(NEGATIVE_GEOMETRY_KEY)
            or normalized_tpms_morphology(values) != TPMS_SHEET
        )
        else None,
        include_surface_area=not is_preview,
    )
    timings["stats"] = perf_counter() - t0
    if tiled is None and mode not in FUSION_RESULT_MODES and not is_preview:
        timings[PHYSICAL_THICKNESS_PROFILE_KEY] = reported_physical_thickness(
            values, field_values, thickness_field, mask, real_x, real_y, real_z
        )
        timings[PHYSICAL_THICKNESS_APPROXIMATE_PROFILE_KEY] = (
            str(values.get(THICKNESS_CONTROL_MODE_KEY, "density")) != THICKNESS_CONTROL_MODE
        )
    timings["total"] = perf_counter() - t_total
    hybrid_structure_metrics = [] if is_preview or tiled is not None else _hybrid_metrics(
        mode, values, signed_field, mask, real_x, real_y, real_z,
        vertices, faces, stats, field_result.structure_thicknesses,
    )
    if tiled is not None and not is_preview and mode == HYBRID_MODE:
        tiled.accumulate_hybrid_metrics(HybridMetricsInput(values,signed_field,mask,real_x,real_y,real_z,
                                       vertices,faces,stats,field_result.structure_thicknesses))

    return assemble_generated_model(ModelAssemblyInput(
        mode=mode,
        values=values,
        vertices=vertices,
        faces=faces,
        stats=stats,
        thickness_field=thickness_field,
        visualization_field=visualization_field,
        visualization_label=visualization_label,
        description=description,
        timings=timings,
        sandwich_enabled=sandwich_enabled,
        sandwich_thickness=sandwich_thickness,
        sandwich_panel_visual_scalar=sandwich_panel_visual_scalar,
        wall_layer_parts=wall_layer_parts,
        mesh_points=mesh_pts,
        mesh_spacing_mm=mesh_spacing_mm,
        dims=dims,
        point_counts=point_counts,
        point_budget=point_budget,
        real_x=real_x,
        real_y=real_y,
        real_z=real_z,
        field_values=field_values,
        hybrid_structure_metrics=hybrid_structure_metrics,
        solid_signed_field=None if zero_thickness_surface else signed_field,
    ))


def _requested_streaming(
    values: dict[str, Any],
    spacing_mm: float | None,
    point_budget: int | None,
    slab_target_voxels: int = STREAMED_GENERATION_SLAB_TARGET_VOXELS,
    *,
    is_preview: bool = False,
) -> bool:
    # Preview flags, model size and reporters never select Chunked Mode.
    # The request key transports the selected button state across processes.
    return streamed_generation_requested(values)


def _slab_target_voxels(values: dict[str, Any]) -> int:
    if memory_optimized_preview_requested(values):
        return PREVIEW_STREAMED_GENERATION_SLAB_TARGET_VOXELS
    return current_generation_target_voxels()


def _hybrid_metrics(
    mode: str,
    values: dict[str, Any],
    signed_field: np.ndarray,
    mask: np.ndarray,
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    vertices: np.ndarray,
    faces: np.ndarray,
    stats: MeshStats,
    thicknesses: tuple[float, ...],
) -> list[dict[str, Any]]:
    if mode != HYBRID_MODE:
        return []
    data = HybridMetricsInput(values, signed_field, mask, real_x, real_y, real_z, vertices, faces, stats, thicknesses)
    return calculate_hybrid_structure_metrics(data)
