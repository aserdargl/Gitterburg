from __future__ import annotations

from collections.abc import Callable
from time import perf_counter
from typing import Any

import numpy as np

from services.model_service_fields import GenerationCancelledError
from services.parallel_volume_mesher import parallel_tetrahedralize
from services.result import Result
from services.signed_field_volume_input import SignedFieldVolumeInput
from services.solid_volume_constants import (
    SOLID_VOLUME_EMPTY_MESSAGE,
    SOLID_VOLUME_NON_TETRA_MESSAGE,
    VTK_TETRA_CELL_TYPE,
)
from services.signed_field_volume_validation import (
    signed_field_volume_validation_error,
)
from services.volume_mesh_constants import (
    BYTES_PER_MIB,
    CPU_DIRECT_VOLUME_BACKEND,
    CPU_PARALLEL_VOLUME_BACKEND,
    TETRAHEDRA_PER_VOXEL_UPPER_BOUND,
    VOLUME_MESH_BACKEND_ATTRIBUTE,
    VOLUME_MESH_BACKEND_PROFILE_KEY,
    VOLUME_MESH_CELLS_PROFILE_KEY,
    VOLUME_MESH_ESTIMATED_CONNECTIVITY_MIB_PROFILE_KEY,
    VOLUME_MESH_ESTIMATED_MAX_CELLS_PROFILE_KEY,
    VOLUME_MESH_SECONDS_PROFILE_KEY,
    VOLUME_MESH_VOXELS_PROFILE_KEY,
    VOLUME_MESH_WORKERS_PROFILE_KEY,
    VTK_CELL_OFFSET_COUNT,
    VTK_CELL_TYPE_BYTES,
    VTK_ID_BYTES,
    VTK_TETRA_POINT_COUNT,
)
from services.volume_mesh_parallel_policy import volume_mesh_worker_count
from services.vtk_volume_clipper import clip_signed_field_volume


def tetrahedralize_signed_field(
    input_data: SignedFieldVolumeInput,
    cancel_check: Callable[[], bool] | None = None,
    progress_reporter: Callable[[float], None] | None = None,
    worker_count: int | None = None,
) -> Result[Any]:
    """Create a pore-preserving tetrahedral volume mesh from a signed field."""
    validation_error = signed_field_volume_validation_error(input_data)
    if validation_error:
        return Result.fail(validation_error)
    _raise_if_cancelled(cancel_check)
    workers = worker_count or volume_mesh_worker_count(input_data.signed_field.shape)
    return _run_tetrahedralization(
        input_data, cancel_check, progress_reporter, workers,
    )


def _run_tetrahedralization(
    input_data: SignedFieldVolumeInput,
    cancel_check: Callable[[], bool] | None,
    progress_reporter: Callable[[float], None] | None,
    worker_count: int,
) -> Result[Any]:
    started = perf_counter()
    try:
        mesh, actual_workers = _tetrahedral_mesh(
            input_data, cancel_check, progress_reporter, worker_count,
        )
    except GenerationCancelledError:
        raise
    except Exception as exc:
        return Result.fail(f"Solid mesh preparation failed: {exc}")
    _attach_profile(mesh, input_data, perf_counter() - started, actual_workers)
    return _validated_mesh_result(mesh)


def _tetrahedral_mesh(
    input_data: SignedFieldVolumeInput,
    cancel_check: Callable[[], bool] | None,
    progress_reporter: Callable[[float], None] | None,
    worker_count: int,
) -> tuple[Any, int]:
    if worker_count <= 1:
        return clip_signed_field_volume(input_data, cancel_check, progress_reporter), 1
    try:
        mesh = parallel_tetrahedralize(
            input_data, worker_count, cancel_check, progress_reporter,
        )
        return mesh, worker_count
    except GenerationCancelledError:
        raise
    except Exception:
        return clip_signed_field_volume(input_data, cancel_check, progress_reporter), 1


def _raise_if_cancelled(
    cancel_check: Callable[[], bool] | None,
) -> None:
    if cancel_check is not None and cancel_check():
        raise GenerationCancelledError("Model generation cancelled.")


def _attach_profile(
    mesh: Any,
    input_data: SignedFieldVolumeInput,
    seconds: float,
    worker_count: int,
) -> None:
    voxel_count = int(np.prod(np.asarray(input_data.signed_field.shape) - 1))
    max_cells = voxel_count * TETRAHEDRA_PER_VOXEL_UPPER_BOUND
    profile = _volume_profile(mesh, voxel_count, max_cells, seconds, worker_count)
    setattr(mesh, VOLUME_MESH_BACKEND_ATTRIBUTE, profile)


def _volume_profile(
    mesh: Any,
    voxel_count: int,
    max_cells: int,
    seconds: float,
    worker_count: int,
) -> dict[str, float | str]:
    return {
        VOLUME_MESH_BACKEND_PROFILE_KEY: _backend_label(worker_count),
        VOLUME_MESH_SECONDS_PROFILE_KEY: float(seconds),
        VOLUME_MESH_VOXELS_PROFILE_KEY: float(voxel_count),
        VOLUME_MESH_WORKERS_PROFILE_KEY: float(worker_count),
        VOLUME_MESH_CELLS_PROFILE_KEY: float(getattr(mesh, "n_cells", 0)),
        VOLUME_MESH_ESTIMATED_MAX_CELLS_PROFILE_KEY: float(max_cells),
        VOLUME_MESH_ESTIMATED_CONNECTIVITY_MIB_PROFILE_KEY: _connectivity_mib(max_cells),
    }


def _backend_label(worker_count: int) -> str:
    if worker_count > 1:
        return CPU_PARALLEL_VOLUME_BACKEND
    return CPU_DIRECT_VOLUME_BACKEND


def _connectivity_mib(cell_count: int) -> float:
    id_count = VTK_TETRA_POINT_COUNT + VTK_CELL_OFFSET_COUNT
    byte_count = cell_count * (id_count * VTK_ID_BYTES + VTK_CELL_TYPE_BYTES)
    return float(byte_count / BYTES_PER_MIB)


def _validated_mesh_result(mesh: Any) -> Result[Any]:
    if int(getattr(mesh, "n_cells", 0) or 0) <= 0:
        return Result.fail(SOLID_VOLUME_EMPTY_MESSAGE)
    cell_types = np.asarray(getattr(mesh, "celltypes", []), dtype=np.int32)
    if cell_types.size == 0 or np.any(cell_types != VTK_TETRA_CELL_TYPE):
        return Result.fail(SOLID_VOLUME_NON_TETRA_MESSAGE)
    return Result.ok(mesh)
