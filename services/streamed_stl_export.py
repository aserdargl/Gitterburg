from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from branding import active_brand
from constants import STREAMED_EXPORT_SLAB_TARGET_VOXELS
from services.binary_stl_stream_writer import BinaryStlStreamWriter
from services.compute_backend_constants import (
    COMPUTE_BACKEND_CPU,
    COMPUTE_BACKEND_PREFERENCE_KEY,
)
from services.model_generation_context import build_model_generation_context
from services.model_generation_settings import resolve_generation_resolution
from services.model_slab_pipeline import stream_model_mesh_chunks, streaming_supported
from services.result import Result
from services.model_service_shape_fields import _boundary_layer_padding


StageReporter = Callable[[str], None]
NO_BOUNDARY_PADDING = (0.0, 0.0, 0.0, 0.0, 0.0, 0.0)


def export_streamed_stl(
    mode: str,
    values: dict[str, Any],
    path: Path,
    stage_reporter: StageReporter,
) -> Result[int]:
    """Generate exact geometry and write STL slabs without mesh accumulation."""
    export_values = {
        **values,
        COMPUTE_BACKEND_PREFERENCE_KEY: COMPUTE_BACKEND_CPU,
    }
    if not streaming_supported(mode, export_values):
        return Result.fail("This structure does not support RAM-bounded STL export.")
    writer = BinaryStlStreamWriter(path, active_brand().display_name)
    result = _write_stream(mode, export_values, writer, stage_reporter)
    if not result.is_success:
        writer.abort()
        return result
    writer.finish()
    return Result.ok(writer.face_count)


def _write_stream(
    mode: str,
    values: dict[str, Any],
    writer: BinaryStlStreamWriter,
    stage_reporter: StageReporter,
) -> Result[int]:
    try:
        context = build_model_generation_context(values, _boundary_layer_padding)
        resolution = resolve_generation_resolution(values, None, None, False)
        count = stream_model_mesh_chunks(
            mode, values, context, resolution, writer.append, None,
            slab_target_voxels=STREAMED_EXPORT_SLAB_TARGET_VOXELS,
            stage_reporter=stage_reporter,
        )
        return Result.ok(count) if count else Result.fail("No STL triangles were generated.")
    except Exception as exc:
        return Result.fail(f"RAM-bounded STL export failed: {exc}")


def _no_boundary_padding(
    _values: dict[str, Any],
    _boundary: str,
) -> tuple[float, float, float, float, float, float]:
    return NO_BOUNDARY_PADDING
