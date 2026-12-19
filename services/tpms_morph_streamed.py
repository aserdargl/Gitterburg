"""Disk-backed Morph fields and bounded mesh-volume density trials."""

from math import ceil, prod
from contextlib import closing
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace

import numpy as np
from core.surface_extraction_context import active_surface_extractor
from services.disk_mesh_chunks import DiskMeshChunks, transient_staging_bytes
from services.disk_mesh_validation import DiskMeshValidator
from services.grid_partitioning import build_grid_partitions, shared_plane_cuts
from services.mesh_chunk import MeshChunk
from services.mesh_chunk_progress import MeshChunkProgress
from services.model_service_fields import _raise_if_cancelled, set_generation_stage
from services.partition_mesh_extractor import _global_extraction_coordinates
from services.tpms_morph_clipping import clip_morph_mesh, crop_morph_partition, extract_morph_sheet
from services.tpms_morph_field import sample_morph_grid
from services.work_directory import temporary_work_directory
from services.bounded_array_cache import BoundedArrayCache
from services.bounded_parallel_policy import bounded_parallel_workers
from services.bounded_partition_results import bounded_partition_results
from services.streamed_field_cache_policy import streamed_field_cache_limit_bytes


MORPH_FIELD_VIEW_POINT_BUDGET = 250_000


class _Axis:
    """Double-precision Morph coordinates without a full axis allocation."""

    def __init__(self, origin, step, count, physical_length=None):
        self.origin, self.step, self.count = origin, step, count
        self.physical_length = physical_length

    def __len__(self):
        return self.count

    def __getitem__(self, index):
        if isinstance(index, slice):
            index = np.arange(*index.indices(self.count), dtype=np.float64)
        elif index < 0:
            index += self.count
        values = (index + self.origin / self.step) * self.step
        if self.physical_length is not None:
            values = np.where(index == 1, 0., values)
            values = np.where(index == self.count - 2, self.physical_length, values)
        return values


def _partitions(shape, target):
    # Balanced bricks avoid one-cell slabs whose extraction halos repeatedly
    # evaluate the same points. Include both halo planes in the point budget.
    low, high = 2, max(shape)
    while low < high:
        side = (low + high + 1) // 2
        if prod(min(n, side) + 2 for n in shape) <= max(64, target):
            low = side
        else:
            high = side - 1
    tiles = tuple(min(n, low) for n in shape)
    return build_grid_partitions(*(shared_plane_cuts(n, tile)
                                   for n, tile in zip(shape, tiles)))


def _coordinates(axes, partition, halo=(1, 1, 1)):
    slices = tuple(slice(max(0, start - margin), min(len(axis), stop + margin + 1))
                   for axis, start, stop, margin in zip(axes, partition.bounds[::2], partition.bounds[1::2], halo))
    local_axes = tuple(axis[part] for axis, part in zip(axes, slices))
    # Broadcast views retain only the three small coordinate vectors.
    xyz = np.broadcast_arrays(*np.meshgrid(*local_axes, indexing="ij", sparse=True))
    return slices, xyz


def _boundary(xyz, dimensions):
    boundary = np.full(xyz[0].shape, -np.inf)
    for coordinate, length in zip(xyz, dimensions):
        np.maximum(boundary, np.maximum(-coordinate, coordinate - length), out=boundary)
    return boundary


def _fields(xyz, parameters, plates):
    axes = (xyz[0][:, 0, 0], xyz[1][0, :, 0], xyz[2][0, 0, :])
    return sample_morph_grid(plates.core_axes(axes, parameters.dimensions) if plates else axes, parameters)


def _view_axes(axes):
    shape = tuple(len(axis) for axis in axes)
    if prod(shape) <= MORPH_FIELD_VIEW_POINT_BUDGET:
        return axes
    low, high = 1, max(shape)
    while low < high:
        middle = (low + high) // 2
        if prod(max(2, (n + middle - 1) // middle) for n in shape) > MORPH_FIELD_VIEW_POINT_BUDGET:
            low = middle + 1
        else:
            high = middle
    stride = low
    counts = tuple(max(2, (n + stride - 1) // stride) for n in shape)
    return tuple(_Axis(axis[0], (axis[-1] - axis[0]) / (n - 1), n)
                 for axis, n in zip(axes, counts))


def _copy_owned(output, values, slices, partition):
    local, destination = [], []
    for axis, (start, stop, position, count) in enumerate(zip(
            partition.bounds[::2], partition.bounds[1::2], partition.position, partition.counts)):
        upper = stop + 1 if position == count - 1 else stop
        destination.append(slice(start, upper))
        local.append(slice(start - slices[axis].start, upper - slices[axis].start))
    owned = np.broadcast_to(values, tuple(s.stop - s.start for s in slices))[tuple(local)]
    if hasattr(output, "write"):
        output.write(tuple(destination), owned)
    else:
        output[tuple(destination)] = owned


class MorphBlockFields:
    """Own temporary distances; each read/write and evaluation handles one block."""

    def __init__(self, parameters, counts, target, directory, cancel_check, *, plates=None):
        self.parameters, self.target = parameters, target
        self.plates = plates
        self.bridges = None
        self.dimensions = plates.dimensions(parameters.dimensions) if plates else parameters.dimensions
        self.directory, self.cancel_check = Path(directory), cancel_check
        self.axes = tuple(_Axis(-length / n, length / n, n + 3, length)
                          for n, length in zip(counts, self.dimensions))
        self.shape = tuple(len(axis) for axis in self.axes)
        self.partitions = _partitions(self.shape, target)
        self.rounding_halo = None
        block_points = target
        if plates is not None and plates.rounding:
            self.rounding_halo = tuple(ceil(plates.rounding / axis.step) + 3 for axis in self.axes)
            block_points = max(prod(
                min(n, stop - start + 1 + 2 * halo)
                for n, start, stop, halo in zip(self.shape, partition.bounds[::2], partition.bounds[1::2], self.rounding_halo)
            ) for partition in self.partitions)
        self.view_axes = _view_axes(self.axes)
        self.view_shape = tuple(len(axis) for axis in self.view_axes)
        self.distance_view = np.empty(self.view_shape, dtype=np.float64)
        self.eta = np.empty(self.view_shape, dtype=np.float32)
        self.phi = np.empty(self.view_shape, dtype=np.float32)
        self.peak_points = 0
        self.disk_bytes = 0
        self.mesh_evaluations = 0
        self.solid_field_store=None
        self.raw_field_store=None
        self.cache = BoundedArrayCache(self.directory, streamed_field_cache_limit_bytes())
        # Meshing and local validation overlap, so admit their combined working
        # sets against the shared block memory budget.
        self.workers = bounded_parallel_workers(len(self.partitions), 2 * block_points)

    def block_bounds(self):
        # Ownership is by triangle centroid. Each contour triangle lies in one
        # grid cell, so its vertices can extend at most one spacing beyond an
        # owned plane. The signed object boundary caps the exterior planes.
        boxes = []
        for partition in self.partitions:
            lower, upper = [], []
            for axis, start, stop, length in zip(self.axes, partition.bounds[::2],
                                                partition.bounds[1::2], self.dimensions):
                step = abs(float(axis[1] - axis[0]))
                lower.append(max(0., float(axis[start]) - step))
                upper.append(min(length, float(axis[stop]) + step))
            boxes.append((lower, upper))
        return boxes

    def path(self, partition):
        return self.directory / f"distance-{partition.index}.npy"

    def phase_path(self, partition):
        return self.directory / f"phase-{partition.index}.npy"

    @property
    def has_modulation(self):
        return (self.parameters.amplitude != 0
                and self.parameters.variant in ("Phased", "TransitionPhase"))

    def prepare(self):
        with closing(bounded_partition_results(self.partitions, self._prepare_partition,
                                               self.workers, self.cancel_check)) as results:
            for partition, _ in results:
                set_generation_stage(f"morph field brick {partition.index + 1}/{partition.total}")
        if self.view_shape != self.shape:
            for partition in _partitions(self.view_shape, self.target):
                _raise_if_cancelled(self.cancel_check)
                set_generation_stage(f"morph field view brick {partition.index + 1}/{partition.total}")
                self._prepare_partition(partition, view_only=True)

    def _prepare_partition(self, partition, view_only=False):
        axes = self.view_axes if view_only else self.axes
        slices, xyz = _coordinates(axes, partition)
        with self.cache.lock:
            self.peak_points = max(self.peak_points, xyz[0].size)
        distance, eta, phi = _fields(xyz, self.parameters, self.plates)
        _raise_if_cancelled(self.cancel_check)
        if not view_only:
            self.cache.put((partition.index, "distance"), distance)
            with self.cache.lock:
                self.disk_bytes += distance.nbytes
            if self.has_modulation:
                self.cache.put((partition.index, "phase"), phi)
                with self.cache.lock:
                    self.disk_bytes += phi.nbytes
        if view_only or self.view_shape == self.shape:
            for output, values in ((self.distance_view, distance), (self.eta, eta), (self.phi, phi)):
                _copy_owned(output, values, slices, partition)

    def estimate_thickness(self):
        # This bounded sample only seeds the solver. Acceptance always uses
        # actual surface volume integrated over every full-resolution block.
        interior = tuple(slice(1, -1) if n > 2 else slice(None) for n in self.view_shape)
        return 2 * float(np.quantile(self.distance_view[interior], self.parameters.target))

    def signed_view(self, thickness):
        xyz = np.broadcast_arrays(*np.meshgrid(*(axis[:] for axis in self.view_axes), indexing="ij", sparse=True))
        sheet = self.distance_view - thickness / 2
        if self.plates is not None:
            sheet = self.plates.union(sheet, xyz, self.parameters.dimensions)
        if self.bridges is not None:
            indices = [np.rint(axis[:] / full.step + 1).astype(int)
                       for axis, full in zip(self.view_axes, self.axes)]
            sheet = np.minimum(sheet, self.bridges.read(np.ix_(*indices)))
        return np.maximum(sheet, _boundary(xyz, self.dimensions)).astype(np.float32)

    def _plate_sheet(self, partition, slices, xyz, sheet, thickness):
        plates = self.plates
        if self.rounding_halo is not None:
            axis = plates.axis
            normal = self.axes[axis]
            current = slices[axis]
            core_bottom = plates.bottom
            core_top = core_bottom + self.parameters.dimensions[axis]
            if any(normal[current.start] - plates.rounding <= face <= normal[current.stop - 1] + plates.rounding
                   for face in (core_bottom, core_top)):
                expanded, coordinates = _coordinates(self.axes, partition, self.rounding_halo)
                distance, _, _ = _fields(coordinates, self.parameters, plates)
                rounded = plates.union(distance - thickness / 2, coordinates, self.parameters.dimensions)
                owned = tuple(slice(part.start - full.start, part.stop - full.start)
                              for part, full in zip(slices, expanded))
                return rounded[owned].copy()
        return plates.union(sheet, xyz, self.parameters.dimensions)

    def sheet(self, partition, slices, xyz, thickness):
        distance = self.cache.get((partition.index, "distance"))
        sheet = (distance - thickness / 2).astype(np.float32)
        if self.plates is not None:
            sheet = self._plate_sheet(partition, slices, xyz, sheet, thickness)
        if self.bridges is not None:
            sheet = np.minimum(sheet, self.bridges.read(slices))
        return sheet

    def sample(self, thickness, *, chunks=None, reporter=None, invert=False, chunk_transform=None,
               validator=None):
        from services.tpms_morph_mesh import _signed_mesh_volume

        self.mesh_evaluations += 1
        signed_volume = 0.
        vertex_count = 0
        bounds = tuple(value for axis in self.axes for value in (float(axis[0]), float(axis[-1])))

        def evaluate(partition):
            slices, xyz = _coordinates(self.axes, partition)
            sheet = self.sheet(partition, slices, xyz, thickness)
            boundary = _boundary(xyz, self.dimensions)
            signed = np.maximum(sheet, boundary).astype(np.float32)
            grid = SimpleNamespace(real_x=xyz[0], real_y=xyz[1], real_z=xyz[2])
            coordinates = _global_extraction_coordinates(grid, self.axes)
            vertices, faces = extract_morph_sheet(
                np.where(boundary > 0, 1., sheet).astype(np.float32), *coordinates)
            if _signed_mesh_volume(vertices, faces) < 0:
                faces = faces[:, ::-1]
            vertices, faces = clip_morph_mesh(vertices, faces, self.dimensions)
            vertices, faces = crop_morph_partition(vertices, faces, self.axes, partition)
            return slices, signed, vertices, faces, _signed_mesh_volume(vertices, faces)

        def computed_chunks(results):
            nonlocal signed_volume, vertex_count
            for partition, result in results:
                slices, signed, vertices, faces, volume = result
                stage = "morph final mesh brick" if chunks is not None else "morph density brick"
                set_generation_stage(f"{stage} {partition.index + 1}/{partition.total}")
                signed_volume += volume
                if chunks is None:
                    continue
                if self.solid_field_store is None:
                    from services.disk_scalar_field import DiskScalarField

                    self.solid_field_store = DiskScalarField(self.shape)
                    self.raw_field_store = DiskScalarField(self.shape)
                _copy_owned(self.solid_field_store, signed, slices, partition)
                phi = self.cache.get((partition.index, "phase")) if self.has_modulation else 0.
                _copy_owned(self.raw_field_store, phi, slices, partition)
                if invert:
                    faces = faces[:, ::-1]
                vertex_count += len(vertices)
                yield MeshChunk(vertices, faces)

        with closing(bounded_partition_results(self.partitions, evaluate, self.workers,
                                               self.cancel_check)) as results:
            source = computed_chunks(results)
            if validator is not None:
                source = validator.validated_chunks(source, self.workers)
            with closing(source):
                for index, chunk in enumerate(source, 1):
                    if chunk_transform is not None:
                        chunk = chunk_transform(chunk)
                    chunks.append(chunk)
                    _raise_if_cancelled(self.cancel_check)
                    if reporter is not None:
                        reporter(MeshChunkProgress(index, len(self.partitions), chunk, bounds))
        _raise_if_cancelled(self.cancel_check)
        density = abs(signed_volume) / prod(self.dimensions)
        return vertex_count, signed_volume, density


def generate_morph_streamed(p, counts, target, cancel_check, started, *, plates=None):
    with temporary_work_directory(prefix="gitterburg-morph-fields-") as directory:
        fields = MorphBlockFields(p, counts, target, directory, cancel_check, plates=plates)
        try:
            return _generate_with_fields(fields, p, target, cancel_check, started)
        finally:
            fields.cache.close()


def _generate_with_fields(fields, p, target, cancel_check, started):
    from services.tpms_morph_mesh import assemble_morph_model, solve_morph_thickness

    fields.prepare()
    field_seconds = perf_counter() - started
    density_started = perf_counter()
    # The numerical solver needs only the integrated volume, never a
    # concatenated trial mesh or the complete 3-D signed field.
    _, orientation, density, thickness, iterations = solve_morph_thickness(
        p, fields.sample, fields.estimate_thickness,
    )
    bridge_voxels = 0
    if p.distance_blend:
        from services.morph_connectivity import join_blocks
        for attempt in range(3):
            count = join_blocks(fields, thickness, attempt)
            if not count:
                break
            bridge_voxels += count
            previous = thickness
            _, orientation, density, thickness, extra = solve_morph_thickness(p, fields.sample, lambda: previous)
            iterations += extra
            if thickness >= previous:
                break
    density_seconds = perf_counter() - density_started
    extractor = active_surface_extractor()
    reporter = getattr(extractor, "report_external", None)
    chunks = None
    try:
        validation_started = perf_counter()
        for _ in range(5):
            chunks, quality, volume, area, removed, removed_density = _clean_morph_chunks(
                fields, thickness, orientation, cancel_check)
            density = volume / prod(fields.dimensions)
            if not p.match_density or abs(density - p.target) <= .001:
                break
            chunks.close()
            chunks = None

            def corrected_sample(value):
                mesh, sign, raw_density = fields.sample(value)
                return mesh, sign, raw_density - removed_density

            _, orientation, _, thickness, extra_iterations = solve_morph_thickness(
                p, corrected_sample, lambda: thickness)
            iterations += extra_iterations
        else:
            raise ValueError("Morph density matching failed after disconnected component removal.")
        validation_seconds = perf_counter() - validation_started
        _raise_if_cancelled(cancel_check)
        if p.match_density and abs(density - p.target) > .001:
            raise ValueError(f"Morph density matching failed: target {p.target:.4f}, actual {density:.4f}.")
        profile = {
            "morph_bridge_voxels": bridge_voxels, "morph_removed_components": removed,
            "morph_thickness": thickness, "morph_actual_density": density,
            "morph_density_error": density - p.target, "morph_density_matched": p.match_density,
            "morph_iterations": iterations, "morph_mesh_evaluations": fields.mesh_evaluations,
            "morph_field_seconds": field_seconds, "morph_density_seconds": density_seconds,
            "mesh_spacing_mm": p.spacing, "total": perf_counter() - started,
            "generation_blocks": len(fields.partitions), "generation_stream_scope": "field",
            "generation_disk_backed": True, "generation_grid_points": prod(fields.shape),
            "generation_grid_shape": fields.shape, "generation_block_point_target": target,
            "morph_peak_field_points": fields.peak_points, "morph_field_disk_bytes": fields.cache.disk_bytes,
            "morph_field_prepared_bytes": fields.disk_bytes,
            "morph_field_view_shape": fields.view_shape,
            "generation_parallel_workers": fields.workers,
            "morph_cache_ram_bytes": fields.cache.ram_bytes,
            "morph_cache_spilled_bytes": fields.cache.disk_bytes,
            "morph_validation_seconds": validation_seconds, "morph_mesh_disk_backed": True,
            "morph_topology_disk_backed": True, "morph_triangle_count": chunks.face_count,
        }
        signed = fields.signed_view(thickness)
        model=assemble_morph_model(p, fields.view_axes, None, signed, fields.eta, fields.phi,
                                   profile, mesh_chunks=chunks, quality=quality, surface_area=area,
                                   dimensions=fields.dimensions)
        model.solid_field_store=fields.solid_field_store
        model.raw_field_store=fields.raw_field_store
        if reporter is not None:
            bounds = tuple(value for axis in fields.axes for value in (float(axis[0]), float(axis[-1])))
            for index, chunk in enumerate(chunks, 1):
                _raise_if_cancelled(cancel_check)
                reporter(MeshChunkProgress(index, len(chunks), chunk, bounds))
        return model
    except BaseException:
        if chunks is not None:
            chunks.close()
        if fields.solid_field_store is not None:
            fields.solid_field_store.close()
        if fields.raw_field_store is not None:
            fields.raw_field_store.close()
        raise


def _clean_morph_chunks(fields, thickness, orientation, cancel_check):
    """Select the main globally joined body without materializing a chunked mesh."""
    # The raw blocks only feed the component selection below, so they may stay in RAM.
    raw = DiskMeshChunks(staging_bytes=transient_staging_bytes())
    cleaned = None
    try:
        with temporary_work_directory(prefix="gitterburg-morph-topology-") as topology:
            # Partition boxes already include the one-spacing contour overhang, so
            # they bound every block vertex and can route seams spatially.
            with DiskMeshValidator(topology, fields.dimensions, cancel_check,
                                   block_bounds=fields.block_bounds(), track_components=True,
                                   exact_block_bounds=True, native_blocks=True) as validator:
                fields.sample(thickness, chunks=raw, invert=orientation < 0, validator=validator)
                set_generation_stage("morph global edge validation")
                quality = validator.finish()
                removed = max(0, quality.get("connected_components", 1) - 1)
                if not quality["valid"] or not removed:
                    return raw, quality, validator.volume, validator.area, 0, 0.
                cleaned = DiskMeshChunks()
                with temporary_work_directory(prefix="gitterburg-morph-retained-") as retained:
                    with DiskMeshValidator(retained, fields.dimensions, cancel_check,
                                           block_bounds=fields.block_bounds(),
                                           exact_block_bounds=True, native_blocks=True) as checked:
                        for chunk in validator.largest_component_chunks(raw):
                            cleaned.append(checked.append(chunk))
                        quality = checked.finish()
                        result = (cleaned, quality, checked.volume, checked.area, removed,
                                  (validator.volume - checked.volume) / prod(fields.dimensions))
        raw.close()
        return result
    except BaseException:
        raw.close()
        if cleaned is not None:
            cleaned.close()
        raise
