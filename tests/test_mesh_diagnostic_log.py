"""Persistent evidence must preserve input geometry and distinguish topology defects."""

import json
from unittest.mock import patch

import numpy as np
import pytest
import trimesh

from services import mesh_diagnostic_log as diagnostic_log
from services.mesh_topology_diagnostic import mesh_topology_diagnostic
from services.adaptive_tetra_mesher import tetrahedralize_surface


@pytest.fixture(autouse=True)
def diagnostic_directory(tmp_path, monkeypatch):
    """Keep diagnostic evidence local to each test."""
    monkeypatch.setattr(diagnostic_log, "MESH_DIAGNOSTIC_DIRECTORY", tmp_path)


def test_open_and_nonmanifold_edges_are_distinguished():
    """A third incident face is not reported as a missing boundary face."""
    cube = trimesh.creation.box()
    closed = mesh_topology_diagnostic(cube.vertices, cube.faces)
    opened = mesh_topology_diagnostic(cube.vertices, cube.faces[:-1])
    duplicated = mesh_topology_diagnostic(cube.vertices, np.vstack((cube.faces, cube.faces[:1])))
    assert closed["boundary_edges"] == closed["nonmanifold_edges"] == 0
    assert opened["boundary_edges"] == 3 and opened["nonmanifold_edges"] == 0
    assert duplicated["nonmanifold_edges"] == 3 and duplicated["boundary_edges"] == 0


def test_snapshot_retains_exact_arrays_and_correlates_stages(tmp_path):
    """Reports share a fingerprint while retaining one unchanged failing mesh."""
    vertices = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], dtype=np.float32)
    faces = np.array([[0, 1, 2]], dtype=np.int32)
    for stage in ("step_input", "tetra_input"):
        diagnostic_log.record_mesh_diagnostic(stage, vertices, faces, {"session_id": "example"})
    reports = [json.loads(path.read_text()) for path in tmp_path.glob("*.json")]
    assert len(reports) == 2 and reports[0]["mesh_sha256"] == reports[1]["mesh_sha256"]
    assert len(list(tmp_path.glob("*.npz"))) == 1
    with np.load(reports[0]["snapshot"], allow_pickle=False) as saved:
        np.testing.assert_array_equal(saved["vertices"], vertices)
        np.testing.assert_array_equal(saved["faces"], faces)
        assert saved["vertices"].dtype == vertices.dtype


def test_logging_failure_does_not_abort_operation():
    """Unavailable storage must not replace a geometry result with an IO failure."""
    with patch.object(diagnostic_log, "_record_mesh", side_effect=OSError("read only")):
        assert diagnostic_log.record_mesh_diagnostic("test", [], []) == {}


def test_invalid_indices_are_logged_without_indexing_vertices(tmp_path):
    """Malformed export arrays still leave usable evidence."""
    result = diagnostic_log.record_mesh_diagnostic("test", np.zeros((1, 3)), np.array([[0, 1, 2]]))
    assert result["invalid_arrays"]
    assert len(list(tmp_path.glob("*.npz"))) == 1


def test_tetra_rejection_explains_nonmanifold_edges():
    """The closed-looking surface must fail before TetGen with the correct cause."""
    cube = trimesh.creation.box()
    faces = np.vstack((cube.faces, cube.faces[:1]))
    with patch("services.adaptive_tetra_mesher._run_tetgen") as run:
        result = tetrahedralize_surface(cube.vertices, faces, .4)
    assert not result.is_success
    assert "boundary_edges=0" in result.error
    assert "nonmanifold_edges=3" in result.error
    run.assert_not_called()
