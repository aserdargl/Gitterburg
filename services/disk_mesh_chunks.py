"""Temporary disk storage with one mesh block loaded at a time."""

from collections.abc import Sequence
from pathlib import Path
from weakref import WeakValueDictionary, finalize

import numpy as np

from services.mesh_chunk import MeshChunk
from services.work_directory import temporary_work_directory, disk_write_guard

# Transient blocks (raw meshes consumed by a later validation pass) may stay in
# RAM up to this cap; the remainder spills to disk.
MAX_TRANSIENT_STAGING_BYTES = 512 * 1024**2


def transient_staging_bytes() -> int:
    """RAM allowance for short-lived mesh blocks: 1/8 of the field cache share, capped."""
    from services.streamed_field_cache_policy import streamed_field_cache_limit_bytes

    return min(MAX_TRANSIENT_STAGING_BYTES, streamed_field_cache_limit_bytes() // 8)


class DiskMeshChunks(Sequence[MeshChunk]):
    """Keep exact mesh blocks on disk for the lifetime of the model."""

    def __init__(self, *, staging_bytes=0):
        self._directory = temporary_work_directory(prefix="gitterburg-mesh-")
        self._count = 0
        self.face_count = 0
        self._staging_remaining = max(0, staging_bytes)
        self._staged = []
        self._mappings = WeakValueDictionary()
        self._cleanup = finalize(self, _close_storage, self._directory, self._mappings, self._staged)

    def __len__(self):
        return self._count

    def append(self, chunk: MeshChunk) -> None:
        """Save a block, spilling to disk once its staging allowance is exhausted."""
        try:
            size = chunk.vertices.nbytes + chunk.faces.nbytes + 1024
            if self._cleanup.alive and size <= self._staging_remaining:
                vertices, faces = chunk.vertices.copy(), chunk.faces.copy()
                vertices.setflags(write=False)
                faces.setflags(write=False)
                self._staged.append(MeshChunk(vertices, faces))
                self._staging_remaining -= size
            else:
                self._staging_remaining = 0
                with disk_write_guard(Path(self._directory.name), size):
                    for name in ("vertices", "faces"):
                        np.save(self._path(self._count, name), getattr(chunk, name), allow_pickle=False)
        except OSError:
            self.close()
            raise
        self._count += 1
        self.face_count += len(chunk.faces)

    def __getitem__(self, index):
        if isinstance(index, slice):
            return tuple(self[i] for i in range(*index.indices(self._count)))
        if index < 0:
            index += self._count
        if not 0 <= index < self._count:
            raise IndexError(index)
        if index < len(self._staged):
            return self._staged[index]
        return MeshChunk(self._load(index, "vertices"), self._load(index, "faces"))

    def _path(self, index, name):
        return Path(self._directory.name) / f"{index}-{name}.npy"

    def read_blocks(self):
        """Read each block once for processing that consumes its full arrays."""
        yield from self._staged
        for index in range(len(self._staged), self._count):
            yield MeshChunk(
                np.load(self._path(index, "vertices"), allow_pickle=False),
                np.load(self._path(index, "faces"), allow_pickle=False),
            )

    def _load(self, index, name):
        array = np.load(self._path(index, name), mmap_mode="r", allow_pickle=False)
        # Track live mappings only, including mappings retained by array views.
        # Windows cannot unlink a file while its mapping is still open.
        self._mappings[id(array._mmap)] = array._mmap
        return array

    def close(self) -> None:
        """Invalidate borrowed arrays and release all temporary files."""
        self._cleanup()


def _close_storage(directory, mappings, staged):
    for mapping in list(mappings.values()):
        mapping.close()
    mappings.clear()
    staged.clear()
    directory.cleanup()
