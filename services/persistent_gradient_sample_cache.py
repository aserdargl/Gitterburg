"""Persistent sampled-field reuse for repeated Gradient density requests."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from typing import Any

import numpy as np

from services.gradient_density_field import CoordinateBounds
from services.persistent_streamed_field_store import (
    PERSISTENT_STREAMED_FIELD_STORE,
)


_SAMPLE_PARTITION_INDEX = -1
_SEMANTIC_KEYS = (
    "gradient_coord_system",
    "grad_x",
    "grad_y",
    "grad_z",
    "gradient_helical_enabled",
    "gradient_helical_turns",
    "gradient_helical_soft",
    "gradient_helical_softness",
)


@dataclass(frozen=True)
class PersistentGradientSamples:
    """A pooled scalar sample and its global coordinate bounds."""

    values: np.ndarray
    bounds: CoordinateBounds


def load_gradient_samples(
    field_namespace: str | None,
    values: dict[str, Any],
) -> PersistentGradientSamples | None:
    """Return compatible pooled samples from the process-wide LRU."""
    if field_namespace is None:
        return None
    return PERSISTENT_STREAMED_FIELD_STORE.get(
        _sample_namespace(field_namespace, values),
        _SAMPLE_PARTITION_INDEX,
    )


def store_gradient_samples(
    field_namespace: str | None,
    values: dict[str, Any],
    samples: PersistentGradientSamples,
) -> bool:
    """Retain pooled samples when the active memory budget permits."""
    if field_namespace is None:
        return False
    return PERSISTENT_STREAMED_FIELD_STORE.put(
        _sample_namespace(field_namespace, values),
        _SAMPLE_PARTITION_INDEX,
        samples,
        int(samples.values.nbytes),
    )


def _sample_namespace(
    field_namespace: str,
    values: dict[str, Any],
) -> str:
    semantics = {key: values.get(key) for key in _SEMANTIC_KEYS}
    encoded = json.dumps(semantics, sort_keys=True, separators=(",", ":"))
    digest = hashlib.blake2b(encoded.encode("utf-8"), digest_size=12).hexdigest()
    return f"{field_namespace}:gradient-samples:{digest}"

