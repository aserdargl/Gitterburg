from __future__ import annotations

import importlib
from collections.abc import Callable
from pathlib import Path
from typing import Any, Sequence, Union

import numpy as np

from constants import RUST_ACCELERATION_MODULE_NAME
from core.acceleration_settings import current_acceleration_settings
from core.acceleration_warning_state import set_rust_acceleration_warning


GridArrays = tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]
StatsTuple = tuple[float, float, float, float]
MeshTuple = tuple[np.ndarray, np.ndarray]
CleanMeshTuple = tuple[np.ndarray, np.ndarray, bool]
TopologyTuple = tuple[bool, bool, bool, int]
SubdivisionTuple = tuple[np.ndarray, np.ndarray, np.ndarray]
VolumeParameters = tuple[str, tuple[float, float, float], tuple[float, float, float]]
WaveNumberGrid = np.ndarray | tuple[np.ndarray, np.ndarray, np.ndarray]

# Sentinel distinguishing "Rust unavailable, use fallback" from a genuine
# Rust-computed ``None`` (no usable gradient).
GRADIENT_UNAVAILABLE: object = object()


class RustGridBackend:
    """Calls the optional Rust grid module when it is installed and enabled."""

    def __init__(self, module: Any | None = None):
        self._module = module

    def binary_stl_writer(self, path: Path, solid_name: str) -> Any | None:
        """Open a native STL writer when the installed module supports it."""
        writer = self._field_function("BinaryStlWriter")
        return None if writer is None else writer(path, solid_name)

    def indexed_mesh_encoder(
        self, mesh_format: str, vertex_count: int, face_count: int, object_name: str | None = None,
    ) -> Any | None:
        """Return a native batch encoder when the installed module supports it."""
        encoder = self._field_function("IndexedMeshEncoder")
        return None if encoder is None else encoder(mesh_format, vertex_count, face_count, object_name)

    def cartesian_sample_matrix(self, level_counts: tuple[int, ...], max_rows: int) -> Any | None:
        matrix = self._field_function("CartesianSampleMatrix")
        return None if matrix is None else matrix(level_counts, max_rows)

    def tpms_morph_sampler(self) -> Callable | None:
        return self._field_function("sample_tpms_morph_grid")

    def morph_mesh_operation(self, name: str) -> Callable | None:
        return self._field_function(name)

    def section_cap_builder(self) -> Any | None:
        return self._field_function("build_section_cap")

    def write_fea_mesh(
        self, path: Path, solver: str, heading: str, points: np.ndarray, cells: np.ndarray,
    ) -> bool:
        """Write an Abaqus or ANSYS mesh deck with the native exporter."""
        write = self._field_function("write_fea_mesh")
        if write is None:
            return False
        write(path, solver, heading, np.ascontiguousarray(points, dtype=np.float64),
              np.ascontiguousarray(cells, dtype=np.int64))
        return True

    def select_fea_cells(
        self, types: np.ndarray, packed: np.ndarray, target: int, width: int,
    ) -> np.ndarray | None:
        select = self._field_function("select_fea_cells")
        if select is None:
            return None
        return select(np.ascontiguousarray(types, dtype=np.int64),
                      np.ascontiguousarray(packed, dtype=np.int64), target, width)

    def blend_merge_fields(
        self, method: str, left: np.ndarray, right: np.ndarray, weight: np.ndarray,
        parameter: float = 0.0, other: float = 0.0, *, intersection: bool = False,
    ) -> np.ndarray | None:
        weight_types = (np.float32, np.float64) if method == "linear" else (np.float32,)
        if not _merge_arrays_match((left, right), (np.float32,)):
            return None
        if not _merge_arrays_match((weight,), weight_types):
            return None
        if not (left.ndim or right.ndim or weight.ndim):
            return None
        function = self._field_function("blend_merge_fields")
        if function is None:
            return None
        try:
            return function(method, left, right, weight, parameter, other, intersection)
        except Exception as exc:
            set_rust_acceleration_warning(f"Rust field blend failed: {exc}")
            return None

    def merge_voxel_fields(
        self, method: str, left: np.ndarray, right: np.ndarray,
        left_threshold: np.ndarray, right_threshold: np.ndarray,
    ) -> tuple[np.ndarray, np.ndarray] | None:
        if not _merge_arrays_match((left, right, left_threshold, right_threshold), (np.float32,)):
            return None
        if not (left.ndim or right.ndim):
            return None
        function = self._field_function("merge_voxel_fields")
        if function is None:
            return None
        try:
            return function(method, left, right, left_threshold, right_threshold)
        except Exception as exc:
            set_rust_acceleration_warning(f"Rust voxel Boolean failed: {exc}")
            return None

    def merge_transition_weights(
        self, coordinate: np.ndarray, start: float, width: float, profile: str,
        parameters: tuple[float, float, float],
    ) -> np.ndarray | None:
        if not _merge_arrays_match((coordinate,), (np.float32, np.float64)) or not coordinate.ndim:
            return None
        if np.result_type(coordinate.dtype, start, width) != coordinate.dtype:
            return None
        return self._call_merge_kernel("merge_transition_weights", coordinate, start, width, profile, parameters)

    def merge_gaussian_mask(
        self, coordinates: tuple[np.ndarray, np.ndarray, np.ndarray], lengths: tuple[float, float, float],
        center: tuple[float, float, float], anisotropy: tuple[float, float, float], sigma_sq: float,
    ) -> np.ndarray | None:
        if not _merge_arrays_match(coordinates, (np.float32, np.float64)):
            return None
        dtype = coordinates[0].dtype
        if any(axis.dtype != dtype for axis in coordinates) or not any(axis.ndim for axis in coordinates):
            return None
        if any(np.result_type(dtype, length) != dtype for length in lengths):
            return None
        return self._call_merge_kernel("merge_gaussian_mask", *coordinates, lengths, center, anisotropy, sigma_sq)

    def merge_coordinate_spacing(self, coordinate: np.ndarray, epsilon: float) -> float | None:
        if not _merge_arrays_match((coordinate,), (np.float32, np.float64)):
            return None
        return self._call_merge_kernel("merge_coordinate_spacing", coordinate, epsilon)

    def merge_pseudo_distance(
        self, field: np.ndarray, lengths: tuple[float, float, float], floor: float,
    ) -> np.ndarray | None:
        if not _merge_arrays_match((field,), (np.float32,)) or not field.ndim:
            return None
        return self._call_merge_kernel("merge_pseudo_distance", field, lengths, floor)

    def merge_axial_coordinate(
        self, values: np.ndarray, start: float, span: float, reversed: bool = False,
    ) -> np.ndarray | None:
        if not _merge_arrays_match((values,), (np.float32, np.float64)) or not values.ndim:
            return None
        return self._call_merge_kernel("merge_axial_coordinate", values, start, span, reversed)

    def merge_projected_coordinate(
        self, axes: tuple[np.ndarray, ...], center: tuple[float, float, float],
        span: tuple[float, float, float], projection: str,
    ) -> np.ndarray | None:
        if not _matching_coordinate_arrays(axes):
            return None
        if projection == "cartesian" and axes[0].shape != axes[1].shape:
            return None
        return self._call_merge_kernel("merge_projected_coordinate", axes, center, span, projection)

    def merge_volume_coordinate(
        self, axes: tuple[np.ndarray, np.ndarray, np.ndarray], volume: VolumeParameters, minimum_span: float,
    ) -> np.ndarray | None:
        if not _matching_coordinate_arrays(axes):
            return None
        if volume[0] == "Box" and any(axis.shape != axes[0].shape for axis in axes[1:]):
            return None
        return self._call_merge_kernel("merge_volume_coordinate", axes, volume, minimum_span)

    def merge_volume_mask(
        self, axes: tuple[np.ndarray, np.ndarray, np.ndarray],
        volume: VolumeParameters, subtract: VolumeParameters | None,
    ) -> np.ndarray | None:
        if not _matching_coordinate_arrays(axes):
            return None
        return self._call_merge_kernel("merge_volume_mask", axes, volume, subtract)

    def merge_range_mask(
        self, axes: tuple[np.ndarray, np.ndarray, np.ndarray], center: tuple[float, float, float],
        limits: tuple[float, float], half_height: float,
    ) -> np.ndarray | None:
        if not _matching_coordinate_arrays(axes):
            return None
        return self._call_merge_kernel("merge_range_mask", axes, center, limits, half_height)

    def merge_owned_values(
        self, merged: np.ndarray, left: np.ndarray, right: np.ndarray,
        left_mask: np.ndarray, right_mask: np.ndarray,
    ) -> np.ndarray | None:
        if not _merge_arrays_match((merged, left, right), (np.float32,)):
            return None
        if not _merge_arrays_match((left_mask, right_mask), (np.bool_,)):
            return None
        return self._call_merge_kernel("merge_owned_values", merged, left, right, left_mask, right_mask)

    def sample_scalar_volume(
        self, field: np.ndarray, coordinates: tuple[np.ndarray, np.ndarray, np.ndarray],
        mode: str, cval: float, *, disk: bool = False,
    ) -> np.ndarray | None:
        if not _matching_coordinate_arrays(coordinates) or not _is_volume_field(field):
            return None
        return self._call_merge_kernel("sample_scalar_volume", field, coordinates, mode, cval, disk)

    def sample_mesh_scalar_field(
        self, field: np.ndarray, vertices: np.ndarray, lower: np.ndarray, upper: np.ndarray,
    ) -> np.ndarray | None:
        if not _is_volume_field(field) or not _merge_arrays_match((vertices,), (np.float32,)):
            return None
        if vertices.ndim != 2 or vertices.shape[1] != 3 or lower.shape != (3,) or upper.shape != (3,):
            return None
        return self._call_merge_kernel("sample_mesh_scalar_field", field, vertices, lower.tolist(), upper.tolist())

    def sample_placed_fields(
        self, fields: tuple[np.ndarray, np.ndarray, np.ndarray],
        coordinates: tuple[np.ndarray, np.ndarray, np.ndarray], origin: tuple[float, float, float],
        lengths: tuple[float, float, float], grid_shape: tuple[int, int, int],
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray] | None:
        if not all(_is_volume_field(field) and field.shape == grid_shape for field in fields):
            return None
        if not _matching_coordinate_arrays(coordinates):
            return None
        if any(axis.shape != coordinates[0].shape for axis in coordinates[1:]):
            return None
        return self._call_merge_kernel("sample_placed_fields", fields, coordinates, origin, lengths)

    def normalize_contact_field(
        self, field: np.ndarray, scale: float | None, minimum_scale: float,
    ) -> np.ndarray | None:
        if not _merge_arrays_match((field,), (np.float32,)) or not field.ndim:
            return None
        return self._call_merge_kernel("normalize_contact_field", field, scale, minimum_scale)

    def minimum_contact_field(self, fields: Sequence[np.ndarray]) -> np.ndarray | None:
        if not _matching_contact_fields(fields):
            return None
        return self._call_merge_kernel("minimum_contact_field", fields)

    def closest_region_indices(self, fields: Sequence[np.ndarray]) -> np.ndarray | None:
        if not _matching_contact_fields(fields):
            return None
        return self._call_merge_kernel("closest_region_indices", fields)

    def extend_contact_field(self, field: np.ndarray, axis: int, voxels: float) -> np.ndarray | None:
        if not _is_volume_field(field):
            return None
        return self._call_merge_kernel("extend_contact_field", field, axis, voxels)

    def disk_volume_quantile(
        self, item_size: int, size: int, target: int, fraction: float, method: str,
        reader: Callable[[int, int], tuple[np.ndarray, np.ndarray | None]],
    ) -> float | None:
        function = self._field_function("disk_volume_quantile")
        if function is None:
            return None
        return function(item_size, size, target, fraction, method, reader)

    def disk_gaussian_filter(self) -> Callable[..., np.ndarray] | None:
        return self._field_function("gaussian_voxel_tile")

    def disk_fft_plan(self, length: int, component_bytes: int, inverse: bool) -> Any | None:
        planner = self._field_function("DiskFftPlan")
        return None if planner is None else planner(length, component_bytes, inverse)

    def cahn_hilliard_chemical_bulk(self, field: np.ndarray) -> tuple[np.ndarray, float] | None:
        if not _merge_arrays_match((field,), (np.float64,)) or not field.ndim or not field.size:
            return None
        return self._call_merge_kernel("cahn_hilliard_chemical_bulk", field)

    def cahn_hilliard_step_spectrum(
        self, field: np.ndarray, bulk: np.ndarray, waves: WaveNumberGrid,
        time_mobility: float, epsilon_squared: float, stabilization: float,
    ) -> np.ndarray | None:
        if not _merge_arrays_match((field, bulk), (np.complex128,)) or field.shape != bulk.shape:
            return None
        if isinstance(waves, tuple):
            if not _merge_arrays_match(waves, (np.float64,)) or any(axis.ndim != 1 for axis in waves):
                return None
            if tuple(len(axis) for axis in waves) != field.shape:
                return None
        elif not _merge_arrays_match((waves,), (np.float64,)) or waves.shape != field.shape or not field.ndim:
            return None
        return self._call_merge_kernel(
            "cahn_hilliard_step_spectrum", field, bulk, waves, time_mobility, epsilon_squared, stabilization,
        )

    def distance_axis_batch(
        self, cost: np.ndarray, axis: int, weight: float, source_ids: np.ndarray | None,
    ) -> tuple[np.ndarray, np.ndarray | None] | None:
        if not _merge_arrays_match((cost,), (np.float64,)) or cost.ndim != 3:
            return None
        if source_ids is not None and not _merge_arrays_match((source_ids,), (np.int64,)):
            return None
        return self._call_merge_kernel("distance_axis_batch", cost, axis, weight, source_ids)

    def label_voxel_tile(
        self, solid: np.ndarray, origin: tuple[int, int, int], volume_shape: tuple[int, int, int],
        first_id: int, plate_axis: int, plate: int,
    ) -> tuple[np.ndarray, np.ndarray] | None:
        if not _merge_arrays_match((solid,), (np.bool_,)) or solid.ndim != 3:
            return None
        return self._call_merge_kernel(
            "label_voxel_tile", solid, origin, volume_shape, first_id, plate_axis, plate,
        )

    def voxel_seam_pairs(self, previous: np.ndarray, current: np.ndarray) -> np.ndarray | None:
        if not _merge_arrays_match((previous, current), (np.int64,)) or previous.ndim != 2:
            return None
        return self._call_merge_kernel("voxel_seam_pairs", previous, current)

    def voxel_bridge_candidates(
        self, labels: np.ndarray, distances: np.ndarray, destinations: np.ndarray,
        origin: tuple[int, int, int], volume_shape: tuple[int, int, int], anchor: int,
    ) -> list[tuple[int, float, int, int]] | None:
        if not _merge_arrays_match((labels, destinations), (np.int64,)):
            return None
        if not _merge_arrays_match((distances,), (np.float64,)) or distances.ndim != 3:
            return None
        return self._call_merge_kernel(
            "voxel_bridge_candidates", labels, distances, destinations, origin, volume_shape, anchor,
        )

    def add_voxel_bridge_halo(self, solid: np.ndarray, halo: np.ndarray) -> tuple[np.ndarray, int] | None:
        if not _merge_arrays_match((solid, halo), (np.bool_,)) or solid.ndim != 3:
            return None
        return self._call_merge_kernel("add_voxel_bridge_halo", solid, halo)

    def _call_merge_kernel(self, name: str, *arguments: Any) -> Any | None:
        function = self._field_function(name)
        if function is None:
            return None
        try:
            return function(*arguments)
        except Exception as exc:
            set_rust_acceleration_warning(f"Rust {name} failed: {exc}")
            return None

    def build_uniform_grid(
        self,
        cell_size: Union[float, np.ndarray],
        dims: Union[Sequence[float], np.ndarray],
        point_counts: np.ndarray,
    ) -> GridArrays | None:
        """Return Rust-built uniform grid arrays, or None when unavailable."""
        if not current_acceleration_settings().rust_enabled:
            return None
        module = self._resolve_module()
        if module is None:
            return None
        try:
            return self._build_uniform_grid(module, cell_size, dims, point_counts)
        except Exception as exc:
            set_rust_acceleration_warning(f"Rust grid acceleration failed: {exc}")
            return None

    def build_boundary_field(
        self,
        real_x: np.ndarray,
        real_y: np.ndarray,
        real_z: np.ndarray,
        lengths: np.ndarray,
        boundary_type: str,
        radius_value: float,
    ) -> np.ndarray | None:
        """Return a Rust-built boundary field, or None when unavailable."""
        module = self._module_for_call()
        if module is None:
            return None
        try:
            return module.build_boundary_field(real_x, real_y, real_z, lengths, boundary_type, float(radius_value))
        except Exception as exc:
            set_rust_acceleration_warning(f"Rust boundary acceleration failed: {exc}")
            return None

    def find_density_threshold(self, field_values: np.ndarray, mask: np.ndarray, density_pct: float) -> float | None:
        """Return a Rust-computed density threshold, or None when unavailable."""
        module = self._module_for_call()
        if module is None:
            return None
        try:
            return float(module.find_density_threshold(field_values, mask, float(density_pct)))
        except Exception as exc:
            set_rust_acceleration_warning(f"Rust threshold acceleration failed: {exc}")
            return None

    def tpms_tile_generator(self, *, varying=False):
        module = self._module_for_call()
        if module is None or (varying and not getattr(module, "TPMS_TILE_PER_VOXEL_THRESHOLDS", False)):
            return None
        return getattr(module, "generate_tpms_tile", None)

    def tpms_contour(self):
        return self._field_function("extract_tpms_contour")

    def fusion_tile_generator(self):
        return self._field_function("finish_fusion_tile")

    def porous_tile_generator(self, *, binary=False):
        name = "finish_binary_porous_tile" if binary else "finish_porous_tile"
        return self._field_function(name)

    def porous_voronoi_gap(self, coordinates, seeds):
        return self._call_merge_kernel("porous_voronoi_gap", coordinates, seeds)

    def porous_threshold_binary(self, field, mask, threshold):
        return self._call_merge_kernel("porous_threshold_binary", field, mask, threshold)

    def fusion_component_signed(self, field, threshold, kind, negative):
        return self._call_merge_kernel("fusion_component_signed", field, threshold, kind, negative)

    def interpolate_fusion_fields(self, left, right, weight):
        return self._call_merge_kernel("interpolate_fusion_fields", left, right, weight)

    def mask_fusion_fields(self, fields, mask, kind):
        return self._call_merge_kernel("mask_fusion_fields", fields, mask, kind)

    def evaluate_tpms_field(
        self,
        name: str,
        x_grid: np.ndarray,
        y_grid: np.ndarray,
        z_grid: np.ndarray,
    ) -> np.ndarray | None:
        """Return a Rust-computed TPMS field, or None when unavailable."""
        function = self._field_function("evaluate_tpms_field")
        return _call_field(function, name, x_grid, y_grid, z_grid, "TPMS")

    def evaluate_lattice_field(
        self,
        name: str,
        x_grid: np.ndarray,
        y_grid: np.ndarray,
        z_grid: np.ndarray,
    ) -> np.ndarray | None:
        """Return a Rust-computed strut-lattice field when supported."""
        function = self._field_function("evaluate_lattice_field")
        return _call_field(function, name, x_grid, y_grid, z_grid, "lattice")

    def evaluate_weighted_voronoi_field(
        self,
        points: np.ndarray,
        seeds: np.ndarray,
        weights: np.ndarray,
    ) -> np.ndarray | None:
        """Return a Rayon-parallel exact weighted power-distance field."""
        module = self._module_for_call()
        function = None if module is None else getattr(module, "evaluate_weighted_voronoi_field", None)
        if function is None:
            return None
        try:
            result = function(*_weighted_voronoi_arrays(points, seeds, weights))
            return np.asarray(result, dtype=np.float32)
        except Exception as exc:
            set_rust_acceleration_warning(f"Rust weighted Voronoi acceleration failed: {exc}")
            return None

    def build_cartesian_gradient_field(
        self,
        normalized_axes: tuple[np.ndarray, np.ndarray, np.ndarray],
        start_thresholds: np.ndarray,
        middle_thresholds: np.ndarray,
        end_thresholds: np.ndarray,
        active_axes: np.ndarray,
    ) -> np.ndarray | None:
        """Return a Rust-built Cartesian Gradient field, or None when unavailable."""
        module = self._module_for_call()
        function = None if module is None else getattr(module, "build_cartesian_gradient_field", None)
        if function is None:
            return None
        try:
            result = function(
                *tuple(np.ascontiguousarray(axis, dtype=np.float32) for axis in normalized_axes),
                np.ascontiguousarray(start_thresholds, dtype=np.float32),
                np.ascontiguousarray(middle_thresholds, dtype=np.float32),
                np.ascontiguousarray(end_thresholds, dtype=np.float32),
                np.ascontiguousarray(active_axes, dtype=bool),
            )
            return np.asarray(result, dtype=np.float32)
        except Exception as exc:
            set_rust_acceleration_warning(f"Rust Gradient acceleration failed: {exc}")
            return None

    def build_cartesian_gradient_signed_field(
        self,
        field_values: np.ndarray,
        boundary_field: np.ndarray,
        normalized_axes: tuple[np.ndarray, np.ndarray, np.ndarray],
        start_thresholds: np.ndarray,
        middle_thresholds: np.ndarray,
        end_thresholds: np.ndarray,
        active_axes: np.ndarray,
        morphology: str,
        phase: str,
    ) -> np.ndarray | None:
        """Return a fused Rust Cartesian Gradient signed field."""
        module = self._module_for_call()
        function = None if module is None else getattr(
            module, "build_cartesian_gradient_signed_field", None,
        )
        if function is None:
            return None
        return _call_gradient_signed(
            function, field_values, boundary_field, normalized_axes,
            start_thresholds, middle_thresholds, end_thresholds,
            active_axes, morphology, phase,
        )

    def weld_vertices(
        self,
        vertices: np.ndarray,
        faces: np.ndarray,
        decimals: int,
    ) -> MeshTuple | None:
        """Return a Rust-welded triangle mesh, or None when unavailable."""
        module = self._module_for_call()
        function = None if module is None else getattr(module, "weld_vertices", None)
        return None if function is None else _call_weld(function, vertices, faces, decimals)

    def clean_generated_mesh(
        self,
        vertices: np.ndarray,
        faces: np.ndarray,
    ) -> CleanMeshTuple | None:
        """Return an exact Rust-cleaned float32 mesh and recovery decision."""
        module = self._module_for_call()
        function = None if module is None else getattr(module, "clean_generated_mesh", None)
        return None if function is None else _call_generated_mesh_cleanup(function, vertices, faces)

    def subdivide_triangles(
        self,
        vertices: np.ndarray,
        faces: np.ndarray,
        selected_faces: Sequence[int],
    ) -> SubdivisionTuple | None:
        """Return Rust-subdivided triangle arrays, or None when unavailable."""
        module = self._module_for_call()
        function = None if module is None else getattr(module, "subdivide_triangles", None)
        return None if function is None else _call_subdivision(
            function, vertices, faces, selected_faces,
        )

    def select_smooth_faces(
        self,
        faces: np.ndarray,
        normals: np.ndarray,
        seed_face: int,
        minimum_dot: float,
    ) -> np.ndarray | None:
        """Return Rust-selected smooth face ids, or None when unavailable."""
        module = self._module_for_call()
        function = None if module is None else getattr(module, "select_smooth_faces", None)
        return None if function is None else _call_smooth_selection(
            function, faces, normals, seed_face, minimum_dot,
        )

    def crop_partition_surface(
        self,
        vertices: np.ndarray,
        faces: np.ndarray,
        lower: np.ndarray,
        upper: np.ndarray,
        lower_active: np.ndarray,
        upper_active: np.ndarray,
    ) -> MeshTuple | None:
        """Return a Rust-cropped and compacted partition mesh."""
        module = self._module_for_call()
        function = None if module is None else getattr(module, "crop_partition_surface", None)
        return None if function is None else _call_partition_crop(
            function, vertices, faces, lower, upper, lower_active, upper_active,
        )

    def weld_vertices_by_tolerance(
        self,
        vertices: np.ndarray,
        faces: np.ndarray,
        tolerance: float,
    ) -> MeshTuple | None:
        """Return a Rust tolerance-welded mesh, or None when unavailable."""
        module = self._module_for_call()
        function = None if module is None else getattr(module, "weld_vertices_by_tolerance", None)
        return None if function is None else _call_tolerance_weld(
            function, vertices, faces, tolerance,
        )

    def analyze_mesh_topology(
        self,
        vertices: np.ndarray,
        faces: np.ndarray,
        minimum_volume: float,
        relative_tolerance: float,
    ) -> TopologyTuple | None:
        """Return Rust topology measurements, or None when unavailable."""
        module = self._module_for_call()
        function = None if module is None else getattr(module, "analyze_mesh_topology", None)
        return None if function is None else _call_topology(function, vertices, faces, minimum_volume, relative_tolerance)

    def calculate_surface_area(
        self,
        vertices: np.ndarray,
        faces: np.ndarray,
    ) -> float | None:
        """Return native parallel surface area, or None when unavailable."""
        module = self._module_for_call()
        function = None if module is None else getattr(module, "calculate_surface_area", None)
        return None if function is None else _call_surface_area(function, vertices, faces)

    def outward_faces(self, vertices: np.ndarray, faces: np.ndarray) -> np.ndarray | None:
        """Return Rust-oriented faces, or None when unavailable."""
        module = self._module_for_call()
        function = None if module is None else getattr(module, "outward_faces", None)
        return None if function is None else _call_outward_faces(function, vertices, faces)

    def packed_edge_counts(self, edges: np.ndarray) -> tuple[np.ndarray, np.ndarray] | None:
        """Count edges whose endpoints fit in an unsigned 32-bit index."""
        function = self._field_function("packed_edge_counts")
        if function is None:
            return None
        try:
            return function(np.ascontiguousarray(edges, dtype=np.uint32))
        except Exception as exc:
            set_rust_acceleration_warning(f"Rust edge incidence acceleration failed: {exc}")
            return None

    def group_mesh_block_vertices(self, keys: np.ndarray) -> tuple[np.ndarray, np.ndarray] | None:
        return self._call_merge_kernel("group_mesh_block_vertices", keys)

    def compact_welded_mesh_block(self, vertices: np.ndarray, faces: np.ndarray,
                                  inverse: np.ndarray) -> tuple[np.ndarray, np.ndarray] | None:
        return self._call_merge_kernel("compact_welded_mesh_block", vertices,
                                       np.ascontiguousarray(faces), inverse)

    def mesh_block_face_topology(self, faces: np.ndarray):
        return self._call_merge_kernel("mesh_block_face_topology", faces)

    def mesh_block_seam_edge_routes(self, vertices: np.ndarray, edges: np.ndarray, can_match_previous: np.ndarray,
                                    previous_bounds: np.ndarray, future_bounds: np.ndarray):
        return self._call_merge_kernel("mesh_block_seam_edge_routes", vertices, edges, can_match_previous,
                                       previous_bounds, future_bounds)

    def zero_area_triangle_mask(self, vertices: np.ndarray, faces: np.ndarray) -> np.ndarray | None:
        """Return a float64 geometric predicate without rounding input coordinates."""
        function = self._field_function("zero_area_triangle_mask")
        if function is None:
            return None
        try:
            return function(np.ascontiguousarray(vertices), np.ascontiguousarray(faces))
        except Exception as exc:
            set_rust_acceleration_warning(f"Rust triangle predicate failed: {exc}")
            return None

    def triangle_batch_metrics(self, vertices: np.ndarray, faces: np.ndarray) -> tuple[float, int] | None:
        """Measure a contiguous disk-validation batch without converting its coordinates."""
        if not _merge_arrays_match((vertices,), (np.float64,)) or not _merge_arrays_match((faces,), (np.int32,)):
            return None
        if not vertices.flags.c_contiguous or not faces.flags.c_contiguous:
            return None
        return self._call_merge_kernel("triangle_batch_metrics", vertices, faces)

    def calculate_mesh_stats(
        self,
        field_values: np.ndarray,
        thickness_field: np.ndarray | float,
        mask: np.ndarray,
        cell_size: np.ndarray,
        dims: np.ndarray,
        point_counts: np.ndarray,
        faces: np.ndarray,
        vertices: np.ndarray,
        signed_field_override: np.ndarray | None,
    ) -> StatsTuple | None:
        """Return Rust-computed mesh stats, or None when unavailable."""
        module = self._module_for_call()
        if module is None:
            return None
        try:
            return _stats_tuple(module, field_values, thickness_field, mask, cell_size, dims, point_counts, faces, vertices, signed_field_override)
        except Exception as exc:
            set_rust_acceleration_warning(f"Rust mesh-stat acceleration failed: {exc}")
            return None

    def surface_gradient_median(
        self,
        field_values: np.ndarray,
        mask: np.ndarray,
        ax: np.ndarray,
        ay: np.ndarray,
        az: np.ndarray,
    ) -> float | None | object:
        """Return the Rust robust surface-gradient median.

        Returns :data:`GRADIENT_UNAVAILABLE` when Rust is disabled, the module
        lacks the function (older build), or the call fails — the caller then
        uses its NumPy fallback. A genuine ``None`` means Rust ran but found no
        usable gradient.
        """
        module = self._module_for_call()
        if module is None:
            return GRADIENT_UNAVAILABLE
        function = getattr(module, "surface_gradient_median", None)
        if function is None:
            return GRADIENT_UNAVAILABLE
        try:
            result = function(
                np.ascontiguousarray(field_values, dtype=np.float32),
                np.ascontiguousarray(mask, dtype=bool),
                np.ascontiguousarray(ax, dtype=np.float32),
                np.ascontiguousarray(ay, dtype=np.float32),
                np.ascontiguousarray(az, dtype=np.float32),
            )
        except Exception as exc:
            set_rust_acceleration_warning(f"Rust gradient acceleration failed: {exc}")
            return GRADIENT_UNAVAILABLE
        return None if result is None else float(result)

    def _module_for_call(self) -> Any | None:
        if not current_acceleration_settings().rust_enabled:
            return None
        return self._resolve_module()

    def _field_function(self, name: str) -> Any | None:
        module = self._module_for_call()
        return None if module is None else getattr(module, name, None)

    def _resolve_module(self) -> Any | None:
        if self._module is not None:
            return self._module
        try:
            gitterburg_accel = importlib.import_module(RUST_ACCELERATION_MODULE_NAME)
        except ImportError as exc:
            set_rust_acceleration_warning(f"Rust acceleration module is unavailable: {exc}")
            return None
        self._module = gitterburg_accel
        return self._module

    @staticmethod
    def _build_uniform_grid(
        module: Any,
        cell_size: Union[float, np.ndarray],
        dims: Union[Sequence[float], np.ndarray],
        point_counts: np.ndarray,
    ) -> GridArrays:
        cell_array = _coerce_cell_array(cell_size)
        dims_array = np.asarray(dims, dtype=np.float64)
        counts = np.asarray(point_counts, dtype=np.int32)
        return module.build_uniform_grid(cell_array, dims_array, counts)


def _merge_arrays_match(arrays: Sequence[np.ndarray], dtypes: tuple[type, ...]) -> bool:
    return all(type(array) is np.ndarray and array.dtype in dtypes and array.flags.aligned for array in arrays)


def _matching_coordinate_arrays(axes: tuple[np.ndarray, ...]) -> bool:
    return (
        _merge_arrays_match(axes, (np.float32, np.float64))
        and any(axis.ndim for axis in axes)
        and all(axis.dtype == axes[0].dtype for axis in axes[1:])
    )


def _is_volume_field(field: np.ndarray) -> bool:
    return _merge_arrays_match((field,), (np.float32,)) and field.ndim == 3


def _matching_contact_fields(fields: Sequence[np.ndarray]) -> bool:
    return (
        bool(fields)
        and _merge_arrays_match(fields, (np.float32,))
        and fields[0].ndim > 0
        and all(field.shape == fields[0].shape for field in fields[1:])
    )


def _coerce_cell_array(cell_size: Union[float, np.ndarray]) -> np.ndarray:
    if np.isscalar(cell_size):
        return np.array([cell_size, cell_size, cell_size], dtype=np.float64)
    return np.asarray(cell_size, dtype=np.float64)


def _field_arrays(
    x_grid: np.ndarray,
    y_grid: np.ndarray,
    z_grid: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    return tuple(
        np.ascontiguousarray(grid, dtype=np.float32)
        for grid in (x_grid, y_grid, z_grid)
    )


def _call_field(
    function: Any | None,
    name: str,
    x_grid: np.ndarray,
    y_grid: np.ndarray,
    z_grid: np.ndarray,
    label: str,
) -> np.ndarray | None:
    if function is None:
        return None
    try:
        grids = _field_arrays(x_grid, y_grid, z_grid)
        return np.asarray(function(name, *grids), dtype=np.float32)
    except Exception as exc:
        set_rust_acceleration_warning(f"Rust {label} acceleration failed: {exc}")
        return None


def _call_gradient_signed(
    function: Any,
    field_values: np.ndarray,
    boundary_field: np.ndarray,
    normalized_axes: tuple[np.ndarray, np.ndarray, np.ndarray],
    start_thresholds: np.ndarray,
    middle_thresholds: np.ndarray,
    end_thresholds: np.ndarray,
    active_axes: np.ndarray,
    morphology: str,
    phase: str,
) -> np.ndarray | None:
    try:
        result = function(
            np.ascontiguousarray(field_values, dtype=np.float32),
            np.ascontiguousarray(boundary_field, dtype=np.float32),
            *tuple(np.ascontiguousarray(axis, dtype=np.float32) for axis in normalized_axes),
            np.ascontiguousarray(start_thresholds, dtype=np.float32),
            np.ascontiguousarray(middle_thresholds, dtype=np.float32),
            np.ascontiguousarray(end_thresholds, dtype=np.float32),
            np.ascontiguousarray(active_axes, dtype=bool),
            str(morphology),
            str(phase),
        )
        return np.asarray(result, dtype=np.float32)
    except Exception as exc:
        set_rust_acceleration_warning(f"Rust fused Gradient acceleration failed: {exc}")
        return None


def _call_weld(
    function: Any,
    vertices: np.ndarray,
    faces: np.ndarray,
    decimals: int,
) -> MeshTuple | None:
    if vertices.dtype != np.dtype(np.float32):
        return None
    try:
        welded = function(*_mesh_arrays(vertices, faces), int(decimals))
        return np.asarray(welded[0], dtype=np.float32), np.asarray(welded[1], dtype=np.int32)
    except Exception as exc:
        set_rust_acceleration_warning(f"Rust vertex welding failed: {exc}")
        return None


def _call_generated_mesh_cleanup(
    function: Any,
    vertices: np.ndarray,
    faces: np.ndarray,
) -> CleanMeshTuple | None:
    if vertices.dtype != np.dtype(np.float32):
        return None
    try:
        cleaned = function(*_mesh_arrays(vertices, faces))
        if cleaned[0] is None:
            return vertices, faces, False
        return (
            np.asarray(cleaned[0], dtype=np.float32),
            np.asarray(cleaned[1], dtype=np.int32),
            bool(cleaned[2]),
        )
    except Exception as exc:
        set_rust_acceleration_warning(f"Rust generated-mesh cleanup failed: {exc}")
        return None


def _call_subdivision(
    function: Any,
    vertices: np.ndarray,
    faces: np.ndarray,
    selected_faces: Sequence[int],
) -> SubdivisionTuple | None:
    try:
        selected = np.ascontiguousarray(tuple(selected_faces), dtype=np.int64)
        result = function(*_mesh_arrays(vertices, faces), selected)
        return _subdivision_arrays(result)
    except Exception as exc:
        set_rust_acceleration_warning(f"Rust triangle subdivision failed: {exc}")
        return None


def _subdivision_arrays(result: Any) -> SubdivisionTuple:
    return (
        np.asarray(result[0], dtype=np.float32),
        np.asarray(result[1], dtype=np.int32),
        np.asarray(result[2], dtype=np.int64),
    )


def _call_smooth_selection(
    function: Any,
    faces: np.ndarray,
    normals: np.ndarray,
    seed_face: int,
    minimum_dot: float,
) -> np.ndarray | None:
    try:
        face_values = np.ascontiguousarray(faces, dtype=np.int32)
        normal_values = np.ascontiguousarray(normals, dtype=np.float64)
        result = function(face_values, normal_values, seed_face, minimum_dot)
        return np.asarray(result, dtype=np.int64)
    except Exception as exc:
        set_rust_acceleration_warning(f"Rust feature-surface selection failed: {exc}")
        return None


def _call_tolerance_weld(
    function: Any,
    vertices: np.ndarray,
    faces: np.ndarray,
    tolerance: float,
) -> MeshTuple | None:
    if vertices.dtype != np.dtype(np.float32):
        return None
    try:
        welded = function(*_mesh_arrays(vertices, faces), float(tolerance))
        return np.asarray(welded[0], dtype=np.float32), np.asarray(welded[1], dtype=np.int32)
    except Exception as exc:
        set_rust_acceleration_warning(f"Rust tolerance welding failed: {exc}")
        return None


def _call_partition_crop(
    function, vertices, faces, lower, upper, lower_active, upper_active,
) -> MeshTuple | None:
    try:
        result = function(
            *_mesh_arrays(vertices, faces),
            np.asarray(lower, dtype=np.float32),
            np.asarray(upper, dtype=np.float32),
            np.asarray(lower_active, dtype=bool),
            np.asarray(upper_active, dtype=bool),
        )
        return np.asarray(result[0], dtype=np.float32), np.asarray(result[1], dtype=np.int32)
    except Exception as exc:
        set_rust_acceleration_warning(f"Rust partition cropping failed: {exc}")
        return None


def _call_topology(
    function: Any,
    vertices: np.ndarray,
    faces: np.ndarray,
    minimum_volume: float,
    relative_tolerance: float,
) -> TopologyTuple | None:
    try:
        result = function(*_mesh_arrays(vertices, faces), minimum_volume, relative_tolerance)
        return bool(result[0]), bool(result[1]), bool(result[2]), int(result[3])
    except Exception as exc:
        set_rust_acceleration_warning(f"Rust mesh topology failed: {exc}")
        return None


def _call_surface_area(
    function: Any,
    vertices: np.ndarray,
    faces: np.ndarray,
) -> float | None:
    try:
        return float(function(*_mesh_arrays(vertices, faces, np.float64)))
    except Exception as exc:
        set_rust_acceleration_warning(f"Rust surface-area acceleration failed: {exc}")
        return None


def _call_outward_faces(function: Any, vertices: np.ndarray, faces: np.ndarray) -> np.ndarray | None:
    try:
        return np.asarray(function(*_mesh_arrays(vertices, faces)), dtype=np.int32)
    except Exception as exc:
        set_rust_acceleration_warning(f"Rust mesh orientation failed: {exc}")
        return None


def _mesh_arrays(vertices: np.ndarray, faces: np.ndarray, vertex_dtype=np.float32) -> tuple[np.ndarray, np.ndarray]:
    return (
        np.ascontiguousarray(vertices, dtype=vertex_dtype),
        np.ascontiguousarray(faces, dtype=np.int32),
    )


def _weighted_voronoi_arrays(points, seeds, weights):
    return (
        np.ascontiguousarray(points, dtype=np.float32),
        np.ascontiguousarray(seeds, dtype=np.float32),
        np.ascontiguousarray(weights, dtype=np.float32),
    )


def _stats_tuple(
    module: Any,
    field_values: np.ndarray,
    thickness_field: np.ndarray | float,
    mask: np.ndarray,
    cell_size: np.ndarray,
    dims: np.ndarray,
    point_counts: np.ndarray,
    faces: np.ndarray,
    vertices: np.ndarray,
    signed_field_override: np.ndarray | None,
) -> StatsTuple:
    thickness_array, thickness_scalar = _split_thickness(thickness_field)
    mesh_vertices, mesh_faces = _mesh_arrays(vertices, faces, np.float64)
    result = module.calculate_mesh_stats(
        field_values,
        thickness_array,
        thickness_scalar,
        mask,
        cell_size,
        dims,
        np.asarray(point_counts, dtype=np.int32),
        mesh_faces,
        mesh_vertices,
        signed_field_override,
    )
    return (
        float(result[0]),
        float(result[1]),
        float(result[2]),
        float(result[3]),
    )


def _split_thickness(thickness_field: np.ndarray | float) -> tuple[np.ndarray | None, float | None]:
    if isinstance(thickness_field, np.ndarray):
        return thickness_field, None
    return None, float(thickness_field)
