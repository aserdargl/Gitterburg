from __future__ import annotations

import json
import struct
from typing import Any

import numpy as np

from browser.api.preview_mesh import PreviewMesh

BINARY_MESH_MAGIC = b"GTBMSH01"
BINARY_MESH_VERSION = 2
HEADER_LENGTH_FORMAT = "<I"
HEADER_PREFIX_SIZE = len(BINARY_MESH_MAGIC) + struct.calcsize(HEADER_LENGTH_FORMAT)
ARRAY_ALIGNMENT = 4


def encode_preview_mesh(mesh: PreviewMesh) -> bytes:
    """Encode one preview mesh as aligned metadata and typed numeric arrays."""
    header = json.dumps(_metadata(mesh), separators=(",", ":")).encode("utf-8")
    prefix = BINARY_MESH_MAGIC + struct.pack(HEADER_LENGTH_FORMAT, len(header))
    padding = bytes(_padding_size(len(header)))
    return b"".join((prefix, header, padding, *_array_payloads(mesh)))


def _metadata(mesh: PreviewMesh) -> dict[str, Any]:
    return {
        "version": BINARY_MESH_VERSION,
        **_array_counts(mesh),
        "metrics": mesh.metrics,
        "title": mesh.title,
        "computeBackend": mesh.compute_backend,
        **_topology_metadata(mesh),
        "gradientLabel": mesh.gradient_label,
        "fieldLabel": mesh.field_label,
        "meshRepresentation": mesh.mesh_representation,
    }


def _array_counts(mesh: PreviewMesh) -> dict[str, int]:
    return {
        "vertexValueCount": int(mesh.vertices.size),
        "indexCount": int(mesh.indices.size),
        "gradientValueCount": int(mesh.gradient_values.size),
        "fieldValueCount": int(mesh.field_values.size),
        "volumeVertexValueCount": int(mesh.volume_vertices.size),
        "tetrahedronIndexCount": int(mesh.tetrahedra.size),
    }


def _topology_metadata(mesh: PreviewMesh) -> dict[str, Any]:
    return {
        "isSolid": mesh.is_solid,
        "geometryKind": "solid" if mesh.is_solid else "surface",
        "isWatertight": mesh.is_watertight,
        "isManifold": mesh.is_manifold,
        "bodyCount": mesh.body_count,
    }


def _padding_size(header_size: int) -> int:
    unaligned = HEADER_PREFIX_SIZE + header_size
    return (-unaligned) % ARRAY_ALIGNMENT


def _array_payloads(mesh: PreviewMesh) -> tuple[bytes, ...]:
    return (
        _array_bytes(mesh.vertices, "<f4"),
        _array_bytes(mesh.indices, "<u4"),
        _array_bytes(mesh.gradient_values, "<f4"),
        _array_bytes(mesh.field_values, "<f4"),
        _array_bytes(mesh.volume_vertices, "<f4"),
        _array_bytes(mesh.tetrahedra, "<u4"),
    )


def _array_bytes(values: np.ndarray, dtype: str) -> bytes:
    return np.asarray(values, dtype=dtype).reshape(-1).tobytes(order="C")
