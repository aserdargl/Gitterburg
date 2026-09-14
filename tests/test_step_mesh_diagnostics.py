"""STEP diagnostics preserve source IDs and survive the isolated export path."""

import numpy as np
import pytest
import trimesh

from services.step_mesh_validation import validated_step_mesh
from services.step_mesh_exporter import export_step_geometry


def test_reports_multiple_issues_without_indexing_invalid_faces():
    """Report independent failures together, retaining original vertex/face IDs."""
    vertices = np.array([[0., 0., 0.], [1., 0., 0.], [0., 1., 0.], [np.nan, 0., 0.]])
    faces = np.array([[0, 1, 2], [0, 0, 1], [0, 1, 9], [0, 1, 3], [-1, 1, 2]])
    error = validated_step_mesh(vertices, faces).error
    assert "Non-finite vertices (NaN/Inf): 1. Example IDs: [3]" in error
    assert "Faces with out-of-range indices: 2. Example IDs: [2, 4]" in error
    assert "Faces referencing non-finite vertices: 1. Example IDs: [3]" in error
    assert "Zero-area triangles (coincident or collinear vertices): 1. Example IDs: [1]" in error
    assert "vertices[3] = [nan, 0.0, 0.0]" in error
    assert "faces[2] = [0, 1, 9]" in error
    assert "Area checks skipped for 3 faces" in error
    assert "zero-based" in error


@pytest.mark.parametrize("vertices,faces,expected", [
    (np.zeros((3, 2)), np.zeros((1, 3), dtype=int), "Invalid vertices shape"),
    (np.zeros((3, 3)), np.zeros((1, 4), dtype=int), "Invalid faces shape"),
    (np.zeros((3, 3)), np.zeros((1, 3)), "Invalid faces dtype"),
    (np.full((3, 3), "bad"), np.zeros((1, 3), dtype=int), "Invalid vertices dtype"),
])
def test_malformed_arrays_return_actionable_result(vertices, faces, expected):
    """Invalid shapes and dtypes must produce diagnostics instead of indexing errors."""
    result = validated_step_mesh(vertices, faces)
    assert not result.is_success
    assert expected in result.error
    assert "Input: vertices shape=" in result.error


def test_examples_are_bounded_but_counts_are_complete():
    """Large bad meshes must not flood the error dialog with every face."""
    vertices = np.zeros((3, 3))
    faces = np.tile([0, 1, 2], (100, 1))
    error = validated_step_mesh(vertices, faces).error
    assert "collinear vertices): 100." in error
    assert "faces[9]" in error
    assert "faces[10]" not in error


def test_collinear_distinct_vertices_are_reported():
    """Zero-area detection must also cover distinct vertices on a line."""
    vertices = np.array([[0., 0., 0.], [1., 0., 0.], [2., 0., 0.]])
    result = validated_step_mesh(vertices, np.array([[0, 1, 2]]))
    assert "collinear vertices): 1. Example IDs: [0]" in result.error


@pytest.mark.parametrize("coordinate", [np.nan, np.inf, -np.inf])
def test_nonfinite_vertex_reports_coordinates_and_affected_faces(coordinate):
    """NaN and both infinity signs must identify the vertex and its incident face."""
    vertices = np.eye(3)
    vertices[1, 0] = coordinate
    faces = np.array([[0, 1, 2]])
    error = validated_step_mesh(vertices, faces).error
    assert "Non-finite vertices (NaN/Inf): 1. Example IDs: [1]" in error
    assert "Faces referencing non-finite vertices: 1. Example IDs: [0]" in error
    assert f"vertices[1] = [{coordinate}, 1.0, 0.0]" in error


def test_valid_mesh_is_accepted_without_mutating_input():
    """Diagnostics must preserve valid export geometry and caller-owned arrays."""
    mesh = trimesh.creation.box()
    vertices, faces = mesh.vertices.copy(), mesh.faces.copy()
    assert validated_step_mesh(vertices, faces).is_success
    np.testing.assert_array_equal(vertices, mesh.vertices)
    np.testing.assert_array_equal(faces, mesh.faces)


def test_worker_failure_retains_diagnostics_and_destination(tmp_path):
    """The UI-facing exception must retain the complete multiline worker report."""
    mesh = trimesh.creation.box()
    faces = mesh.faces.copy()
    faces[2] = [0, 0, 1]
    output = tmp_path / "existing.step"
    output.write_bytes(b"original")
    with pytest.raises(ValueError) as failure:
        export_step_geometry(output, mesh.vertices, faces)
    assert "STEP export process failed (exit 1)" in str(failure.value)
    assert "Example IDs: [2]" in str(failure.value)
    assert "Triangles with coincident vertex coordinates: 1" in str(failure.value)
    assert "faces[2] vertex coordinates (same order as indices)" in str(failure.value)
    assert output.read_bytes() == b"original"
    assert list(tmp_path.iterdir()) == [output]
