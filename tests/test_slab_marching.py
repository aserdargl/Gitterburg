from __future__ import annotations

import unittest
from unittest.mock import patch

import numpy as np

import core.analysis as analysis_module
from core.analysis import extract_partitioned_solid_mesh, extract_solid_mesh_region, weld_vertices
from core.mesh_extraction_constants import STREAMED_VERTEX_WELD_DECIMALS


def _sphere_grid(n: int = 48):
    axis = np.linspace(0.0, 10.0, n, dtype=np.float32)
    real_x, real_y, real_z = np.meshgrid(axis, axis, axis, indexing="ij")
    cx = cy = cz = 5.0
    r = 3.3
    signed = (np.sqrt((real_x - cx) ** 2 + (real_y - cy) ** 2 + (real_z - cz) ** 2) - r).astype(np.float32)
    return signed, real_x, real_y, real_z


def _surface_area(vertices: np.ndarray, faces: np.ndarray) -> float:
    if len(faces) == 0:
        return 0.0
    a = vertices[faces[:, 1]] - vertices[faces[:, 0]]
    b = vertices[faces[:, 2]] - vertices[faces[:, 0]]
    cross = np.cross(a, b)
    return float(np.sum(0.5 * np.sqrt(np.sum(cross.astype(np.float64) ** 2, axis=1))))


def _edge_counts(faces: np.ndarray) -> np.ndarray:
    edges = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]], axis=0)
    edges = np.sort(edges, axis=1)
    _, counts = np.unique(edges, axis=0, return_counts=True)
    return counts


class SlabMarchingTests(unittest.TestCase):
    def test_two_slabs_match_full_marching(self) -> None:
        signed, rx, ry, rz = _sphere_grid()
        nz = signed.shape[2]
        split = nz // 2

        full_v, full_f = extract_solid_mesh_region(signed, rx, ry, rz, seal_zmin=True, seal_zmax=True)
        full_v, full_f = weld_vertices(full_v, full_f)

        a_v, a_f = extract_solid_mesh_region(
            signed[:, :, : split + 1], rx[:, :, : split + 1], ry[:, :, : split + 1], rz[:, :, : split + 1],
            seal_zmin=True, seal_zmax=False,
        )
        b_v, b_f = extract_solid_mesh_region(
            signed[:, :, split:], rx[:, :, split:], ry[:, :, split:], rz[:, :, split:],
            seal_zmin=False, seal_zmax=True,
        )
        verts = np.concatenate([a_v, b_v], axis=0)
        faces = np.concatenate([a_f, b_f + len(a_v)], axis=0)
        verts, faces = weld_vertices(verts, faces)

        self.assertGreater(len(full_f), 0)
        self.assertAlmostEqual(_surface_area(verts, faces), _surface_area(full_v, full_f), delta=_surface_area(full_v, full_f) * 1e-3)

    def test_stitched_slab_mesh_is_watertight(self) -> None:
        signed, rx, ry, rz = _sphere_grid()
        nz = signed.shape[2]
        split = nz // 2

        a_v, a_f = extract_solid_mesh_region(
            signed[:, :, : split + 1], rx[:, :, : split + 1], ry[:, :, : split + 1], rz[:, :, : split + 1],
            seal_zmin=True, seal_zmax=False,
        )
        b_v, b_f = extract_solid_mesh_region(
            signed[:, :, split:], rx[:, :, split:], ry[:, :, split:], rz[:, :, split:],
            seal_zmin=False, seal_zmax=True,
        )
        verts = np.concatenate([a_v, b_v], axis=0)
        faces = np.concatenate([a_f, b_f + len(a_v)], axis=0)
        verts, faces = weld_vertices(verts, faces)

        counts = _edge_counts(faces)
        # A watertight manifold has every edge shared by exactly two triangles.
        self.assertTrue(np.all(counts == 2), msg=f"non-manifold edges: {(counts != 2).sum()}")

    def test_partitioned_extractor_matches_full_marching(self) -> None:
        signed, rx, ry, rz = _sphere_grid(72)
        full_v, full_f = extract_solid_mesh_region(signed, rx, ry, rz)
        part_v, part_f = extract_partitioned_solid_mesh(signed, rx, ry, rz)

        self.assertGreater(len(part_f), 0)
        self.assertAlmostEqual(_surface_area(part_v, part_f), _surface_area(full_v, full_f), delta=_surface_area(full_v, full_f) * 1e-3)
        self.assertTrue(np.all(_edge_counts(part_f) == 2))

    def test_large_partitioned_extractor_does_not_restore_whole_volume_path(self) -> None:
        signed, rx, ry, rz = _sphere_grid(72)

        with patch.object(analysis_module, "extract_solid_mesh", side_effect=AssertionError("old path")):
            vertices, faces = analysis_module.extract_partitioned_solid_mesh(signed, rx, ry, rz)

        self.assertGreater(len(vertices), 0)
        self.assertGreater(len(faces), 0)

    def test_high_resolution_weld_preserves_nearby_surface_vertices(self) -> None:
        vertices = np.array([
            [0.0, 0.0, 0.0],
            [0.00004, 0.0, 0.0],
            [0.0, 1.0, 0.0],
            [0.0, 0.0, 0.0],
        ], dtype=np.float32)
        faces = np.array([[0, 1, 2], [3, 1, 2]], dtype=np.int32)

        welded_vertices, welded_faces = weld_vertices(
            vertices, faces, STREAMED_VERTEX_WELD_DECIMALS,
        )

        self.assertEqual(len(welded_vertices), 3)
        self.assertFalse(np.any(welded_faces[:, 0] == welded_faces[:, 1]))


if __name__ == "__main__":
    unittest.main()
