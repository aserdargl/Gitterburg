"""Run-owned exact arrays: bounded RAM, raw NPY spills, borrowed memmaps."""

from pathlib import Path
from threading import RLock
from weakref import WeakValueDictionary

import numpy as np

from services.object_memory import retained_array_bytes
from services.persistent_streamed_field_store import PERSISTENT_STREAMED_FIELD_STORE
from services.streamed_field_cache_constants import STREAMED_FIELD_CACHE_RAM_CAP_BYTES
from services.work_directory import disk_write_guard


class BoundedArrayCache:
    def __init__(self, directory, limit_bytes):
        self.directory = Path(directory)
        self.limit_bytes = min(STREAMED_FIELD_CACHE_RAM_CAP_BYTES, max(0, int(limit_bytes)))
        PERSISTENT_STREAMED_FIELD_STORE.configure(self.limit_bytes)
        self.ram_bytes = self.disk_bytes = 0
        self.entries = {}
        self.mappings = WeakValueDictionary()
        self.lock = RLock()

    def put(self, key, value):
        value = np.asarray(value)
        size = retained_array_bytes(value)
        with self.lock:
            if key in self.entries:
                raise ValueError("Duplicate array cache key")
            if self.ram_bytes + size <= self.limit_bytes:
                # Older requests must share this RAM allowance with the active
                # run, rather than retaining another full 12 GiB beside it.
                PERSISTENT_STREAMED_FIELD_STORE.configure(self.limit_bytes - self.ram_bytes - size)
                self.entries[key] = value
                self.ram_bytes += size
                return
            path = self.directory / f"array-{len(self.entries)}.npy"
            with disk_write_guard(self.directory, value.nbytes + 512):
                np.save(path, value, allow_pickle=False)
            self.entries[key] = path
            self.disk_bytes += value.nbytes

    def get(self, key):
        with self.lock:
            entry = self.entries[key]
            if isinstance(entry, np.ndarray):
                return entry
            value = np.load(entry, mmap_mode="r", allow_pickle=False)
            self.mappings[id(value._mmap)] = value._mmap
            return value

    def close(self):
        # Borrowed views are invalid after close, as for DiskMeshChunks.
        with self.lock:
            for mapping in list(self.mappings.values()):
                mapping.close()
            self.mappings.clear()
            for entry in self.entries.values():
                if isinstance(entry, Path):
                    entry.unlink(missing_ok=True)
            self.entries.clear()
            self.ram_bytes = 0
