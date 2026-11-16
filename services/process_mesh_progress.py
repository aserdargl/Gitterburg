"""Bounded file transport for mesh blocks from an isolated CAD worker."""

import json
from pathlib import Path
from time import monotonic, sleep

import numpy as np

from services.mesh_chunk import MeshChunk
from services.mesh_chunk_progress import MeshChunkProgress

PREFIX = "GITTERBURG_MESH_BLOCK "
ACK_POLL_SECONDS = .001


class ProcessMeshReporter:
    """Allow one unconsumed block; deletion by the receiver acknowledges it."""

    def __init__(self, directory, output, timeout=60.):
        self.directory = Path(directory)
        self.output = output
        self.timeout = timeout
        self.sequence = 0

    def __call__(self, progress):
        self.sequence += 1
        path = self.directory / f"mesh_block_{self.sequence}.npz"
        np.savez(path, vertices=progress.chunk.vertices, faces=progress.chunk.faces,
                 index=progress.generation_index, total=progress.generation_total,
                 bounds=progress.model_bounds)
        self.output.write(PREFIX + json.dumps(self.sequence) + "\n")
        self.output.flush()
        deadline = monotonic() + self.timeout
        while path.exists():
            if monotonic() >= deadline:
                raise TimeoutError("CAD mesh block was not acknowledged by the application.")
            sleep(ACK_POLL_SECONDS)


def read_process_mesh_block(directory, sequence):
    """Copy a block before acknowledging it, so its file can be safely removed."""
    if not isinstance(sequence, int) or isinstance(sequence, bool) or sequence < 1:
        raise ValueError("Invalid CAD mesh block sequence.")
    path = Path(directory) / f"mesh_block_{sequence}.npz"
    try:
        with np.load(path, allow_pickle=False) as data:
            # NPZ entries are already owned arrays, independent of the archive.
            return MeshChunkProgress(int(data["index"]), int(data["total"]),
                                     MeshChunk(data["vertices"], data["faces"]),
                                     tuple(float(value) for value in data["bounds"]))
    finally:
        path.unlink(missing_ok=True)
