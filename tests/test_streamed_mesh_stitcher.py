from __future__ import annotations

from unittest.mock import patch

import numpy as np

from services.streamed_mesh_stitcher import stitch_streamed_mesh


def test_nearby_slab_vertices_close_without_rounding_bin_leak() -> None:
    vertices = np.array(
        [
            [0.000004, 0.0, 0.0],
            [1.0, 0.0, 0.0],
            [0.0, 1.0, 0.0],
            [0.000006, 0.0, 0.0],
            [0.0, 0.0, 1.0],
        ],
        dtype=np.float32,
    )
    faces = np.array([[0, 1, 2], [3, 2, 4]], dtype=np.int32)

    stitched_vertices, stitched_faces = stitch_streamed_mesh(vertices, faces, 0.01)

    assert len(stitched_vertices) == 4
    assert stitched_faces.shape == (2, 3)


def test_stitching_removes_degenerate_and_duplicate_faces() -> None:
    vertices = np.array(
        [[0.0, 0.0, 0.0], [0.000001, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]],
        dtype=np.float32,
    )
    faces = np.array([[0, 1, 2], [0, 2, 3], [1, 2, 3], [3, 2, 1]], dtype=np.int32)

    _, stitched_faces = stitch_streamed_mesh(vertices, faces, 0.01)

    assert stitched_faces.shape == (1, 3)


def test_closed_solid_skips_redundant_spatial_stitch() -> None:
    vertices = np.array(
        [[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]],
        dtype=np.float32,
    )
    faces = np.array(
        [[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]],
        dtype=np.int32,
    )
    with patch(
        "services.streamed_mesh_stitcher._RUST_MESH_BACKEND.weld_vertices_by_tolerance",
        return_value=(vertices, faces),
    ), patch("services.streamed_mesh_stitcher.cKDTree", side_effect=AssertionError):
        stitched_vertices, stitched_faces = stitch_streamed_mesh(vertices, faces, 0.01)

    assert stitched_vertices is vertices
    assert stitched_faces is faces
