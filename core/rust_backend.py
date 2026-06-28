from __future__ import annotations

import importlib
from typing import Any, Sequence, Union

import numpy as np

from constants import RUST_ACCELERATION_MODULE_NAME
from services.acceleration_settings import current_acceleration_settings
from services.acceleration_warning_state import set_rust_acceleration_warning


GridArrays = tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]
StatsTuple = tuple[float, float, float, float]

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
    result = module.calculate_mesh_stats(
        field_values,
        thickness_array,
        thickness_scalar,
        mask,
        cell_size,
        dims,
        np.asarray(point_counts, dtype=np.int32),
        np.asarray(faces, dtype=np.int32),
        vertices,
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
