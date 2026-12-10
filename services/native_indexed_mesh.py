"""Stream batches into a Rust indexed-mesh encoder."""

from collections.abc import Iterable, Iterator
from typing import Any, BinaryIO

import numpy as np

from core.rust_backend import RustGridBackend


BATCH_ROWS = 8_192
_RUST_MESH = RustGridBackend()


def create_encoder(
    mesh_format: str, vertex_count: int, face_count: int, object_name: str | None = None,
) -> Any | None:
    return _RUST_MESH.indexed_mesh_encoder(mesh_format, vertex_count, face_count, object_name)


def mesh_batches(array: np.ndarray) -> Iterator[np.ndarray]:
    for start in range(0, len(array), BATCH_ROWS):
        yield array[start:start + BATCH_ROWS]


def write_indexed_mesh(
    stream: BinaryIO,
    encoder: Any,
    vertex_batches: Iterable[np.ndarray],
    face_batches: Iterable[np.ndarray],
    face_count: int,
) -> None:
    stream.write(encoder.header())
    for batch in vertex_batches:
        stream.write(encoder.vertices(np.ascontiguousarray(batch[:, :3], dtype=np.float64)))
    stream.write(encoder.faces_header())
    for batch in face_batches:
        stream.write(encoder.faces(np.ascontiguousarray(batch[:, :3], dtype=np.int64)))
    if encoder.offsets_required:
        stream.write(encoder.offsets_header())
        for start in range(0, face_count, BATCH_ROWS):
            stream.write(encoder.offsets(start, min(start + BATCH_ROWS, face_count)))
    stream.write(encoder.footer())
