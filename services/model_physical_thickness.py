from __future__ import annotations

import logging
import weakref

import numpy as np

from core.rust_backend import GRADIENT_UNAVAILABLE, RustGridBackend
from services.model_physical_thickness_constants import (
    PHYSICAL_THICKNESS_SAMPLE_BUDGET,
)


_log = logging.getLogger(__name__)
_RUST_BACKEND = RustGridBackend()
MIN_GRADIENT = 1e-9
MIN_SURFACE_SAMPLES = 16
NEAR_SURFACE_PERCENTILE = 20.0

_CACHE_MISS = object()
_GRADIENT_CACHE: dict[str, object] = {"field": None, "mask": None, "value": None}


def threshold_for_physical_thickness(
    field_values: np.ndarray,
    mask: np.ndarray,
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    thickness_mm: float,
) -> float:
    """Convert a requested physical wall thickness to an implicit threshold."""
    target = max(float(thickness_mm), 0.0)
    gradient = _cached_surface_gradient(field_values, mask, real_x, real_y, real_z)
    return target if gradient is None else target * gradient * 0.5


def physical_thickness_for_threshold(
    field_values: np.ndarray,
    mask: np.ndarray,
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
    threshold: float,
) -> float:
    """Estimate physical wall thickness represented by an implicit threshold."""
    value = max(float(threshold), 0.0)
    gradient = _cached_surface_gradient(field_values, mask, real_x, real_y, real_z)
    return value if gradient is None else 2.0 * value / gradient


def _cached_surface_gradient(
    field_values: np.ndarray,
    mask: np.ndarray,
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
) -> float | None:
    """Compute the robust surface gradient once per ``(field, mask)`` object pair.

    The same field/mask are queried twice per generation (threshold during
    generation, then physical-thickness reporting); the gradient is the most
    expensive step, so its scalar result is memoized on identity via weakref.
    """
    from core.tiled_generation_context import tiled_generation_state

    tiled = tiled_generation_state()
    if tiled is not None:
        return tiled.surface_gradient(field_values, mask, (real_x, real_y, real_z))
    cached = _lookup_cached_gradient(field_values, mask)
    if cached is not _CACHE_MISS:
        return cached  # type: ignore[return-value]
    value = _robust_surface_gradient(field_values, mask, real_x, real_y, real_z)
    _store_cached_gradient(field_values, mask, value)
    return value


def _lookup_cached_gradient(field_values: np.ndarray, mask: np.ndarray) -> object:
    field_ref = _GRADIENT_CACHE["field"]
    mask_ref = _GRADIENT_CACHE["mask"]
    if field_ref is None or mask_ref is None:
        return _CACHE_MISS
    if field_ref() is field_values and mask_ref() is mask:  # type: ignore[operator]
        return _GRADIENT_CACHE["value"]
    return _CACHE_MISS


def _store_cached_gradient(field_values: np.ndarray, mask: np.ndarray, value: float | None) -> None:
    try:
        _GRADIENT_CACHE["field"] = weakref.ref(field_values)
        _GRADIENT_CACHE["mask"] = weakref.ref(mask)
    except TypeError:
        _GRADIENT_CACHE["field"] = None
        _GRADIENT_CACHE["mask"] = None
        return
    _GRADIENT_CACHE["value"] = value


def _robust_surface_gradient(
    field_values: np.ndarray,
    mask: np.ndarray,
    real_x: np.ndarray,
    real_y: np.ndarray,
    real_z: np.ndarray,
) -> float | None:
    axes = tuple(_regular_axis_values(grid, axis) for axis, grid in enumerate((real_x, real_y, real_z)))
    if any(axis is None for axis in axes):
        return None
    field_crop, mask_crop, axes_crop = _crop_to_mask(field_values, mask, axes)
    if field_crop is None:
        return None
    inputs = _bounded_gradient_inputs(
        field_crop, mask_crop, axes_crop,
    )
    return _surface_gradient_from_inputs(*inputs)


def _surface_gradient_from_inputs(field, mask, axes) -> float | None:
    """Resolve the robust gradient through Rust or the NumPy fallback."""
    rust = _RUST_BACKEND.surface_gradient_median(
        field, mask, axes[0], axes[1], axes[2],
    )
    if rust is not GRADIENT_UNAVAILABLE:
        return rust  # type: ignore[return-value]
    gradient = _gradient_magnitude(field, axes)
    return _median_surface_gradient(field, mask, gradient)


def _bounded_gradient_inputs(
    field: np.ndarray,
    mask: np.ndarray,
    axes: tuple[np.ndarray, ...],
) -> tuple[np.ndarray, np.ndarray, tuple[np.ndarray, ...]]:
    """Return regular spatial samples within the reporting budget."""
    stride = _gradient_sample_stride(field.shape)
    if stride == 1:
        return field, mask, axes
    slices = tuple(slice(None, None, stride) for _axis in field.shape)
    sampled_axes = tuple(
        np.ascontiguousarray(axis[part], dtype=np.float32)
        for axis, part in zip(axes, slices)
    )
    return field[slices], mask[slices], sampled_axes


def _gradient_sample_stride(shape: tuple[int, ...]) -> int:
    """Return an isotropic stride that bounds sampled voxel count."""
    voxel_count = int(np.prod(shape, dtype=np.int64))
    ratio = voxel_count / PHYSICAL_THICKNESS_SAMPLE_BUDGET
    stride = max(1, int(np.ceil(ratio ** (1.0 / max(len(shape), 1)))))
    while _sampled_voxel_count(shape, stride) > PHYSICAL_THICKNESS_SAMPLE_BUDGET:
        stride += 1
    return stride


def _sampled_voxel_count(shape: tuple[int, ...], stride: int) -> int:
    """Return the voxel count produced by an isotropic slice stride."""
    counts = ((count + stride - 1) // stride for count in shape)
    return int(np.prod(tuple(counts), dtype=np.int64))


def _crop_to_mask(
    field_values: np.ndarray,
    mask: np.ndarray,
    axes: tuple[np.ndarray, ...],
) -> tuple[np.ndarray | None, np.ndarray, tuple[np.ndarray, ...]]:
    """Restrict the gradient to the object bounding box (plus a 1-voxel halo).

    Only near-surface voxels inside ``mask`` contribute to the median, so the
    full-volume gradient is wasted work when the solid occupies a fraction of
    the grid. Cropping keeps the boundary halo so edge gradients stay accurate.
    """
    bmask = np.asarray(mask, dtype=bool)
    field = np.asarray(field_values, dtype=np.float32)
    if bmask.ndim != 3 or not bmask.any():
        return field, bmask, axes
    bounds = _mask_bounds(bmask)
    if bounds is None:
        return field, bmask, axes
    slices = tuple(slice(max(lo - 1, 0), min(hi + 2, n)) for (lo, hi), n in zip(bounds, bmask.shape))
    if any((s.stop - s.start) < 2 for s in slices):
        return field, bmask, axes
    axes_crop = tuple(axis[s] for axis, s in zip(axes, slices))
    return field[slices], bmask[slices], axes_crop


def _mask_bounds(bmask: np.ndarray) -> list[tuple[int, int]] | None:
    """Return per-axis ``(first, last)`` indices where ``bmask`` is True.

    Uses three 1-D ``any`` reductions instead of ``np.argwhere`` so no
    ``(N, 3)`` index array is materialized for a large solid.
    """
    bounds = []
    for axis in range(3):
        other = tuple(a for a in range(3) if a != axis)
        idx = np.flatnonzero(np.any(bmask, axis=other))
        if idx.size == 0:
            return None
        bounds.append((int(idx[0]), int(idx[-1])))
    return bounds


def _regular_axis_values(grid: np.ndarray, axis: int) -> np.ndarray | None:
    if grid.ndim != 3 or grid.shape[axis] < 2:
        return None
    index = [0, 0, 0]
    index[axis] = slice(None)
    values = np.asarray(grid[tuple(index)], dtype=np.float32)
    if not np.all(np.isfinite(values)) or np.any(np.diff(values) <= 0.0):
        return None
    return values


def _gradient_magnitude(field_values: np.ndarray, axes: tuple[np.ndarray, ...]) -> np.ndarray | None:
    try:
        gradients = np.gradient(np.asarray(field_values, dtype=np.float32), *axes, edge_order=1)
    except Exception:
        _log.debug("Could not estimate physical thickness gradient", exc_info=True)
        return None
    if isinstance(gradients, np.ndarray):
        gradients = [gradients]
    magnitude = gradients[0]
    magnitude *= magnitude
    for gradient in gradients[1:]:
        gradient *= gradient
        magnitude += gradient
    np.sqrt(magnitude, out=magnitude)
    return magnitude.astype(np.float32, copy=False)


def _median_surface_gradient(
    field_values: np.ndarray,
    mask: np.ndarray,
    gradient: np.ndarray | None,
) -> float | None:
    if gradient is None:
        return None
    values = np.asarray(field_values, dtype=np.float32)
    valid = np.asarray(mask, dtype=bool) & np.isfinite(values) & np.isfinite(gradient) & (gradient > MIN_GRADIENT)
    samples = _near_surface_samples(values, gradient, valid)
    robust = float(np.median(samples)) if samples.size else 0.0
    return robust if np.isfinite(robust) and robust > MIN_GRADIENT else None


def _near_surface_samples(values: np.ndarray, gradient: np.ndarray, valid: np.ndarray) -> np.ndarray:
    absolute_values = np.abs(values[valid])
    if not absolute_values.size:
        return np.asarray([], dtype=np.float32)
    limit = max(float(np.percentile(absolute_values, NEAR_SURFACE_PERCENTILE)), 1e-6)
    samples = gradient[valid & (np.abs(values) <= limit)]
    return samples if samples.size >= MIN_SURFACE_SAMPLES else gradient[valid]
