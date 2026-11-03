"""Generated surfaces shed exact degeneracies without moving valid geometry."""

from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pytest
import trimesh

from core.generated_mesh_cleanup import clean_generated_mesh, clean_generated_mesh_with_topology
from core.triangle_geometry import zero_area_triangle_mask
from services.model_mesh_parts import materialize_model_mesh
from services.model_service import generate_model
from services.step_mesh_validation import validated_step_mesh
from services.streamed_mesh_stitcher import stitch_streamed_mesh


def test_removes_exact_degeneracies_without_collapsing_small_triangles():
    """Coincident and collinear faces disappear while a nonzero tiny face survives."""
    vertices = np.array([[0, 0, 0], [1, 0, 0], [2, 0, 0], [0, 0, 0], [0, 1e-12, 0]], dtype=np.float64)
    faces = np.array([[0, 3, 1], [0, 1, 2], [0, 1, 4]], dtype=np.int32)
    cleaned_vertices, cleaned_faces = clean_generated_mesh(vertices, faces)
    np.testing.assert_array_equal(cleaned_vertices[cleaned_faces], vertices[faces[-1:]])
    assert cleaned_vertices.dtype == np.float64
    assert cleaned_faces.dtype == np.int32
    assert not zero_area_triangle_mask(cleaned_vertices, cleaned_faces).any()


def test_valid_mesh_remains_the_same_objects():
    """Already valid meshes must not be reindexed or copied by cleanup."""
    vertices, faces = np.eye(3), np.array([[0, 1, 2]])
    result = clean_generated_mesh(vertices, faces)
    assert result[0] is vertices
    assert result[1] is faces


def test_empty_and_entirely_degenerate_meshes_are_supported():
    """An empty generated surface must retain triangular array shapes."""
    vertices, faces = clean_generated_mesh(np.zeros((3, 3)), np.array([[0, 1, 2]], dtype=np.int32))
    assert vertices.shape == faces.shape == (0, 3)
    result = clean_generated_mesh(vertices, faces)
    assert result[0] is vertices and result[1] is faces


def test_native_float32_cleanup_matches_exact_geometry_and_topology_decision():
    """The native cleanup must remove the old path without moving valid points."""
    vertices = np.array([
        [0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1], [2, 0, 0],
    ], dtype=np.float32)
    valid_faces = np.array([
        [0, 2, 1], [0, 1, 3], [1, 2, 3], [2, 0, 3],
    ], dtype=np.int32)
    faces = np.vstack((np.array([[0, 1, 4]], dtype=np.int32), valid_faces))

    cleaned_vertices, cleaned_faces, requires_precise = clean_generated_mesh_with_topology(
        vertices, faces,
    )

    np.testing.assert_array_equal(cleaned_vertices[cleaned_faces], vertices[valid_faces])
    assert requires_precise is False


def test_export_materialization_preserves_double_precision():
    """Export must not collapse distinct stored float64 coordinates into float32."""
    vertices = np.array([[1, 0, 0], [1 + 1e-9, 0, 0], [1, 1, 0]], dtype=np.float64)
    model = SimpleNamespace(vertices=vertices, faces=np.array([[0, 1, 2]]))
    actual, faces = materialize_model_mesh(model)
    np.testing.assert_array_equal(actual, vertices)
    assert actual.dtype == np.float64
    result = validated_step_mesh(actual, faces)
    assert result.is_success and not zero_area_triangle_mask(result.value.vertices, result.value.faces).any()


@pytest.mark.parametrize("seed", range(5))
def test_native_cleanup_preserves_first_exact_vertex_and_face_order(seed):
    """Duplicate coordinates, signed zero and unused points keep stable indexing."""
    from core.rust_backend import RustGridBackend

    rng = np.random.default_rng(seed)
    original = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], np.float32)
    vertices = np.tile(original, (8, 1))[rng.permutation(32)]
    vertices[vertices == 0] = -0.0
    vertices[0, vertices[0] == 0] = 0.0
    faces = rng.integers(0, len(vertices), size=(100, 3), dtype=np.int32)
    faces = np.vstack((faces, [0, 0, 0])).astype(np.int32)
    native = RustGridBackend().clean_generated_mesh(vertices, faces)
    assert native is not None, "Native cleanup must be installed for this regression"
    lookup, representatives, remap = {}, [], []
    for index, vertex in enumerate(vertices):
        key = tuple(vertex)
        if key not in lookup:
            lookup[key] = len(representatives)
            representatives.append(index)
        remap.append(lookup[key])
    kept = faces[~zero_area_triangle_mask(vertices, faces)]
    mapped = np.asarray(remap, np.int32)[kept]
    used, compact = np.unique(mapped, return_inverse=True)
    expected_vertices = vertices[np.asarray(representatives)[used]]
    np.testing.assert_array_equal(native[0].view(np.uint32), expected_vertices.view(np.uint32))
    np.testing.assert_array_equal(native[1], compact.reshape(-1, 3))
    edges = np.sort(native[1][:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2), axis=1)
    _, counts = np.unique(edges, axis=0, return_counts=True)
    assert native[2] == bool(np.any(counts != 2))


@pytest.mark.parametrize("native", [False, True])
def test_stitching_cleans_collinear_faces_on_both_backends(native):
    """Native and NumPy stitching must not restore coordinate-degenerate faces."""
    vertices = np.array([[0, 0, 0], [1, 0, 0], [2, 0, 0], [0, 1, 0]], dtype=np.float32)
    faces = np.array([[0, 1, 2], [0, 1, 3]], dtype=np.int32)
    result = (vertices, faces) if native else None
    with patch("services.streamed_mesh_stitcher._RUST_MESH_BACKEND.weld_vertices_by_tolerance", return_value=result):
        cleaned_vertices, cleaned_faces = stitch_streamed_mesh(vertices, faces, .4)
    np.testing.assert_array_equal(cleaned_vertices[cleaned_faces], vertices[faces[-1:]])


@pytest.mark.parametrize("structure", ["BCC", "Cubic", "Octet Truss"])
def test_normal_truss_generation_removes_reproduced_zero_area_faces(structure):
    """Compare the same normal production model with and without extraction cleanup."""
    with patch("core.analysis._needs_precise_contour", return_value=False), patch(
        "core.analysis.clean_generated_mesh_with_topology",
        side_effect=lambda vertices, faces: (vertices, faces, None),
    ):
        original = generate_model("Normal", _values(structure), is_preview=False)
    corrected = generate_model("Normal", _values(structure), is_preview=False)
    assert zero_area_triangle_mask(original.vertices, original.faces).any()
    assert not zero_area_triangle_mask(corrected.vertices, corrected.faces).any()
    before = trimesh.Trimesh(original.vertices, original.faces, process=False)
    after = trimesh.Trimesh(corrected.vertices, corrected.faces, process=False)
    assert after.area == pytest.approx(before.area, rel=1e-6)
    assert after.volume == pytest.approx(before.volume, rel=1e-6)
    np.testing.assert_allclose(after.bounds, before.bounds, atol=1e-6)
    assert validated_step_mesh(corrected.vertices, corrected.faces).is_success


def _values(structure):
    return dict(length=4., width=4., height=4., mesh=.4, boundary="Cuboid", radius=0.,
                cell=2., density=30., tpms=structure, lattice_family="lattice",
                tpms_morphology="Solid", tpms_solid_phase="Phase A")
