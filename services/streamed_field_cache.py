"""Memory-bounded cache for scalar fields produced during threshold sampling."""

from __future__ import annotations

from dataclasses import dataclass, field
from threading import RLock
from typing import Any

import numpy as np

from services.object_memory import retained_array_bytes
from services.persistent_streamed_field_store import (
    PERSISTENT_STREAMED_FIELD_STORE,
)


@dataclass(frozen=True)
class CachedStreamedField:
    """One reusable scalar field and the backend that produced it."""

    values: np.ndarray
    used_accelerator: bool
    grid: Any | None


@dataclass
class StreamedFieldCache:
    """Reuse partition fields while respecting an explicit byte budget."""

    limit_bytes: int
    namespace: str | None = None
    _fields: dict[int, CachedStreamedField] = field(default_factory=dict)
    stored_bytes: int = 0
    hits: int = 0
    misses: int = 0
    persistent_hits: int = 0
    persistent_misses: int = 0
    _lock: RLock = field(default_factory=RLock)

    def __post_init__(self) -> None:
        PERSISTENT_STREAMED_FIELD_STORE.configure(self.limit_bytes)

    def store(
        self,
        partition_index: int,
        values: np.ndarray,
        used_accelerator: bool = False,
        grid: Any | None = None,
    ) -> bool:
        """Store one field when it fits without evicting earlier partitions."""
        field_values = np.asarray(values, dtype=np.float32)
        retained_bytes = retained_array_bytes((field_values, grid))
        cached = CachedStreamedField(
            field_values,
            bool(used_accelerator),
            grid,
        )
        with self._lock:
            if not self._fits(retained_bytes):
                return False
            self._fields[int(partition_index)] = cached
            self.stored_bytes += retained_bytes
        self._persist(partition_index, cached)
        return True

    def take(self, partition_index: int) -> CachedStreamedField | None:
        """Remove and return one cached field while recording reuse statistics."""
        with self._lock:
            values = self._fields.pop(int(partition_index), None)
        if values is None:
            return self._persistent_value(partition_index)
        with self._lock:
            self.hits += 1
        return values

    def peek(self, partition_index: int) -> CachedStreamedField | None:
        """Return a cached partition without consuming it or changing metrics."""
        with self._lock:
            local = self._fields.get(int(partition_index))
        if local is not None or self.namespace is None:
            return local
        return PERSISTENT_STREAMED_FIELD_STORE.get(
            self.namespace, partition_index,
        )

    def _fits(self, byte_count: int) -> bool:
        if byte_count <= 0:
            return False
        return self.stored_bytes + int(byte_count) <= max(int(self.limit_bytes), 0)

    def _persist(
        self,
        partition_index: int,
        value: CachedStreamedField,
    ) -> None:
        if self.namespace is not None:
            # Coordinate grids are deterministic and can be rebuilt from the
            # request; retain the costly scalar evaluation across requests.
            persistent = CachedStreamedField(value.values, value.used_accelerator, None)
            PERSISTENT_STREAMED_FIELD_STORE.put(
                self.namespace, partition_index, persistent, retained_array_bytes(value.values),
            )

    def _persistent_value(
        self,
        partition_index: int,
    ) -> CachedStreamedField | None:
        value = self._persistent_lookup(partition_index)
        with self._lock:
            self.misses += int(value is None)
            self.hits += int(value is not None)
            self.persistent_misses += int(value is None)
            self.persistent_hits += int(value is not None)
        return value

    def _persistent_lookup(
        self,
        partition_index: int,
    ) -> CachedStreamedField | None:
        if self.namespace is None:
            return None
        return PERSISTENT_STREAMED_FIELD_STORE.get(
            self.namespace, partition_index,
        )
