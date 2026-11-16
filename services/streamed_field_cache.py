"""Memory-bounded cache for scalar fields produced during threshold sampling."""

from __future__ import annotations

from dataclasses import dataclass, field
import logging
from weakref import WeakValueDictionary
from pathlib import Path
from services.work_directory import temporary_work_directory, disk_write_guard

from services.streamed_field_cache_constants import STREAMED_FIELD_CACHE_RAM_CAP_BYTES
from threading import RLock
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)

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
    ram_bytes: int = 0
    peak_ram_bytes: int = 0
    spilled_count: int = 0
    spilled_bytes: int = 0
    _spills: dict = field(default_factory=dict)
    _temporary: Any = None
    _lock: RLock = field(default_factory=RLock)
    _mappings: Any = field(default_factory=WeakValueDictionary)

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
        retained_bytes = retained_array_bytes(field_values)
        cached = CachedStreamedField(
            field_values,
            bool(used_accelerator),
            None,
        )
        with self._lock:
            if not self._fits(retained_bytes):
                return self._spill(partition_index, cached)
            self._fields[int(partition_index)] = cached
            self.stored_bytes += retained_bytes
            self.ram_bytes += retained_bytes
            self.peak_ram_bytes = max(self.peak_ram_bytes, self.ram_bytes)
        self._persist(partition_index, cached)
        return True

    def take(self, partition_index: int, *, borrow: bool = False) -> CachedStreamedField | None:
        """Transfer a field; explicit borrowed mappings expire at cache close."""
        with self._lock:
            values = self._fields.pop(int(partition_index), None)
            if values is not None:
                self.ram_bytes -= retained_array_bytes(values.values)
            else:
                values = self._read_spill(partition_index, consume=True, borrow=borrow)
        if values is None:
            return self._persistent_value(partition_index)
        with self._lock:
            self.hits += 1
        return values

    def peek(self, partition_index: int, *, borrow: bool = False) -> CachedStreamedField | None:
        """Return an owned value, or an explicit mapping valid until cache close."""
        with self._lock:
            local = self._fields.get(int(partition_index))
            if local is None:
                local = self._read_spill(partition_index, consume=False, borrow=borrow)
        if local is not None or self.namespace is None:
            return local
        return PERSISTENT_STREAMED_FIELD_STORE.get(
            self.namespace, partition_index,
        )

    def _fits(self, byte_count: int) -> bool:
        if byte_count <= 0:
            return False
        return self.ram_bytes + int(byte_count) <= min(max(int(self.limit_bytes), 0), STREAMED_FIELD_CACHE_RAM_CAP_BYTES)

    def _spill(self, index: int, cached: CachedStreamedField) -> bool:
        try:
            if self._temporary is None:
                self._temporary = temporary_work_directory(prefix="gitterburg-fields-")
            path = Path(self._temporary.name) / f"{index}.npy"
            with disk_write_guard(path.parent, cached.values.nbytes + 512):
                np.save(path, cached.values, allow_pickle=False)
        except OSError:
            if self._temporary is not None:
                try:
                    (Path(self._temporary.name) / f"{index}.npy").unlink(missing_ok=True)
                except OSError:
                    logger.debug("Spill cleanup deferred to generation teardown", exc_info=True)
            return False
        self._spills[int(index)] = (path, cached.used_accelerator)
        self.spilled_count += 1
        self.spilled_bytes += cached.values.nbytes
        self.stored_bytes += cached.values.nbytes
        return True

    def _read_spill(self, index: int, *, consume: bool, borrow: bool = False):
        entry = self._spills.get(int(index))
        if entry is None:
            return None
        path, accelerated = entry
        try:
            values = np.load(path, mmap_mode="r", allow_pickle=False)
            if borrow:
                self._mappings[id(values._mmap)] = values._mmap
            else:
                mapped = values
                values = np.array(mapped, copy=True)
                mapped._mmap.close()
            if consume:
                # Keep the file until run teardown: Windows cannot unlink a
                # borrowed mapping. Avoid copying every spilled block into RAM.
                self._spills.pop(int(index))
                if not borrow:
                    path.unlink()
            return CachedStreamedField(values, accelerated, None)
        except (OSError, ValueError):
            return None

    def close(self) -> None:
        """Release run-local RAM and spill files, including after cancellation."""
        with self._lock:
            self._fields.clear()
            self._spills.clear()
            self.ram_bytes = 0
            for mapping in list(self._mappings.values()):
                mapping.close()
            self._mappings.clear()
            if self._temporary is not None:
                self._temporary.cleanup()
                self._temporary = None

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
