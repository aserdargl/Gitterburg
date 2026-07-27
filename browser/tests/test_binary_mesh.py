from __future__ import annotations

import json
import struct
import unittest
from dataclasses import replace
from types import SimpleNamespace

import numpy as np

from browser.api.binary_mesh import (
    BINARY_MESH_MAGIC,
    HEADER_LENGTH_FORMAT,
    HEADER_PREFIX_SIZE,
    encode_preview_mesh,
)
from browser.api.mesh_topology import analyze_mesh_topology
from browser.api.preview_mesh import preview_mesh_from_model


class BinaryMeshTest(unittest.TestCase):
    """Protect the compact typed-array transport contract."""

    def test_binary_mesh_preserves_metadata_and_typed_array_counts(self) -> None:
        payload = encode_preview_mesh(preview_mesh_from_model(_model(), analyze_mesh_topology))
        header_length = struct.unpack_from(HEADER_LENGTH_FORMAT, payload, len(BINARY_MESH_MAGIC))[0]
        header = json.loads(payload[HEADER_PREFIX_SIZE:HEADER_PREFIX_SIZE + header_length])

        self.assertTrue(payload.startswith(BINARY_MESH_MAGIC))
        self.assertEqual(12, header["vertexValueCount"])
        self.assertEqual(12, header["indexCount"])
        self.assertEqual("CPU", header["computeBackend"])
        self.assertTrue(header["isSolid"])

    def test_binary_mesh_keeps_numeric_arrays_in_four_byte_storage(self) -> None:
        preview = preview_mesh_from_model(_model(), analyze_mesh_topology)
        preview = replace(
            preview,
            vertices=np.linspace(0.0, 1.0, 12_000, dtype=np.float32),
            indices=np.arange(12_000, dtype=np.uint32),
            gradient_values=np.linspace(1.0, 2.0, 4_000, dtype=np.float32),
            volume_vertices=np.linspace(0.0, 1.0, 24, dtype=np.float32),
            tetrahedra=np.arange(8, dtype=np.uint32),
            mesh_representation="tetrahedral",
        )
        binary = encode_preview_mesh(preview)
        header_length = struct.unpack_from(HEADER_LENGTH_FORMAT, binary, len(BINARY_MESH_MAGIC))[0]
        array_offset = _aligned_offset(HEADER_PREFIX_SIZE + header_length)
        numeric_bytes = sum(array.size for array in (
            preview.vertices, preview.indices, preview.gradient_values, preview.field_values,
            preview.volume_vertices, preview.tetrahedra,
        )) * 4

        self.assertEqual(24, _header(binary)["volumeVertexValueCount"])
        self.assertEqual(8, _header(binary)["tetrahedronIndexCount"])
        self.assertEqual("tetrahedral", _header(binary)["meshRepresentation"])
        self.assertEqual(array_offset + numeric_bytes, len(binary))


def _aligned_offset(offset: int) -> int:
    return (offset + 3) // 4 * 4


def _header(payload: bytes) -> dict[str, object]:
    length = struct.unpack_from(HEADER_LENGTH_FORMAT, payload, len(BINARY_MESH_MAGIC))[0]
    return json.loads(payload[HEADER_PREFIX_SIZE:HEADER_PREFIX_SIZE + length])


def _model() -> SimpleNamespace:
    stats = SimpleNamespace(relative_density=0.3, porosity=0.7, solid_volume=1.0, surface_area=2.0)
    profile = {"resolution_applied_spacing_mm": 0.07}
    vertices = np.asarray([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], dtype=np.float32)
    faces = np.asarray([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]], dtype=np.int32)
    return SimpleNamespace(vertices=vertices, faces=faces, stats=stats, profile=profile, title="Gyroid")


if __name__ == "__main__":
    unittest.main()
