from __future__ import annotations

import importlib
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

# Sentinel distinguishing "Rust unavailable, use fallback" from a genuine
# Rust-computed ``None`` (no usable gradient).
GRADIENT_UNAVAILABLE: object = object()


class RustGridBackend:
    """Calls the optional Rust grid module when it is installed and enabled."""

    def __init__(self, module: Any | None = None):
        self._module = module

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
