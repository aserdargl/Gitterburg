"""Reuse model semantics on bounded grids with disk-backed global reductions."""

from dataclasses import fields, replace
from copy import copy
from threading import Lock
from contextlib import closing
from math import prod
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace

import numpy as np

from core.analysis import MeshStats
from core.rust_backend import RustGridBackend
from core.tiled_generation_context import tiled_generation_state, use_tiled_generation
from core.surface_extraction_context import active_surface_extractor, use_surface_extractor
from modules.porous.catalog import STANDARD_MODES as STANDARD_POROUS_MODES
from services.disk_mesh_chunks import MAX_TRANSIENT_STAGING_BYTES, DiskMeshChunks
from services.disk_mesh_validation import DiskMeshValidator
from services.fusion_mode_constants import is_fusion_mode
from services.generation_progress_constants import TILED_FIELD_PROGRESS_RANGE, TILED_VALIDATION_PROGRESS_RANGE
from services.grid_partitioning import build_grid_partitions
from services.mesh_chunk import MeshChunk
from services.mesh_block_topology import BlockTopologyCache
from services.mesh_chunk_progress import MeshChunkProgress
from services.model_partition_plan import _partition_cuts, _view_stride
from services.model_service_constants import FUSION_STUDIO_MODE, LATTICE_FAMILY_KEY, TPMS_FAMILY
from services.model_service_fields import (
    _raise_if_cancelled, set_generation_progress, set_generation_stage, suppress_generation_progress,
)
from services.partition_mesh_extractor import extract_partition_surface, crop_partition_surface, _crop_bounds
from services.performance_constants import MIN_GENERATION_TARGET_VOXELS
from services.performance_runtime import current_generation_target_voxels
from services.uniform_grid_axis import UniformGridAxis
from services.work_directory import temporary_work_directory, disk_write_guard
from services.bounded_array_cache import BoundedArrayCache
from services.streamed_field_cache_policy import streamed_field_cache_limit_bytes
from services.bounded_partition_results import bounded_partition_results
from services.bounded_parallel_policy import balanced_block_target, bounded_parallel_workers


# Each block's welded seam vertices pass through ordered SQLite work on the owning
# thread, so many small blocks serialize generation. Measured on a 27M-point TPMS:
# 250k blocks took 60 s, 2M blocks 10 s with identical topology. Larger blocks drop
# below the worker count on mid-size models, so the ceiling stays at the minimum
# hardware generation target; low-memory runtimes still lower it below.
FIELD_BLOCK_POINTS = MIN_GENERATION_TARGET_VOXELS
REDUCTION_SAMPLE_POINTS = 250_000
_CACHEABLE_FIELD_MODES = {"Normal", "TPMS", "Lattice", "Anisotropic", "Graded", "Shift"}
_PARALLEL_FIELD_MODES = _CACHEABLE_FIELD_MODES | {
    "Gradient", "Custom Field", "Equation", "Weierstrass Parametric",
    "Weierstrass Implicit", "Voronoi Cell", "Advanced Voronoi",
}
_SPECIALIZED = {"Multiple", "Gyroid-Diamond Morphing", "Gaussian Random Field", "Reaction-Diffusion",
                "Wang Tile", "Stochastic Reconstruction", "Spinodal / Cahn-Hilliard"}
_FIELD_PHASE = "Processing field and mesh blocks"
_REDUCTION_PHASE = "Resolving global field values"
_VALIDATION_PHASE = "Validating mesh blocks"
_RUST_TPMS = RustGridBackend()


class _GridPlanned(Exception):
    pass


class _NeedThreshold(Exception):
    def __init__(self, key, samples):
        self.key, self.samples = key, samples


class _NeedVolume(Exception):
    def __init__(self,key,values,operation,mask=None):
        self.key,self.values,self.operation,self.mask=key,values,operation,mask


class _NeedScalar(Exception):
    def __init__(self,key,value,operation):
        self.key,self.value,self.operation=key,value,operation


class _OffsetAxis:
    def __init__(self, axis, offset):
        self.axis, self.offset = axis, offset

    def __len__(self):
        return len(self.axis)

    def __getitem__(self, index):
        return self.axis[index] + self.offset


class TiledModelState:
    def __init__(self, target, directory, cancel_check):
        self.target, self.directory, self.cancel_check = target, Path(directory), cancel_check
        self.planning = True
        self.thresholds = {}
        self.pending = {}
        self.partition = None
        self.solid = self.valid = 0
        self.offset = np.zeros(3)
        self.peak_points = 0
        self.phase_axes = None
        self.bounds = {}
        self.foams = {}
        self.volumes={}
        self.finished_volumes=set()
        self.pending_volumes={}
        self.volume_masks={}
        self.field_store=None
        self.field_store_attached=False
        self.scalar_reductions={}
        self.raw_store=self.threshold_store=self.thickness_view=None
        self.store_lock = Lock()
        self.hybrid_metrics=None
        self.field_cache = {}
        self.field_cache_hits = self.field_cache_misses = 0
        self.contour_cache = None
        self.rust_contour = None
        self.tpms_tile_generator = None
        self.fusion_tile_generator = None
        self.porous_tile_generator = None
        self.workers = self.validation_workers = 1
        self.array_cache = BoundedArrayCache(self.directory, streamed_field_cache_limit_bytes())

    def grid(self, cell_size, dims, mesh_pts, boundary, radius, budget, spacing):
        from core.grid import _coerce_cell_size, uniform_point_counts, get_boundary

        cell = _coerce_cell_size(cell_size)
        # Match build_grid: multiplying a Python list by mesh_pts repeats the
        # list, producing dozens of axes instead of three legacy point counts.
        dims = np.asarray(dims, dtype=float)
        counts = uniform_point_counts(cell, dims, mesh_pts, spacing, budget)
        if self.planning:
            self.cell = cell
            self.requested_mesh,self.requested_spacing,self.requested_budget=mesh_pts,spacing,budget
            self.dims=np.asarray(dims,float)
            self.lengths = cell * np.asarray(dims)
            self.shape = tuple(int(n) for n in counts)
            self.axes = tuple(UniformGridAxis(length, count) for length, count in zip(self.lengths, self.shape))
            raise _GridPlanned()
        axes = tuple(axis[part] for axis, part in zip(self.axes, self.slices))
        xyz = np.broadcast_arrays(*np.meshgrid(*axes, indexing="ij", sparse=True))
        if self.phase_axes is None:
            phases = tuple(np.asarray(2 * np.pi * coordinate / size, np.float32) for coordinate, size in zip(xyz, cell))
        else:
            vectors = tuple(axis[part] for axis, part in zip(self.phase_axes, self.slices))
            phases = np.broadcast_arrays(*np.meshgrid(*vectors, indexing="ij", sparse=True))
        self.peak_points = max(self.peak_points, xyz[0].size)
        field = get_boundary(*xyz, self.lengths, boundary, radius)
        self.mask = field <= 0
        self.coordinates = xyz
        return (*phases, *xyz, self.mask, field, np.asarray(xyz[0].shape))

    def graded_grid(self, starts, ends, lengths, mesh_pts, boundary, radius, budget, spacing, middle):
        from core.grid import _coerce_cell_size, _graded_point_counts, _limit_point_counts

        starts, ends = _coerce_cell_size(starts), _coerce_cell_size(ends)
        average = (starts + ends) / 2 if middle is None else (starts + 2 * np.asarray(middle) + ends) / 4
        if self.planning:
            counts = _limit_point_counts(_graded_point_counts(np.asarray(lengths), np.asarray(lengths)/average,
                                                             mesh_pts, spacing), budget)
            self.cell, self.lengths = average, np.asarray(lengths)
            self.requested_mesh,self.requested_spacing,self.requested_budget=mesh_pts,spacing,budget
            self.dims=np.asarray(lengths)/average
            self.shape = tuple(int(n) for n in counts)
            self.axes = tuple(UniformGridAxis(length, count) for length, count in zip(self.lengths, self.shape))
            self.graded = starts, ends, middle
            raise _GridPlanned()
        return self.grid(average, np.asarray(lengths)/average, mesh_pts, boundary, radius, budget, spacing)

    def existing_grid(self,source,cell,lengths,boundary,radius):
        self.existing_source=source
        if self.planning:
            self.cell,self.lengths=cell,np.asarray(lengths)
            self.shape=tuple(source.grid_shape)
            self.axes=tuple(UniformGridAxis(length,n) for length,n in zip(lengths,self.shape))
            raise _GridPlanned()
        return self.grid(cell,np.asarray(lengths)/cell,4,boundary,radius,None,None)

    def prepare(self):
        from services.disk_scalar_field import DiskScalarField

        self.shape=tuple(int(n) for n in self.shape)
        self.planning = False
        self.field_store=DiskScalarField(self.shape)
        self.target = balanced_block_target(prod(self.shape), self.target)
        self.partitions = build_grid_partitions(*_partition_cuts({}, self.shape, self.target))
        self.validation_workers = bounded_parallel_workers(len(self.partitions), self.target)
        self.sample_stride = _view_stride(self.shape, REDUCTION_SAMPLE_POINTS)
        self.view_shape = tuple((n + self.sample_stride - 1)//self.sample_stride for n in self.shape)
        self.signed_view = np.empty(self.view_shape, np.float32)
        self.visual_view = np.empty(self.view_shape, np.float32)
        self.field_view = np.empty(self.view_shape, np.float32)
        if hasattr(self, "graded"):
            from core.grid import interpolate_cell_size

            starts, ends, middles = self.graded
            self.phase_axes = []
            for index, (axis, length) in enumerate(zip(self.axes, self.lengths)):
                path = self.directory / f"phase-{index}.npy"
                with disk_write_guard(self.directory, len(axis)*4 + 512):
                    output = np.lib.format.open_memmap(path, mode="w+", dtype=np.float32, shape=(len(axis),))
                previous = np.float32(0)
                for start in range(0, len(axis), self.target):
                    _raise_if_cancelled(self.cancel_check)
                    lo, stop = max(0, start - 1), min(start + self.target, len(axis))
                    real = axis[lo:stop]
                    local = interpolate_cell_size(real / max(length, 1e-9), starts[index], ends[index],
                                                  None if middles is None else middles[index])
                    delta = np.diff(real) * ((2*np.pi/local)[1:] + (2*np.pi/local)[:-1]) / 2
                    accumulated = np.cumsum(np.r_[previous, delta], dtype=np.float32)
                    output[start:stop] = accumulated if start == 0 else accumulated[1:]
                    previous = accumulated[-1]
                output.flush()
                self.phase_axes.append(output)

    def begin(self, partition):
        self.partition = partition
        self.threshold_index = 0
        self.slices = tuple(slice(max(0, start - 1), min(n, stop + 2))
                            for start, stop, n in zip(partition.bounds[::2], partition.bounds[1::2], self.shape))

    def evaluate_field(self, input_data, evaluator):
        """Reuse pure tile fields across reduction passes without retaining arrays in RAM."""
        if input_data.mode not in _CACHEABLE_FIELD_MODES:
            return evaluator(input_data)
        index = self.partition.index
        cached = self.field_cache.get(index)
        if cached is not None:
            template, names = cached
            result = replace(template, **{name: self.array_cache.get((index, name)) for name in names})
            self.field_cache_hits += 1
            return result
        before = self.threshold_index
        result = evaluator(input_data)
        self.field_cache_misses += 1
        # Field evaluators that consume global reductions must replay their state.
        if self.threshold_index != before:
            return result
        arrays = {item.name: getattr(result, item.name) for item in fields(result)
                  if isinstance(getattr(result, item.name), np.ndarray)}
        for name, value in arrays.items():
            self.array_cache.put((index, name), value)
        self.field_cache[index] = replace(result, **dict.fromkeys(arrays)), tuple(arrays)
        return result

    def discard_cached_field(self):
        self.field_cache.pop(self.partition.index, None)

    def owned(self):
        return tuple(slice(start - part.start, stop + (position == count - 1) - part.start)
                     for start, stop, position, count, part in zip(self.partition.bounds[::2], self.partition.bounds[1::2],
                                                                  self.partition.position, self.partition.counts, self.slices))

    def view_indices(self):
        local, output = [], []
        for axis, (start, stop, position, count) in enumerate(zip(self.partition.bounds[::2], self.partition.bounds[1::2],
                                                                self.partition.position, self.partition.counts)):
            upper = stop + (position == count - 1)
            indices = np.arange((start + self.sample_stride - 1)//self.sample_stride,
                                (upper + self.sample_stride - 1)//self.sample_stride)
            local.append(indices*self.sample_stride - self.slices[axis].start)
            output.append(indices)
        return tuple(local), tuple(output)

    def threshold(self, field, mask, density, morphology, phase):
        if morphology == "Surface":
            return 0.
        if not 0 < density < 100:
            raise ValueError("Relative density must be between 0 and 100.")
        key = self.threshold_index, float(density), morphology, phase
        self.threshold_index += 1
        if key in self.thresholds:
            return self.thresholds[key]
        values=np.asarray(field,np.float32)
        raise _NeedVolume(key,np.abs(values) if morphology=="Sheet" else values,
                          ("density",(density,morphology,phase)),np.asarray(mask,bool))

    def axis_bounds(self, axis):
        key = ("bounds", axis.key)
        if key not in self.thresholds:
            finite = axis.coordinate[np.isfinite(axis.coordinate)]
            value=(float(finite.min()),float(finite.max())) if finite.size else (0.,0.)
            raise _NeedScalar(key,value,"bounds")
        return self.thresholds[key]

    def max_value(self,key,values):
        if key not in self.thresholds:
            raise _NeedScalar(key,float(np.max(values)) if values.size else 0.,"maximum")
        return self.thresholds[key]

    def varies(self,values):
        from types import SimpleNamespace

        key=f"variation_{self.threshold_index}"
        self.threshold_index+=1
        low,high=self.axis_bounds(SimpleNamespace(key=key,coordinate=values))
        return high-low>1e-9

    def surface_gradient(self, field, mask, coordinates):
        from services.model_physical_thickness import _regular_axis_values

        axes = tuple(_regular_axis_values(grid, index) for index,grid in enumerate(coordinates))
        if any(axis is None for axis in axes):
            return None
        key = self.threshold_index, 0., "Gradient", ""
        self.threshold_index += 1
        if key in self.thresholds:
            return self.thresholds[key]
        derivatives = np.gradient(np.asarray(field,np.float32), *(float(axis[1]-axis[0]) for axis in axes))
        magnitude = np.sqrt(sum(item*item for item in derivatives))
        local,_ = self.view_indices()
        ix = np.ix_(*local)
        selected = np.asarray(mask)[ix] & np.isfinite(field[ix]) & np.isfinite(magnitude[ix]) & (magnitude[ix]>1e-9)
        samples = np.column_stack((np.abs(field[ix][selected]), magnitude[ix][selected]))
        raise _NeedThreshold(key,samples.astype(np.float32))

    def foam(self, sigma, seed):
        from services.disk_volume import DiskVolume

        key = float(sigma),int(seed)
        if key not in self.foams:
            set_generation_stage("bounded porous random field")
            volume = DiskVolume(self.directory/f"foam-{len(self.foams)}.npy",self.shape)
            volume.random_normal(np.random.default_rng(int(seed)),self.target,self.cancel_check)
            volume.gaussian(max(float(sigma),.25),"reflect",self.target,self.cancel_check)
            volume.normalize(self.target,self.cancel_check)
            self.foams[key] = volume
        return self.foams[key].read(self.slices)

    def advanced_voronoi(self, coordinates, lengths, count, seed, weight, iterations, weighted, centroidal):
        from core.advanced_voronoi_field import _coordinate_points, _field_gap
        from core.advanced_voronoi_constants import ADVANCED_VORONOI_SAMPLE_LIMIT

        key = ("voronoi",tuple(lengths),int(count),int(seed),float(weight),int(iterations),bool(weighted),bool(centroidal))
        if key not in self.thresholds:
            step = max(1,prod(self.shape)//ADVANCED_VORONOI_SAMPLE_LIMIT)
            owned = self.owned()
            vectors = [np.arange(part.start+piece.start,part.start+piece.stop,dtype=np.int64)
                       for part,piece in zip(self.slices,owned)]
            ix,iy,iz = np.meshgrid(*vectors,indexing="ij",sparse=True)
            flat = ix*self.shape[1]*self.shape[2]+iy*self.shape[2]+iz
            selection = flat%step==0
            samples = np.column_stack((flat[selection],*(grid[owned][selection] for grid in coordinates)))
            raise _NeedThreshold(key,samples.astype(np.float64))
        seeds,weights = self.thresholds[key]
        field,backend = _field_gap(_coordinate_points(coordinates),seeds,weights,weighted)
        return field.reshape(coordinates[0].shape).astype(np.float32),backend

    def collect(self, request):
        if isinstance(request,_NeedScalar):
            previous=self.scalar_reductions.get(request.key)
            if request.operation=="bounds":
                self.scalar_reductions[request.key]=(request.value if previous is None else
                                                    (min(previous[0],request.value[0]),max(previous[1],request.value[1])))
            else:
                self.scalar_reductions[request.key]=request.value if previous is None else max(previous,request.value)
            return
        if isinstance(request,_NeedVolume):
            if not getattr(request, "stored", False):
                self.store_volume(self, request)
            self.pending_volumes[request.key]=request.operation
            return
        path = self.pending.setdefault(request.key, self.directory / f"threshold-{len(self.pending)}.bin")
        with disk_write_guard(self.directory, request.samples.nbytes):
            with path.open("ab") as stream:
                request.samples.tofile(stream)

    def store_volume(self, block, request):
        """Write one block's owned field region into the shared reduction volume.

        *block* is the state copy that raised *request*. Blocks own disjoint
        regions, so block workers may call this concurrently; volume creation
        is guarded by this state's lock.
        """
        from services.disk_volume import DiskVolume

        with self.store_lock:
            if request.key not in self.volumes:
                self.volumes[request.key]=DiskVolume(self.directory/f"reduction-{len(self.volumes)}.npy",
                                                     self.shape,request.values.dtype)
                if request.mask is not None:
                    self.volume_masks[request.key]=DiskVolume(self.directory/f"mask-reduction-{len(self.volumes)}.npy",
                                                              self.shape,bool)
            volume = self.volumes[request.key]
            mask_volume = self.volume_masks.get(request.key)
        partition = block.partition
        destination=tuple(slice(start,stop+(position==count-1)) for start,stop,position,count in
                          zip(partition.bounds[::2],partition.bounds[1::2],partition.position,partition.counts))
        owned = block.owned()
        volume.write(destination,request.values[owned])
        if request.mask is not None:
            mask_volume.write(destination,request.mask[owned])

    def resolve(self):
        self.thresholds.update(self.scalar_reductions)
        self.scalar_reductions.clear()
        for key,operation in self.pending_volumes.items():
            from services.disk_volume_transforms import disk_distance_transform

            kind,settings=operation
            volume=self.volumes[key]
            if kind=="density":
                density,morphology,phase=settings
                percentile=100-density if morphology=="Solid" and phase=="Phase B" else density
                self.thresholds[key]=volume.quantile(percentile/100,self.target,self.volume_masks[key],
                                                     self.cancel_check,method="inverted_cdf")
                self.volume_masks.pop(key).close()
                self.volumes.pop(key).close()
            elif kind=="percentile":
                self.thresholds[key]=volume.quantile(settings/100,self.target,cancel_check=self.cancel_check)
                self.volumes.pop(key).close()
            elif kind=="distance":
                result,_=disk_distance_transform(volume,self.directory/f"distance-{len(self.finished_volumes)}",
                                                  self.target,self.cancel_check,sampling=settings)
                volume.close()
                self.volumes[key]=result
            elif kind=="smooth":
                sigma,mode=settings
                volume.gaussian(sigma,mode,self.target,self.cancel_check)
                minimum,maximum=np.inf,-np.inf
                for start in range(0,volume.size,self.target):
                    _raise_if_cancelled(self.cancel_check)
                    local=volume.flat_read(start,min(start+self.target,volume.size))
                    minimum=min(minimum,float(local.min()))
                    maximum=max(maximum,float(local.max()))
                self.thresholds[(key,"range")]=(minimum,maximum)
            elif kind=="shift":
                maximum=-np.inf
                for start in range(0,volume.size,self.target):
                    _raise_if_cancelled(self.cancel_check)
                    maximum=max(maximum,float(volume.flat_read(start,min(start+self.target,volume.size)).max()))
                self.thresholds[(key,"maximum")]=maximum
            self.finished_volumes.add(key)
        self.pending_volumes.clear()
        for key, path in self.pending.items():
            _raise_if_cancelled(self.cancel_check)
            data = np.fromfile(path,np.float64 if key[0]=="voronoi" else np.float32)
            if key[0]=="voronoi":
                from core.advanced_voronoi_field import _initial_seeds,_relaxed_seeds

                _,lengths,count,seed,weight,iterations,weighted,centroidal = key
                samples = data.reshape(-1,4)
                samples = samples[np.argsort(samples[:,0]),1:].astype(np.float32)
                seeds,weights = _initial_seeds(lengths,count,seed,weight)
                seeds = _relaxed_seeds(samples,seeds,weights,iterations,weighted,centroidal)
                self.thresholds[key] = seeds,weights
                path.unlink()
                continue
            if key[0] == "bounds":
                pairs = data.reshape(-1,2)
                self.thresholds[key] = (float(pairs[:,0].min()),float(pairs[:,1].max())) if len(pairs) else (0.,0.)
                path.unlink()
                continue
            if key[2] == "Gradient":
                pairs = data.reshape(-1,2)
                if len(pairs):
                    limit = max(float(np.percentile(pairs[:,0],20)),1e-6)
                    selected = pairs[pairs[:,0]<=limit,1]
                    self.thresholds[key] = float(np.median(selected if len(selected)>=16 else pairs[:,1]))
                else:
                    self.thresholds[key] = None
                path.unlink()
                continue
            if not data.size:
                raise ValueError("Boundary mask contains no valid voxels.")
            _, density, morphology, phase = key
            percentile = 100-density if morphology == "Solid" and phase == "Phase B" else density
            index = min(data.size-1, max(0, int(np.ceil(percentile*data.size/100))-1))
            self.thresholds[key] = float(np.partition(data, index)[index])
            path.unlink()
        self.pending.clear()

    def rounded_union(self,core,panel,coordinates,radius,footprint):
        from services.sandwich_rounding import _connected_union,_grid_spacing
        from services.sandwich_rounding_constants import ROUNDING_HALF_CELL

        combined=_connected_union(core,panel,coordinates)
        if radius<=0:
            return combined
        key=("rounding",self.threshold_index,float(radius))
        self.threshold_index+=1
        spacing=_grid_spacing(coordinates)
        if key not in self.finished_volumes:
            raise _NeedVolume(key,core>=0,("distance",spacing))
        distance=self.volumes[key].read(self.slices)
        distance=np.maximum(distance-min(spacing)*ROUNDING_HALF_CELL,0)
        corridor=(core>=0)&(panel>=0)&(distance<radius)&(panel<radius)
        fillet=radius-np.hypot(radius-distance,radius-panel)
        if footprint is not None:
            fillet=np.maximum(fillet,np.broadcast_to(footprint,core.shape))
        return np.where(corridor,np.minimum(combined,fillet),combined).astype(combined.dtype)

    def wall_depth(self,mask,sampling):
        key=("wall_depth",self.threshold_index)
        self.threshold_index+=1
        if key not in self.finished_volumes:
            raise _NeedVolume(key,mask,("distance",sampling))
        return self.volumes[key].read(self.slices)

    def smooth_normalized(self,field,sigma,mode):
        key=("smoothing",self.threshold_index,float(sigma),mode)
        self.threshold_index+=1
        if key not in self.finished_volumes:
            raise _NeedVolume(key,np.asarray(field,np.float32),("smooth",(sigma,mode)))
        minimum,maximum=self.thresholds[(key,"range")]
        values=self.volumes[key].read(self.slices)
        return (values-minimum)/max(maximum-minimum,1e-9)

    def normalized_signed(self,field):
        from services.contact_field_reductions import normalize_contact_field

        key=("percentile",self.threshold_index)
        self.threshold_index+=1
        if key not in self.thresholds:
            raise _NeedVolume(key,np.abs(np.asarray(field,np.float32)),("percentile",90.))
        return normalize_contact_field(field, self.thresholds[key])

    def shifted_field(self,field,axis,voxels):
        from services.disk_scalar_field import sample_disk_volume

        key=("shift",self.threshold_index,int(axis),float(voxels))
        self.threshold_index+=1
        if key not in self.finished_volumes:
            raise _NeedVolume(key,np.asarray(field,np.float32),("shift",None))
        vectors=[np.arange(part.start,part.stop,dtype=np.float64) for part in self.slices]
        vectors[axis]-=voxels
        xyz=np.meshgrid(*vectors,indexing="ij",sparse=True)
        moved=sample_disk_volume(self.volumes[key],xyz,cval=self.thresholds[(key,"maximum")])
        return np.minimum(field,moved).astype(np.float32)

    def extract(self, field, real_x, real_y, real_z, *, boundary=None, raw_contour=False):
        from core.tpms_surface_mesh import extract_tpms_surface_mesh

        if raw_contour:
            _raise_if_cancelled(self.cancel_check)
        coordinates = (real_x, real_y, real_z)
        offsets = tuple(float(grid.flat[0]) - float(axis[part.start]) for grid, axis, part in
                        zip(coordinates, self.axes, self.slices))
        axes = tuple(_OffsetAxis(axis, offset) for axis, offset in zip(self.axes, offsets))
        self.offset = np.asarray(offsets)
        with use_surface_extractor(None):
            if boundary is not None:
                vertices, faces = extract_tpms_surface_mesh(field, boundary, *coordinates)
                return crop_partition_surface(vertices, faces, axes, self.partition)
            grid = SimpleNamespace(real_x=real_x, real_y=real_y, real_z=real_z)
            result = extract_partition_surface(field, grid, axes, self.partition, precise=True,
                                               contour_cache=self.contour_cache, raw_contour=raw_contour,
                                               rust_contour=self.rust_contour)
            if raw_contour:
                _raise_if_cancelled(self.cancel_check)
                vertices, faces = result
                return vertices, faces, tuple(bound.tolist() for bound in _crop_bounds(axes, self.partition))
            return result

    __call__ = extract

    def retain_views(self, model):
        solid, valid = self.retain_block(self, model)
        self.solid += solid
        self.valid += valid

    def retain_block(self, block, model):
        """Store one finished block's fields and views; return its (solid, valid) counts.

        *block* is the state copy that generated the block and carries its
        partition and mask. Blocks own disjoint regions of the shared stores and
        views, so block workers may call this concurrently; lazily created
        stores are guarded by this state's lock.
        """
        local, output = block.view_indices()
        shape = tuple(s.stop-s.start for s in block.slices)
        partition = block.partition
        destination=tuple(slice(start,stop+(position==count-1)) for start,stop,position,count in
                          zip(partition.bounds[::2],partition.bounds[1::2],partition.position,partition.counts))
        owned = block.owned()
        if isinstance(model.field_view_field,np.ndarray) and model.field_view_field.shape==shape:
            self._shared_store("raw_store")[destination]=model.field_view_field[owned]
        if isinstance(model.thickness_field,np.ndarray) and model.thickness_field.shape==shape:
            self._shared_store("threshold_store")[destination]=model.thickness_field[owned]
            self.thickness_view[np.ix_(*output)]=model.thickness_field[np.ix_(*local)]
        for view, values in ((self.signed_view, model.solid_signed_field),
                                    (self.visual_view, model.visualization_field), (self.field_view, model.field_view_field)):
            array = np.zeros(shape, np.float32) if values is None else np.broadcast_to(values, shape)
            view[np.ix_(*output)] = array[np.ix_(*local)]
        mask = block.mask[owned]
        solid = 0
        if model.solid_signed_field is not None:
            signed = model.solid_signed_field[owned]
            solid = int(np.count_nonzero((signed <= 0) & mask))
            self.field_store[destination]=signed
        return solid, int(np.count_nonzero(mask))

    def _shared_store(self, name):
        from services.disk_scalar_field import DiskScalarField

        with self.store_lock:
            store = getattr(self, name)
            if store is None:
                store = DiskScalarField(self.shape)
                if name == "threshold_store":
                    self.thickness_view = np.empty(self.view_shape, np.float32)
                setattr(self, name, store)
            return store

    def accumulate_hybrid_metrics(self,data):
        from services.hybrid_structure_metrics import _merge_axis,_structure_identity,_is_approximate
        from services.hybrid_structure_metrics_constants import (METRIC_SOLID_VOLUME_KEY,METRIC_POROSITY_KEY,
            METRIC_THICKNESS_KEY,METRIC_THICKNESS_APPROXIMATE_KEY,METRIC_SURFACE_AREA_KEY)
        from services.merge_coordinate import build_merge_coordinate
        from services.sequential_structure_boundaries import structure_boundaries

        structures=data.values.get("structures",[])
        if not structures or len(data.thicknesses)!=len(structures):
            return
        count=len(structures)
        if self.hybrid_metrics is None:
            self.hybrid_metrics=dict(valid=np.zeros(count,np.int64),solid=np.zeros(count,np.int64),
                                     area=np.zeros(count),payload=[_structure_identity(item,i) for i,item in enumerate(structures)])
        result=self.hybrid_metrics
        boundaries=structure_boundaries(data.values.get("merge_regions",[]),count-1)
        xyz=[axis[self.owned()] for axis in (data.real_x,data.real_y,data.real_z)]
        coordinate=build_merge_coordinate(_merge_axis(data.values),*xyz,list(self.lengths))
        owners=np.searchsorted(boundaries,coordinate.values,side="right")
        valid=data.mask[self.owned()]
        solid=valid & (data.signed_field[self.owned()]<=0)
        result["valid"]+=np.bincount(owners[valid],minlength=count)
        result["solid"]+=np.bincount(owners[solid],minlength=count)
        if len(data.faces):
            triangles=data.vertices[data.faces]
            centers=triangles.mean(axis=1)-np.asarray([axis[0] for axis in self.axes])-self.offset
            coordinate=build_merge_coordinate(_merge_axis(data.values),*centers.T,list(self.lengths))
            owners=np.searchsorted(boundaries,coordinate.values,side="right")
            areas=.5*np.linalg.norm(np.cross(triangles[:,1]-triangles[:,0],triangles[:,2]-triangles[:,0]),axis=1)
            result["area"]+=np.bincount(owners,weights=areas,minlength=count)
        voxel_volume=float(prod(self.lengths))/prod(self.shape)
        for i,(item,payload) in enumerate(zip(structures,result["payload"])):
            payload.update({METRIC_SOLID_VOLUME_KEY:float(result["solid"][i])*voxel_volume,
                METRIC_POROSITY_KEY:1-float(result["solid"][i])/result["valid"][i] if result["valid"][i] else 1.,
                METRIC_THICKNESS_KEY:float(data.thicknesses[i]),METRIC_THICKNESS_APPROXIMATE_KEY:_is_approximate(item),
                METRIC_SURFACE_AREA_KEY:float(result["area"][i])})

    def close(self):
        self.array_cache.close()
        if self.field_store is not None and not self.field_store_attached:
            for store in (self.field_store,self.raw_store,self.threshold_store):
                if store is not None:
                    store.close()
        if self.phase_axes is not None:
            for axis in self.phase_axes:
                axis._mmap.close()


def maybe_generate_tiled_model(mode, values, mesh_override, budget, cancel_check, preview,
                               reporter, registry, generate, *, center_z_output=False, use_rust_contour=True):
    from services.model_service import DEFAULT_MODEL_GENERATION_REGISTRY

    if registry is not DEFAULT_MODEL_GENERATION_REGISTRY:
        return None
    if tiled_generation_state() is not None or mode in _SPECIALIZED:
        return None
    outer = active_surface_extractor()
    factor=max(1,len(values.get("structures",())))
    target = max(64, min(FIELD_BLOCK_POINTS//factor, int(getattr(outer, "target", None) or current_generation_target_voxels())))
    with temporary_work_directory(prefix="gitterburg-tiled-fields-") as directory:
        state = TiledModelState(target, directory, cancel_check)

        def run():
            return generate(mode, dict(values), mesh_override, budget, cancel_check, preview, None, registry)

        try:
            with use_tiled_generation(state), use_surface_extractor(None):
                try:
                    run()
                    return None
                except _GridPlanned:
                    state.planning = False
            source=getattr(state,"existing_source",None)
            from services.disk_scalar_field import DiskScalarField
            disk_source=isinstance(getattr(source,"signed_field",None),DiskScalarField)
            if prod(state.shape) <= target and not disk_source:
                return None
            if mode == FUSION_STUDIO_MODE or is_fusion_mode(mode):
                state.fusion_tile_generator = _RUST_TPMS.fusion_tile_generator()
            if mode in STANDARD_POROUS_MODES:
                state.porous_tile_generator = _RUST_TPMS.porous_tile_generator()
            if source is None and not hasattr(state, "graded"):
                from services.periodic_contour_cache import build_periodic_contour_cache
                from services.tpms_tile_generation import standard_tpms_contour

                if use_rust_contour:
                    state.rust_contour = standard_tpms_contour(mode, values)
                state.contour_cache = build_periodic_contour_cache(
                    mode, values, state.lengths, state.cell, state.shape, preview=preview,
                )
                density_gradient = mode == "Gradient" and values.get("gradient_mode", "density") == "density"
                if (mode in ("Normal", "TPMS") or density_gradient) and values.get(LATTICE_FAMILY_KEY, TPMS_FAMILY) == TPMS_FAMILY:
                    state.tpms_tile_generator = _RUST_TPMS.tpms_tile_generator(varying=density_gradient)
            started = perf_counter()
            state.prepare()
            # Keep temporary raw chunks under the same hardware-aware limits
            # as field caching. The validated product still lives on disk.
            staging_bytes = min(MAX_TRANSIENT_STAGING_BYTES, state.array_cache.limit_bytes // 8)
            state.array_cache.limit_bytes -= staging_bytes
            chunks = DiskMeshChunks(staging_bytes=staging_bytes) if staging_bytes else DiskMeshChunks()
            try:
                completed = set()
                first = None
                volume = 0.
                block_bounds = []
                validation_workers = bounded_parallel_workers(len(state.partitions), target)
                workers = validation_workers if mode in _PARALLEL_FIELD_MODES else 1

                def evaluate(partition):
                    local = copy(state)
                    local.field_cache_hits = local.field_cache_misses = 0
                    local.begin(partition)
                    try:
                        with use_tiled_generation(local), use_surface_extractor(local), suppress_generation_progress():
                            model = run()
                    except (_NeedThreshold, _NeedVolume, _NeedScalar) as request:
                        if isinstance(request, _NeedVolume):
                            # Reduction volumes take disjoint block regions too.
                            state.store_volume(local, request)
                            request.stored = True
                        return local, None, request, None
                    # A finished block is final: store its disjoint field region
                    # and measure it here instead of on the ordered owner thread.
                    counts = state.retain_block(local, model)
                    return local, model, None, (counts, _raw_mesh_measurements(model.vertices, model.faces))

                # Each pass discovers global density reductions before accepting
                # meshes. No tile uses its own local density calibration.
                pass_number = 0
                total_blocks = len(state.partitions)
                start, end = TILED_FIELD_PROGRESS_RANGE
                percent = start
                while True:
                    pass_number += 1
                    missing = False
                    partitions = [p for p in state.partitions if p.index not in completed]
                    pass_label = f"Pass {pass_number}: processing blocks"
                    set_generation_progress(f"{pass_label} 0/{len(partitions)}", percent, phase=_FIELD_PHASE)
                    with closing(bounded_partition_results(partitions, evaluate, workers, cancel_check)) as results:
                        for done, (partition, (local, model, request, retained)) in enumerate(results, 1):
                            _raise_if_cancelled(cancel_check)
                            state.begin(partition)
                            state.field_cache_hits += local.field_cache_hits
                            state.field_cache_misses += local.field_cache_misses
                            state.peak_points = max(state.peak_points, local.peak_points)
                            # Generated arrays and offsets are local to this worker.
                            for name in ("mask", "offset", "hybrid_metrics"):
                                if hasattr(local, name):
                                    setattr(state, name, getattr(local, name))
                            if request is not None:
                                state.collect(request)
                                missing = True
                            else:
                                first = first or model
                                (solid, valid), (block_volume, bounds) = retained
                                volume += block_volume
                                block_bounds.append(bounds)
                                chunks.append(MeshChunk(model.vertices, model.faces))
                                state.solid += solid
                                state.valid += valid
                                state.discard_cached_field()
                                completed.add(partition.index)
                                percent = start + (end - start) * len(completed) // total_blocks
                            set_generation_progress(f"{pass_label} {done}/{len(partitions)}", percent)
                    if not missing:
                        break
                    set_generation_progress(f"Pass {pass_number}: {_REDUCTION_PHASE.lower()}", percent,
                                            phase=_REDUCTION_PHASE)
                    state.resolve()
                state.workers = workers
                state.validation_workers = validation_workers
                return _finish_model(first, chunks, state, mode, values, reporter, cancel_check, started,
                                     raw_geometry=(volume, block_bounds), center_z_output=center_z_output)
            except BaseException:
                chunks.close()
                raise
        finally:
            state.close()


def _raw_mesh_measurements(vertices, faces):
    from services.tpms_morph_mesh import _signed_mesh_volume

    bounds = (vertices.min(axis=0), vertices.max(axis=0)) if len(vertices) else (
        np.full(3, np.inf), np.full(3, -np.inf),
    )
    return _signed_mesh_volume(vertices, faces), bounds


def _finish_model(first, raw, state, mode, values, reporter, cancel_check, started, *,
                  raw_geometry=None, center_z_output=False):
    from services.tpms_morphology import is_zero_thickness_tpms_surface
    from services.z_origin import apply_model_z_origin, center_z_shift, shift_mesh_vertices_z

    zero_surface = is_zero_thickness_tpms_surface(values)
    start, end = TILED_VALIDATION_PROGRESS_RANGE
    preparation = "Preparing mesh topology"
    set_generation_progress(preparation, start, phase=preparation)
    # Determine one global orientation; individual open blocks have no enclosed
    # volume and must never be oriented independently.
    grid_min = tuple(float(axis[0] + offset) for axis, offset in zip(state.axes, state.offset))
    grid_max = tuple(float(axis[-1] + offset) for axis, offset in zip(state.axes, state.offset))
    lower = np.asarray(grid_min)
    upper = np.asarray(grid_max)
    shift = center_z_shift(grid_min, grid_max) if center_z_output else None
    total_blocks = len(raw)
    if raw_geometry is None:
        volume, block_bounds = 0., []
        for index, chunk in enumerate(raw, 1):
            _raise_if_cancelled(cancel_check)
            block_volume, bounds = _raw_mesh_measurements(chunk.vertices, chunk.faces)
            volume += block_volume
            block_bounds.append(bounds)
            set_generation_progress(f"{preparation} {index}/{total_blocks}", start)
    else:
        volume, block_bounds = raw_geometry
    block_bounds = np.asarray(block_bounds, dtype=np.float64)
    if total_blocks:
        lower = np.minimum(lower, block_bounds[:, 0].min(axis=0))
        upper = np.maximum(upper, block_bounds[:, 1].max(axis=0))
    set_generation_progress(f"{_VALIDATION_PHASE} 0/{total_blocks}", start, phase=_VALIDATION_PHASE)
    chunks = DiskMeshChunks()
    native_blocks = state.fusion_tile_generator is not None or state.porous_tile_generator is not None or (
        mode in ("Normal", "TPMS") and values.get(LATTICE_FAMILY_KEY, TPMS_FAMILY) == TPMS_FAMILY
    )
    topology_cache = None
    if state.contour_cache is not None and state.contour_cache.hits:
        topology_cache = BlockTopologyCache(native=native_blocks)
    try:
        with temporary_work_directory(prefix="gitterburg-tiled-topology-") as directory:
            with DiskMeshValidator(directory, upper, cancel_check, bounds_min=lower,
                                   block_bounds=block_bounds, exact_block_bounds=raw_geometry is not None,
                                   native_blocks=native_blocks) as validator:
                blocks = raw.read_blocks() if raw_geometry is not None else iter(raw)
                reverse_winding = not zero_surface and volume < 0
                oriented = (MeshChunk(chunk.vertices, chunk.faces[:, ::-1] if reverse_winding else chunk.faces)
                            for chunk in blocks)
                with closing(validator.validated_chunks(oriented, state.validation_workers,
                                                       report_progress=False,
                                                       topology_cache=topology_cache)) as validated:
                    for index, canonical in enumerate(validated, 1):
                        _raise_if_cancelled(cancel_check)
                        stored = canonical if shift is None else MeshChunk(
                            shift_mesh_vertices_z(canonical.vertices, shift), canonical.faces,
                        )
                        chunks.append(stored)
                        percent = start + (end - start) * index // total_blocks
                        set_generation_progress(f"{_VALIDATION_PHASE} {index}/{total_blocks}", percent)
                        if reporter is not None:
                            reporter(MeshChunkProgress(index, total_blocks, canonical,
                                                       tuple(float(v) for pair in zip(lower, upper) for v in pair)))
                finalization = "Finalizing mesh topology"
                set_generation_progress(finalization, end, phase=finalization)
                quality = validator.finish()
                area = validator.area
                surface_volume = 0.0 if zero_surface else abs(validator.volume)
        # General modes also intentionally support open mathematical surfaces.
        # Report their topology without rejecting their documented geometry.
        density = state.solid / state.valid if state.valid else 0.
        stats = MeshStats(0. if zero_surface else density, 1. if zero_surface else 1-density,
                          0. if zero_surface else state.solid*float(prod(state.lengths))/prod(state.shape), area)
        profile = dict(first.profile)
        if state.hybrid_metrics is not None:
            from services.hybrid_structure_metrics_constants import HYBRID_STRUCTURE_METRICS_KEY

            profile[HYBRID_STRUCTURE_METRICS_KEY]=state.hybrid_metrics["payload"]
        if hasattr(state,"requested_mesh"):
            from services.model_service_fields import _resolution_profile

            profile.update(_resolution_profile(requested_mesh=state.requested_mesh,requested_spacing_mm=state.requested_spacing,
                                                grid_lengths=state.lengths,dims=state.dims,
                                                point_counts=np.asarray(state.shape),point_budget=state.requested_budget))
        profile.update(generation_blocks=len(chunks), generation_stream_scope="field",
                       generation_disk_backed=True, generation_grid_points=prod(state.shape),
                       generation_grid_shape=state.shape, generation_block_point_target=state.target,
                       generation_peak_field_points=state.peak_points, mesh_topology=quality,
                       generation_field_cache_hits=state.field_cache_hits,
                       generation_field_cache_misses=state.field_cache_misses,
                       generation_parallel_workers=state.workers,
                       generation_validation_workers=state.validation_workers,
                       mesh_disk_backed=True, topology_disk_backed=True, triangle_count=chunks.face_count,
                       mesh_volume=surface_volume,
                       total=perf_counter()-started)
        if state.contour_cache is not None:
            profile["generation_periodic_contour_hits"] = state.contour_cache.hits
            profile["generation_periodic_topology_hits"] = topology_cache.hits if topology_cache is not None else 0
        result = replace(first, vertices=np.empty((0,3),np.float64), faces=np.empty((0,3),np.int32),
                         mesh_chunks=chunks, stats=stats, profile=profile, grid_shape=state.view_shape,
                         grid_min=grid_min, grid_max=grid_max,
                         solid_signed_field=None if zero_surface else state.signed_view,
                         visualization_field=state.visual_view, field_view_field=state.field_view,
                         wall_layer_parts=None,solid_field_store=None if zero_surface else state.field_store,
                         raw_field_store=None if zero_surface else state.raw_store,
                         threshold_field_store=None if zero_surface else state.threshold_store,
                         thickness_field=first.thickness_field if state.thickness_view is None else state.thickness_view)
        if center_z_output:
            result = apply_model_z_origin(result, values, chunks_already_centered=True)
        state.field_store_attached=not zero_surface
        return result
    except BaseException:
        chunks.close()
        raise
    finally:
        raw.close()
