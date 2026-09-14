from __future__ import annotations

from collections.abc import Callable
from typing import Any

from constants import MODEL_GRID_CACHE_LIMIT_BYTES
from core.grid import trim_grid_caches
from services.mesh_chunk_progress import MeshChunkProgress
from services.mesh_representation import tetrahedral_volume_requested
from services.generation_performance_log import (
    begin_generation_performance,
    finish_generation_performance,
    record_generation_mesh,
)
from services.model_service import GenerationCancelledError, generate_model
from services.model_service_fields import set_generation_stage
from services.model_service_constants import GENERATION_COMPLETED_STAGE
from services.model_volume_mesh import attach_requested_volume_mesh
from services.preview_generation_policy import memory_optimized_preview_requested
from services.process_memory import memory_mib, process_memory_snapshot
from services.result import Result
from services.preview_strategy import PreviewStrategy, resolve_preview_strategy
from services.z_origin import apply_model_z_origin


def generate_model_result(
    mode: str,
    values: dict[str, Any],
    mesh_pts_override: int | None,
    point_budget: int | None,
    cancel_check: Any,
    is_preview: bool,
    mesh_chunk_reporter: Callable[[MeshChunkProgress], None] | None = None,
) -> Result[object]:
    """Generate a model and expose the result through the Result pattern."""
    session = begin_generation_performance(
        mode, is_preview, mesh_pts_override, point_budget, values,
    )
    optimized = is_preview and memory_optimized_preview_requested(values)
    start_memory = process_memory_snapshot() if optimized else None
    result = _run_generation(
        mode, values, mesh_pts_override, point_budget, cancel_check,
        is_preview, optimized, start_memory, mesh_chunk_reporter,
    )
    finish_generation_performance(session, result)
    return result


def _run_generation(
    mode, values, mesh_override, point_budget, cancel_check,
    is_preview, optimized, start_memory, mesh_chunk_reporter,
) -> Result[object]:
    try:
        return _generated_result(
            mode, values, mesh_override, point_budget, cancel_check,
            is_preview, optimized, start_memory, mesh_chunk_reporter,
        )
    except GenerationCancelledError as exc:
        return Result.fail(str(exc))
    except Exception as exc:
        return Result.fail(f"Model generation failed: {exc}")
    finally:
        _trim_generation_caches(optimized)


def _trim_generation_caches(optimized: bool) -> None:
    trim_grid_caches(0 if optimized else MODEL_GRID_CACHE_LIMIT_BYTES)


def _generated_result(
    mode, values, mesh_override, point_budget, cancel_check,
    is_preview, optimized, start_memory, mesh_chunk_reporter,
) -> Result[object]:
    direct_geometry = _direct_geometry_model(mode, values, cancel_check)
    if direct_geometry is not None:
        return _complete_generation_result(apply_model_z_origin(direct_geometry, values))
    direct_preview = _direct_preview_model(mode, values, cancel_check, is_preview)
    if direct_preview is not None:
        return _complete_generation_result(apply_model_z_origin(direct_preview, values))
    model = generate_model(
        mode, values, mesh_override,
        point_budget, cancel_check, is_preview,
        mesh_chunk_reporter,
    )
    record_generation_mesh("before_z_origin", model)
    model = apply_model_z_origin(model, values)
    record_generation_mesh("after_z_origin", model)
    set_generation_stage("final model assembly")
    volume = _attach_volume_mesh(model, values, is_preview, cancel_check)
    if not volume.is_success or volume.value is None:
        return volume
    model = _finalize_preview_model(volume.value, start_memory) if optimized else volume.value
    return _complete_generation_result(model)


def _direct_geometry_model(mode, values, cancel_check):
    from services.generation_request_constants import GENERATION_DIRECT_GEOMETRY_VALUE_KEY

    if not values.get(GENERATION_DIRECT_GEOMETRY_VALUE_KEY):
        return None
    if resolve_preview_strategy(mode, values) is not PreviewStrategy.BEAM_INSTANCES:
        raise ValueError("Direct parametric production is not supported for this geometry yet.")
    set_generation_stage("direct beam-lattice generation")
    from services.beam_preview_builder import build_beam_preview_model

    return build_beam_preview_model(values, cancel_check)


def _direct_preview_model(mode, values, cancel_check, is_preview):
    if not is_preview or resolve_preview_strategy(mode, values) is not PreviewStrategy.BEAM_INSTANCES:
        return None
    set_generation_stage("beam instance preview")
    from services.beam_preview_builder import build_beam_preview_model

    return build_beam_preview_model(values, cancel_check)


def _attach_volume_mesh(model, values, is_preview, cancel_check) -> Result[object]:
    set_generation_stage(_mesh_representation_stage(values, is_preview))
    volume = attach_requested_volume_mesh(model, values, is_preview, cancel_check)
    if not volume.is_success or volume.value is None:
        return Result.fail(volume.error or "Volume mesh generation failed.")
    return Result.ok(volume.value)


def _mesh_representation_stage(values: dict, is_preview: bool) -> str:
    if not is_preview and tetrahedral_volume_requested(values):
        return "volume mesh generation"
    return "surface mesh finalization"


def _complete_generation_result(model: object) -> Result[object]:
    """Return the exact generated model without display reduction."""
    set_generation_stage(GENERATION_COMPLETED_STAGE)
    return Result.ok(model)


def _finalize_preview_model(model: object, start_memory: Any) -> object:
    trim_grid_caches(0)
    end_memory = process_memory_snapshot()
    _record_memory_profile(model, start_memory, end_memory)
    return model


def _record_memory_profile(model: object, start: Any, end: Any) -> None:
    if end is None:
        return
    profile = dict(getattr(model, "profile", {}))
    profile["preview_rss_start_mib"] = 0.0 if start is None else memory_mib(start.resident_bytes)
    profile["preview_rss_end_mib"] = memory_mib(end.resident_bytes)
    profile["preview_process_peak_rss_mib"] = memory_mib(end.peak_resident_bytes)
    setattr(model, "profile", profile)
