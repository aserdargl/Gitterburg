"""Real-process STEP correctness, cancellation and isolation regressions."""

import time
from unittest.mock import patch

import pytest
import trimesh
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps
from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPControl import STEPControl_Reader
from OCP.TopAbs import TopAbs_FACE
from OCP.TopExp import TopExp_Explorer

import application_bootstrap
from services.step_mesh_exporter import export_step_solid, _worker_command
from services.step_solid_kernel import _solid_shape
from services.step_solid_export_constants import STEP_STAGE_FACES, STEP_WORKER_FLAG
from services.task_cancellation import TaskCancelledError
from services.step_export_progress import read_step_status, write_step_status
from services.step_solid_export_constants import STEP_WORKER_STATUS


def test_progress_reader_ignores_incomplete_records(tmp_path):
    """Concurrent reads must retain the last complete status on Windows."""
    write_step_status(tmp_path, "joining")
    with (tmp_path / STEP_WORKER_STATUS).open("a", encoding="utf-8") as stream:
        stream.write('{"message":')
    assert read_step_status(tmp_path) == {"message": "joining", "error": ""}


def test_coplanar_faces_merge_without_changing_volume(tmp_path):
    """A twelve-triangle cube must return six CAD faces and its original volume."""
    mesh = trimesh.creation.box()
    output = tmp_path / "cube.step"
    export_step_solid(output, mesh.vertices, mesh.faces)
    reader = STEPControl_Reader()
    assert reader.ReadFile(str(output)) == IFSelect_RetDone
    reader.TransferRoots()
    shape = reader.OneShape()
    assert _face_count(shape) == 6
    properties = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, properties)
    assert properties.Mass() == pytest.approx(mesh.volume)
    assert list(tmp_path.iterdir()) == [output]


def test_open_mesh_rejected_before_cad_faces_are_built():
    """Bad topology must fail before the expensive sewing path."""
    mesh = trimesh.creation.box()
    with patch("services.step_solid_kernel.build_indexed_step_shell") as make_face:
        with pytest.raises(ValueError, match="3 open edges"):
            _solid_shape(mesh.vertices, mesh.faces[:-1])
    make_face.assert_not_called()


def test_failure_preserves_existing_destination(tmp_path):
    """Invalid geometry must neither overwrite a file nor leave staging data."""
    output = tmp_path / "existing.step"
    output.write_bytes(b"original")
    mesh = trimesh.creation.box()
    with pytest.raises(ValueError, match="open edges"):
        export_step_solid(output, mesh.vertices, mesh.faces[:-1])
    assert output.read_bytes() == b"original"
    assert list(tmp_path.iterdir()) == [output]


def test_cancel_during_native_face_build_kills_worker_and_cleans_up(tmp_path):
    """Stop must interrupt native CAD work and preserve an existing output."""
    mesh = trimesh.creation.icosphere(subdivisions=5)
    output = tmp_path / "existing.step"
    output.write_bytes(b"original")
    stages = []
    start = time.monotonic()
    face_stage = STEP_STAGE_FACES.partition("{")[0]
    def cancel():
        return any(stage.startswith(face_stage) for stage in stages) or time.monotonic() - start > 30

    with pytest.raises(TaskCancelledError):
        export_step_solid(output, mesh.vertices, mesh.faces, cancel, stages.append)
    assert any(stage.startswith(face_stage) for stage in stages)
    assert time.monotonic() - start < 30
    assert output.read_bytes() == b"original"
    assert list(tmp_path.iterdir()) == [output]


def test_frozen_worker_uses_bootstrap_dispatch(tmp_path):
    """Packaged exports must use the worker flag, never launch another UI."""
    with patch("sys.frozen", True, create=True):
        command = _worker_command(tmp_path)
    assert command[1] == STEP_WORKER_FLAG
    with patch("services.step_export_worker.main", return_value=0) as worker:
        assert application_bootstrap.run_worker_command(command) == 0
    worker.assert_called_once_with([command[0], *command[2:]])
    assert application_bootstrap.run_worker_command(command[:-1]) == 2


def _face_count(shape):
    explorer = TopExp_Explorer(shape, TopAbs_FACE)
    count = 0
    while explorer.More():
        count += 1
        explorer.Next()
    return count
