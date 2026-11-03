"""Temporary disk storage with one mesh block loaded at a time."""

from collections.abc import Sequence
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from services.mesh_chunk import MeshChunk


class DiskMeshChunks(Sequence[MeshChunk]):
    """Keep exact mesh blocks on disk for the lifetime of the model."""

    def __init__(self):
        self._directory = TemporaryDirectory(prefix="gitterburg-mesh-")
        self._count = 0
        self.face_count = 0

    def __len__(self):
        return self._count

    def append(self, chunk: MeshChunk) -> None:
        """Persist a block without retaining its arrays in memory."""
        np.savez(self._path(self._count), vertices=chunk.vertices, faces=chunk.faces)
        self._count += 1
        self.face_count += len(chunk.faces)

    def __getitem__(self, index):
        if isinstance(index, slice):
            return tuple(self[i] for i in range(*index.indices(self._count)))
        if index < 0:
            index += self._count
        if not 0 <= index < self._count:
            raise IndexError(index)
        with np.load(self._path(index), allow_pickle=False) as arrays:
            return MeshChunk(arrays["vertices"], arrays["faces"])

    def _path(self, index):
        return Path(self._directory.name) / f"{index}.npz"

    def close(self) -> None:
        """Release temporary files after a failed or cancelled generation."""
        self._directory.cleanup()
