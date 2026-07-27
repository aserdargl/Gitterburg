from __future__ import annotations

from typing import Any

import numpy as np


def retained_array_bytes(value: Any) -> int:
    """Return unique NumPy payload bytes retained by an object graph."""
    return _retained_array_bytes(value, set())


def _retained_array_bytes(value: Any, seen: set[int]) -> int:
    identity = id(value)
    if identity in seen:
        return 0
    seen.add(identity)
    if isinstance(value, np.ndarray):
        return int(value.nbytes)
    if isinstance(value, dict):
        return sum(_retained_array_bytes(item, seen) for item in value.values())
    if isinstance(value, (list, tuple, set)):
        return sum(_retained_array_bytes(item, seen) for item in value)
    attributes = getattr(value, "__dict__", None)
    return _retained_array_bytes(attributes, seen) if isinstance(attributes, dict) else 0

