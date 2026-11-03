"""Process-wide LRU storage for reusable streamed scalar fields."""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
from threading import RLock
from typing import Any

from services.streamed_field_cache_constants import STREAMED_FIELD_CACHE_RAM_CAP_BYTES


@dataclass(frozen=True)
class PersistentFieldEntry:
    """A cached value together with its retained-memory estimate."""

    value: Any
    byte_count: int


class PersistentStreamedFieldStore:
    """Keep immutable scalar fields across generation requests within a budget."""

    def __init__(self) -> None:
        self._entries: OrderedDict[tuple[str, int], PersistentFieldEntry] = OrderedDict()
        self._limit_bytes = 0
        self._stored_bytes = 0
        self._lock = RLock()

    @property
    def stored_bytes(self) -> int:
        """Return the retained byte estimate."""
        with self._lock:
            return self._stored_bytes

    def configure(self, limit_bytes: int) -> None:
        """Apply a new memory limit and evict least-recently-used entries."""
        with self._lock:
            self._limit_bytes = min(max(int(limit_bytes), 0), STREAMED_FIELD_CACHE_RAM_CAP_BYTES)
            self._evict_to_limit()

    def get(self, namespace: str, partition_index: int) -> Any | None:
        """Return one cached partition without transferring ownership."""
        key = (namespace, int(partition_index))
        with self._lock:
            entry = self._entries.pop(key, None)
            if entry is None:
                return None
            self._entries[key] = entry
            return entry.value

    def put(
        self,
        namespace: str,
        partition_index: int,
        value: Any,
        byte_count: int,
    ) -> bool:
        """Store one partition and evict older entries as required."""
        if byte_count <= 0 or byte_count > self._limit_bytes:
            return False
        with self._lock:
            self._replace((namespace, int(partition_index)), value, byte_count)
            self._evict_to_limit()
            return True

    def clear(self) -> None:
        """Remove every retained field."""
        with self._lock:
            self._entries.clear()
            self._stored_bytes = 0

    def _replace(self, key, value, byte_count) -> None:
        previous = self._entries.pop(key, None)
        if previous is not None:
            self._stored_bytes -= previous.byte_count
        entry = PersistentFieldEntry(value, int(byte_count))
        self._entries[key] = entry
        self._stored_bytes += entry.byte_count

    def _evict_to_limit(self) -> None:
        while self._stored_bytes > self._limit_bytes and self._entries:
            _key, entry = self._entries.popitem(last=False)
            self._stored_bytes -= entry.byte_count


PERSISTENT_STREAMED_FIELD_STORE = PersistentStreamedFieldStore()

