"""Signed-field operations shared by both modes of CAD contact generation."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from core.rust_backend import RustGridBackend
from services.region_contact_merge_constants import CONTACT_MERGE_FIELD_EPSILON


_RUST_CONTACT = RustGridBackend()


def normalize_contact_field(field: np.ndarray, scale: float | None = None) -> np.ndarray:
    values = np.asarray(field, dtype=np.float32) if scale is None else field
    native = _RUST_CONTACT.normalize_contact_field(values, scale, CONTACT_MERGE_FIELD_EPSILON)
    if native is not None:
        return native
    if scale is None:
        finite = np.abs(values[np.isfinite(values)])
        scale = float(np.percentile(finite, 90.0)) if finite.size else 1.0
    denominator = max(scale, CONTACT_MERGE_FIELD_EPSILON)
    return np.clip(values / denominator, -4.0, 4.0).astype(np.float32, copy=False)


def minimum_contact_field(fields: Sequence[np.ndarray]) -> np.ndarray:
    native = _RUST_CONTACT.minimum_contact_field(fields)
    if native is not None:
        return native
    return np.minimum.reduce(fields).astype(np.float32, copy=False)


def closest_region_indices(fields: Sequence[np.ndarray]) -> np.ndarray:
    native = _RUST_CONTACT.closest_region_indices(fields)
    if native is not None:
        return native
    return np.argmin(np.stack([np.abs(field) for field in fields]), axis=0)


def extend_contact_field(field: np.ndarray, axis: int, voxels: float) -> np.ndarray:
    native = _RUST_CONTACT.extend_contact_field(field, axis, voxels)
    if native is not None:
        return native

    from scipy.ndimage import shift

    offsets = [0.0, 0.0, 0.0]
    offsets[axis] = float(voxels)
    exterior = float(np.max(field))
    moved = shift(field, offsets, order=1, mode="constant", cval=exterior, prefilter=False)
    return np.minimum(field, moved).astype(np.float32, copy=False)
