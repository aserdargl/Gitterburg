"""Bounded parallel computation with sequential disk-backed mesh accumulation."""

from contextlib import closing

import numpy as np

from services.bounded_parallel_policy import (
    BLOCK_WORKERS_PROFILE_KEY,
    bounded_parallel_workers,
)
from services.bounded_partition_results import bounded_partition_results

from services.disk_mesh_chunks import DiskMeshChunks
from services.model_service_fields import _raise_if_cancelled
from services.streamed_partition_geometry import empty_field_view
from services.streamed_mesh_geometry import mesh_stats, surface_area
from services.streamed_pipeline_models import MeshAccumulation
from services.compute_backend_constants import CPU_STREAMED_COMPUTE_BACKEND
from services.bounded_surface_preview import build_surface_preview
from services.mesh_chunk_progress import MeshChunkProgress
from services.streamed_partition_geometry import plan_bounds


def accumulate_bounded_mesh(plan, generate, stage_reporter, cancel_check, include_area, zero_surface=False, chunk_reporter=None,
                            *, block_point_target, profiler=None):
    """Compute bounded blocks concurrently and save results in partition order."""
    workers = bounded_parallel_workers(len(plan.partitions), block_point_target)
    if profiler is not None:
        profiler.set(BLOCK_WORKERS_PROFILE_KEY, workers)
    chunks = DiskMeshChunks()
    view = empty_field_view(plan)
    signed_view = np.empty_like(view)
    boundary_view = np.empty_like(view)
    solid = valid = 0
    area = 0.0
    try:
        with closing(bounded_partition_results(plan.partitions, generate, workers, cancel_check)) as results:
            for partition, result in results:
                _raise_if_cancelled(cancel_check)
                if stage_reporter is not None:
                    stage_reporter(f"stream mesh brick {partition.index + 1}/{partition.total}")
                if result.chunk is not None:
                    chunks.append(result.chunk)
                    if chunk_reporter is not None:
                        chunk_reporter(MeshChunkProgress(
                            partition.index + 1, partition.total, result.chunk, plan_bounds(plan),
                        ))
                    if include_area:
                        area += surface_area(result.chunk.vertices, result.chunk.faces)
                solid += result.solid_count
                valid += result.total_valid
                if result.field_sample is not None:
                    view[np.ix_(*result.output_indices)] = result.field_sample
                output = np.ix_(*result.output_indices)
                signed_view[output] = result.signed_sample
                boundary_view[output] = result.boundary_sample
                del result
        _raise_if_cancelled(cancel_check)
        display = build_surface_preview(signed_view, boundary_view, plan, zero_surface)
        return MeshAccumulation(
            np.empty((0, 3), dtype=np.float32), np.empty((0, 3), dtype=np.int32),
            mesh_stats(solid, valid, area, plan), view, CPU_STREAMED_COMPUTE_BACKEND, chunks, display,
        )
    except BaseException:
        chunks.close()
        raise
