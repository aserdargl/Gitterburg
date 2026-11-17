"""Progressive surface extraction for generators requiring global fields.

Global solvers keep their field semantics. Contouring runs on bounded XYZ
blocks, with cancellation and progress before the final mesh is assembled.
"""

from contextlib import contextmanager
from contextvars import ContextVar
from types import SimpleNamespace

import numpy as np

from core.surface_extraction_context import active_surface_extractor, use_surface_extractor
from services.grid_partitioning import build_grid_partitions, partition_tile_shape, shared_plane_cuts
from services.mesh_chunk import MeshChunk
from services.mesh_chunk_progress import MeshChunkProgress
from services.model_service_fields import _raise_if_cancelled, set_generation_stage
from services.streamed_generation_settings import streamed_generation_requested


_transform = ContextVar("progressive_mesh_transform", default=None)


@contextmanager
def progressive_generation(values, reporter=None, cancel_check=None, *, enabled=None):
    """Propagate extraction through specialized and nested model generators."""
    if enabled is None:
        enabled = streamed_generation_requested(values)
    if not enabled or active_surface_extractor() is not None:
        yield
        return
    from services.performance_runtime import current_generation_target_voxels

    target = current_generation_target_voxels()
    extractor = ProgressiveSurfaceExtractor(reporter, cancel_check, target)
    with use_surface_extractor(extractor):
        yield


@contextmanager
def progressive_mesh_transform(transform):
    previous = _transform.get()
    combined = transform if previous is None else lambda vertices: previous(transform(vertices))
    token = _transform.set(combined)
    try:
        yield
    finally:
        _transform.reset(token)


class ProgressiveSurfaceExtractor:
    def __init__(self, reporter, cancel_check, target):
        self.reporter = reporter
        self.cancel_check = cancel_check
        self.target = target
        self.completed = 0
        self.total = 0
        self.surface_blocks = 0

    def report_external(self, progress):
        """Forward blocks from the bounded-field engine through outer transforms."""
        if not isinstance(progress, MeshChunkProgress):
            if self.reporter is not None:
                self.reporter(progress)
            return
        if progress.generation_index == 1:
            self.total += progress.generation_total
        self.completed += 1
        self._report(progress.chunk.vertices, progress.chunk.faces, progress.model_bounds)

    def _report(self, vertices, faces, bounds):
        if self.reporter is None:
            return
        transform = _transform.get()
        shown = transform(vertices.copy()) if transform is not None else vertices
        if transform is not None:
            corners = np.array(np.meshgrid(*(bounds[index:index + 2] for index in (0, 2, 4)), indexing="ij")).reshape(3, -1).T
            corners = transform(corners)
            bounds = tuple(float(value) for pair in zip(corners.min(axis=0), corners.max(axis=0)) for value in pair)
        self.reporter(MeshChunkProgress(self.completed, self.total, MeshChunk(shown, faces), bounds))

    def __call__(self, field, real_x, real_y, real_z, *, boundary=None):
        from core.analysis import _weld_surface_slab_parts
        from core.tpms_surface_mesh import extract_tpms_surface_mesh
        from services.partition_mesh_extractor import extract_partition_surface

        axes = (real_x[:, 0, 0], real_y[0, :, 0], real_z[0, 0, :])
        tiles = partition_tile_shape(field.shape, self.target)
        partitions = build_grid_partitions(*(shared_plane_cuts(n, tile) for n, tile in zip(field.shape, tiles)))
        self.total += len(partitions)
        bounds = tuple(float(value) for axis in axes for value in (axis[0], axis[-1]))
        parts = []
        for partition in partitions:
            _raise_if_cancelled(self.cancel_check)
            set_generation_stage(f"surface brick {self.completed + 1}/{self.total}")
            # A cap can lie exactly on a shared plane (signed field == 0).
            # Sample a cell on either side so the owning block can contour it
            # even when all its own samples are outside the solid. Ownership
            # cropping in extract_partition_surface removes the halo faces.
            halo = 1 if boundary is None else 0
            slices = tuple(slice(max(0, start - halo), min(size, stop + 1 + halo))
                           for start, stop, size in zip(partition.bounds[::2], partition.bounds[1::2], field.shape))
            coordinates = tuple(grid[slices] for grid in (real_x, real_y, real_z))
            with use_surface_extractor(None):
                if boundary is None:
                    grid = SimpleNamespace(real_x=coordinates[0], real_y=coordinates[1], real_z=coordinates[2])
                    vertices, faces = extract_partition_surface(field[slices], grid, axes, partition, precise=True)
                else:
                    vertices, faces = extract_tpms_surface_mesh(field[slices], boundary[slices], *coordinates)
            parts.append((vertices, faces))
            self.completed += 1
            self.surface_blocks += 1
            _raise_if_cancelled(self.cancel_check)
            self._report(vertices, faces, bounds)
        _raise_if_cancelled(self.cancel_check)
        return _weld_surface_slab_parts(parts)
