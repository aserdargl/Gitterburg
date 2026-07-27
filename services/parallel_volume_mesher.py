"""Process-parallel slab execution for exact VTK volume clipping."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from concurrent.futures import FIRST_COMPLETED, Future, ProcessPoolExecutor, wait
from dataclasses import dataclass
from multiprocessing import shared_memory
from typing import Any

import numpy as np

from services.model_service_fields import GenerationCancelledError
from services.signed_field_volume_input import SignedFieldVolumeInput
from services.volume_mesh_parallel_policy import volume_mesh_task_count
from services.vtk_volume_clipper import clip_signed_field_volume

PARALLEL_POLL_SECONDS = 0.1
PARALLEL_CLIP_PROGRESS_SHARE = 0.9


@dataclass(frozen=True)
class VolumeMeshSlab:
    """Shared-memory coordinates for one owned voxel slab."""

    memory_name: str
    shape: tuple[int, int, int]
    dtype: str
    grid_min: tuple[float, float, float]
    grid_max: tuple[float, float, float]
    axis: int
    start: int
    end: int


def parallel_tetrahedralize(
    input_data: SignedFieldVolumeInput,
    worker_count: int,
    cancel_check: Callable[[], bool] | None,
    progress_reporter: Callable[[float], None] | None,
) -> Any:
    """Generate conforming tetrahedra in bounded worker processes."""
    field = np.ascontiguousarray(input_data.signed_field, dtype=np.float32)
    memory = shared_memory.SharedMemory(create=True, size=field.nbytes)
    try:
        _shared_array(memory, field.shape, field.dtype)[:] = field
        slabs = _slabs(input_data, memory.name, worker_count)
        outputs = _run_slabs(slabs, worker_count, cancel_check, progress_reporter)
        return _merge_outputs(outputs, progress_reporter)
    finally:
        memory.close()
        memory.unlink()


def _run_slabs(
    slabs: tuple[VolumeMeshSlab, ...],
    worker_count: int,
    cancel_check: Callable[[], bool] | None,
    progress_reporter: Callable[[float], None] | None,
) -> list[Any]:
    executor = ProcessPoolExecutor(max_workers=worker_count)
    pending = {executor.submit(_clip_slab, slab) for slab in slabs}
    try:
        return list(_completed_outputs(executor, pending, cancel_check, progress_reporter))
    finally:
        executor.shutdown(wait=True, cancel_futures=True)


def _completed_outputs(
    executor: ProcessPoolExecutor,
    pending: set[Future],
    cancel_check: Callable[[], bool] | None,
    progress_reporter: Callable[[float], None] | None,
) -> Iterator[Any]:
    completed, total = 0, len(pending)
    while pending:
        _raise_if_cancelled(executor, pending, cancel_check)
        done, pending = wait(
            pending, timeout=PARALLEL_POLL_SECONDS, return_when=FIRST_COMPLETED,
        )
        for future in done:
            completed += 1
            _report(progress_reporter, completed / total * PARALLEL_CLIP_PROGRESS_SHARE)
            yield future.result()


def _raise_if_cancelled(
    executor: ProcessPoolExecutor,
    pending: set[Future],
    cancel_check: Callable[[], bool] | None,
) -> None:
    if cancel_check is None or not cancel_check():
        return
    for future in pending:
        future.cancel()
    _terminate_workers(executor)
    raise GenerationCancelledError("Model generation cancelled.")


def _terminate_workers(executor: ProcessPoolExecutor) -> None:
    terminate = getattr(executor, "terminate_workers", None)
    if callable(terminate):
        terminate()


def _clip_slab(slab: VolumeMeshSlab) -> Any:
    memory = shared_memory.SharedMemory(name=slab.memory_name)
    try:
        field = _shared_array(memory, slab.shape, np.dtype(slab.dtype))
        return clip_signed_field_volume(_slab_input(field, slab))
    finally:
        memory.close()


def _slab_input(field: np.ndarray, slab: VolumeMeshSlab) -> SignedFieldVolumeInput:
    slices = [slice(None), slice(None), slice(None)]
    slices[slab.axis] = slice(slab.start, slab.end + 1)
    lower, upper = _slab_bounds(slab)
    return SignedFieldVolumeInput(
        np.ascontiguousarray(field[tuple(slices)]),
        lower,
        upper,
        _point_extent(slab),
    )


def _point_extent(slab: VolumeMeshSlab) -> tuple[int, int, int, int, int, int]:
    extent = [0, slab.shape[0] - 1, 0, slab.shape[1] - 1, 0, slab.shape[2] - 1]
    extent[slab.axis * 2] = slab.start
    extent[slab.axis * 2 + 1] = slab.end
    return tuple(extent)


def _slab_bounds(
    slab: VolumeMeshSlab,
) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    lower, upper = list(slab.grid_min), list(slab.grid_max)
    spacing = (upper[slab.axis] - lower[slab.axis]) / (slab.shape[slab.axis] - 1)
    upper[slab.axis] = lower[slab.axis] + slab.end * spacing
    lower[slab.axis] += slab.start * spacing
    return tuple(lower), tuple(upper)


def _slabs(
    input_data: SignedFieldVolumeInput,
    memory_name: str,
    worker_count: int,
) -> tuple[VolumeMeshSlab, ...]:
    shape = tuple(int(value) for value in input_data.signed_field.shape)
    axis = int(np.argmax(np.asarray(shape) - 1))
    task_count = volume_mesh_task_count(worker_count, shape[axis] - 1)
    edges = np.linspace(0, shape[axis] - 1, task_count + 1, dtype=int)
    return tuple(
        _slab(input_data, memory_name, shape, axis, edges, index)
        for index in range(task_count)
        if edges[index + 1] > edges[index]
    )


def _slab(
    input_data: SignedFieldVolumeInput,
    memory_name: str,
    shape: tuple[int, int, int],
    axis: int,
    edges: np.ndarray,
    index: int,
) -> VolumeMeshSlab:
    return VolumeMeshSlab(
        memory_name, shape, "float32", input_data.grid_min, input_data.grid_max,
        axis, int(edges[index]), int(edges[index + 1]),
    )


def _merge_outputs(
    outputs: list[Any],
    progress_reporter: Callable[[float], None] | None,
) -> Any:
    import pyvista as pv
    import vtk

    appender = vtk.vtkAppendFilter()
    appender.MergePointsOn()
    for output in outputs:
        appender.AddInputData(output)
    appender.Update()
    _report(progress_reporter, 1.0)
    return pv.wrap(appender.GetOutput())


def _shared_array(
    memory: shared_memory.SharedMemory,
    shape: tuple[int, ...],
    dtype: np.dtype,
) -> np.ndarray:
    return np.ndarray(shape, dtype=dtype, buffer=memory.buf)


def _report(
    progress_reporter: Callable[[float], None] | None,
    value: float,
) -> None:
    if progress_reporter is not None:
        progress_reporter(value)
