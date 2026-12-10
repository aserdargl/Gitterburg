from __future__ import annotations

from pathlib import Path

import numpy as np
from core.rust_backend import RustGridBackend
from services.work_directory import disk_write_guard

from services.binary_stl_constants import (
    BINARY_STL_COUNT_BYTES,
    BINARY_STL_HEADER_BYTES,
    BINARY_STL_MIN_NORMAL_LENGTH,
    BINARY_STL_TRIANGLE_DTYPE,
)

_RUST_STL = RustGridBackend()


class BinaryStlStreamWriter:
    """Write binary STL triangle chunks without retaining the complete mesh."""

    def __init__(self, path: Path, solid_name: str) -> None:
        self._path = path
        self._native = _RUST_STL.binary_stl_writer(path, solid_name)
        self._face_count = 0
        if self._native is None:
            self._file = path.open("w+b", buffering=4 * 1024**2)
            self._write_header(solid_name)

    @property
    def face_count(self) -> int:
        """Return the number of valid triangles written so far."""
        if self._native is not None:
            return self._native.face_count
        return self._face_count

    def append(self, vertices: np.ndarray, faces: np.ndarray) -> None:
        """Append one independently generated triangle-mesh chunk."""
        if self._native is not None:
            points = np.ascontiguousarray(vertices, dtype=np.float32)
            indices = np.ascontiguousarray(np.asarray(faces, dtype=np.int32)[:, :3])
            records = self._native.encode(points, indices)
            with disk_write_guard(self._path.parent, records.nbytes):
                self._native.append_records(records)
            return
        triangles = _triangle_records(vertices, faces)
        with disk_write_guard(self._path.parent, triangles.nbytes):
            self._file.write(memoryview(triangles).cast("B"))
        self._face_count += len(triangles)

    def finish(self) -> None:
        """Finalize the triangle count and close the output file."""
        if self._native is not None:
            self._native.finish()
            return
        self._file.seek(BINARY_STL_HEADER_BYTES)
        self._file.write(np.uint32(self._face_count).tobytes())
        self._file.close()

    def abort(self) -> None:
        """Close and remove an incomplete output file."""
        if self._native is not None:
            self._native.close()
        else:
            self._file.close()
        self._path.unlink(missing_ok=True)

    def _write_header(self, solid_name: str) -> None:
        header = bytearray(BINARY_STL_HEADER_BYTES)
        encoded = solid_name.encode("ascii", errors="ignore")[:BINARY_STL_HEADER_BYTES]
        header[: len(encoded)] = encoded
        self._file.write(header)
        self._file.write(bytes(BINARY_STL_COUNT_BYTES))


def _triangle_records(vertices: np.ndarray, faces: np.ndarray) -> np.ndarray:
    points = np.asarray(vertices, dtype=np.float32)
    indices = np.asarray(faces, dtype=np.int32)
    first, second, third = (points[indices[:, index]] for index in range(3))
    normals, valid = _valid_normals(first, second, third)
    if valid.all():
        return _records(normals, first, second, third)
    return _records(normals, first[valid], second[valid], third[valid])


def _valid_normals(
    first: np.ndarray,
    second: np.ndarray,
    third: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    normals = np.cross(second - first, third - first)
    lengths = np.linalg.norm(normals, axis=1)
    valid = lengths > BINARY_STL_MIN_NORMAL_LENGTH
    if valid.all():
        return normals / lengths[:, np.newaxis], valid
    return normals[valid] / lengths[valid, np.newaxis], valid


def _records(
    normals: np.ndarray,
    first: np.ndarray,
    second: np.ndarray,
    third: np.ndarray,
) -> np.ndarray:
    records = np.empty(len(normals), dtype=BINARY_STL_TRIANGLE_DTYPE)
    records["normal"], records["v1"] = normals, first
    records["v2"], records["v3"] = second, third
    records["attr"].fill(0)
    return records
