"""Stable cache namespaces for streamed base scalar fields."""

from __future__ import annotations

import hashlib
import json
from typing import Any, Iterable

import numpy as np
from services.uniform_grid_axis import UniformGridAxis


_SHARED_LATTICE_MODES = frozenset({"Normal", "TPMS", "Lattice", "Gradient"})
_EXCLUDED_KEYS = frozenset({
    "density",
    "field_thickness",
    "thickness_control_mode",
    "compute_backend",
    "retain_mesh_chunks",
})
_GRADIENT_CONTROL_POINT_KEYS = frozenset({
    f"{axis}_{endpoint}"
    for axis in ("x", "y", "z")
    for endpoint in ("start", "middle", "end")
})


def streamed_field_cache_namespace(
    mode: str,
    values: dict[str, Any],
    axes: tuple[np.ndarray, np.ndarray, np.ndarray],
    partition_bounds: Iterable[tuple[int, ...]],
) -> str:
    """Return a correctness-first signature shared by Normal and Gradient."""
    payload = {
        "mode": _cache_mode(mode),
        "values": _field_values(values),
        "axes": tuple(_array_token(axis) for axis in axes),
        "partitions": tuple(tuple(item) for item in partition_bounds),
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.blake2b(encoded.encode("utf-8"), digest_size=20).hexdigest()


def _cache_mode(mode: str) -> str:
    return "shared_lattice_field" if mode in _SHARED_LATTICE_MODES else mode


def _field_values(values: dict[str, Any]) -> dict[str, Any]:
    return {
        key: _stable_value(value)
        for key, value in values.items()
        if not _excluded_key(key)
    }


def _excluded_key(key: str) -> bool:
    return (
        key in _EXCLUDED_KEYS
        or key in _GRADIENT_CONTROL_POINT_KEYS
        or key.startswith("gradient_")
        or key.startswith("grad_")
    )


def _stable_value(value: Any) -> Any:
    if isinstance(value, np.ndarray):
        return _array_token(value)
    if isinstance(value, dict):
        return {str(key): _stable_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return tuple(_stable_value(item) for item in value)
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return repr(value)


def _array_token(values: np.ndarray) -> tuple[Any, ...]:
    if isinstance(values, UniformGridAxis):
        return ("uniform-float32", values.length, values.count)
    array = np.ascontiguousarray(values)
    digest = hashlib.blake2b(array.view(np.uint8), digest_size=16).hexdigest()
    return tuple(array.shape), str(array.dtype), digest
