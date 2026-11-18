"""CAD chunk transport is acknowledged, bounded, and never loads pickle data."""

from io import StringIO
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import numpy as np
import pytest

from services.mesh_chunk import MeshChunk
from services.mesh_chunk_progress import MeshChunkProgress
from services.process_mesh_progress import ProcessMeshReporter, read_process_mesh_block


def test_process_block_round_trip_and_backpressure(tmp_path):
    notified = Event()

    class Notifications(StringIO):
        def flush(self):
            notified.set()

    chunk = MeshChunk(np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], np.float32),
                      np.array([[0, 1, 2]], np.int32))
    progress = MeshChunkProgress(1, 3, chunk, (0, 1, 0, 1, 0, 1))
    reporter = ProcessMeshReporter(tmp_path, Notifications(), timeout=2.)
    with ThreadPoolExecutor(max_workers=1) as executor:
        pending = executor.submit(reporter, progress)
        assert notified.wait(1.)
        assert not pending.done()
        result = read_process_mesh_block(tmp_path, 1)
        pending.result(timeout=2.)
    np.testing.assert_array_equal(result.chunk.vertices, chunk.vertices)
    np.testing.assert_array_equal(result.chunk.faces, chunk.faces)
    assert result.generation_total == 3
    assert not list(tmp_path.glob("mesh_block_*.npz"))


@pytest.mark.parametrize("sequence", [True, -1, "../model", 1.5])
def test_process_block_rejects_invalid_sequence(tmp_path, sequence):
    with pytest.raises(ValueError):
        read_process_mesh_block(tmp_path, sequence)


def test_real_cad_worker_streams_blocks_and_preserves_world_coordinates(tmp_path):
    import json
    import subprocess
    import sys
    from pathlib import Path
    import pyvista as pv
    from services.region_project_domain import RegionProject, RegionRecipe
    from services.region_project_repository import region_project_to_dict
    from services.generated_model_npz import load_generated_model_npz
    from services.process_mesh_progress import PREFIX

    path = tmp_path / "source.stl"
    pv.Box(bounds=(10, 14, 20, 24, 30, 34)).triangulate().save(path)
    project = RegionProject(regions=[RegionRecipe("Region", str(path), mesh=.5, cell=2., density=30.)], transitions=[])
    input_path = tmp_path / "input.json"
    output_path = tmp_path / "model.npz"
    input_path.write_text(json.dumps({"project": region_project_to_dict(project), "chunked_generation": True}), encoding="utf-8")
    process = subprocess.Popen([sys.executable, "-m", "services.region_project_worker", str(input_path), str(output_path)],
                               cwd=Path(__file__).resolve().parents[1], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               text=True, encoding="utf-8")
    blocks = []

    def consume():
        for line in process.stdout:
            if line.startswith(PREFIX):
                blocks.append(read_process_mesh_block(tmp_path, json.loads(line[len(PREFIX):])))
        return process.wait(timeout=5.)

    try:
        with ThreadPoolExecutor(max_workers=1) as executor:
            pending = executor.submit(consume)
            try:
                code = pending.result(timeout=30.)
            finally:
                if process.poll() is None:
                    process.kill()
        assert code == 0, process.stderr.read()
        assert blocks
        assert all(block.chunk.vertices[:, 0].min() >= 9.9 for block in blocks if len(block.chunk.faces))
        model = load_generated_model_npz(output_path)
        from services.model_mesh_parts import iter_model_mesh_parts, model_mesh_bounds
        try:
            assert sum(len(part.faces) for part in iter_model_mesh_parts(model)) > 0
            lower, _ = model_mesh_bounds(model)
            assert lower[0] >= 9.9
            assert lower[2] >= 29.9
        finally:
            for name in ("mesh_chunks", "solid_field_store", "raw_field_store", "threshold_field_store"):
                store = getattr(model, name, None)
                if hasattr(store, "close"):
                    store.close()
    finally:
        if process.poll() is None:
            process.kill()
        process.wait()


def test_qt_receiver_handles_split_notifications_and_discards_late_blocks(qt_application, tmp_path):
    from types import SimpleNamespace
    from unittest.mock import Mock
    from PyQt6.QtCore import QObject, pyqtSignal as Signal
    from ui_components.process_mesh_progress import ProcessMeshReceiver
    from services.process_mesh_progress import PREFIX

    class Process(QObject):
        readyReadStandardOutput = Signal()
        data = b""

        def readAllStandardOutput(self):
            data, self.data = self.data, b""
            return data

    process = Process()
    process.kill = Mock()
    jobs = []
    controller = Mock()
    app = SimpleNamespace(chunked_generation=controller, _next_generation_id=lambda: 7,
                          submit_background=lambda *args, **kwargs: jobs.append(args), status=Mock())
    receiver = ProcessMeshReceiver(app, process, tmp_path, False)
    process.data = PREFIX.encode() + b"1"
    process.readyReadStandardOutput.emit()
    assert not jobs
    process.data = b"\n"
    process.readyReadStandardOutput.emit()
    assert len(jobs) == 1
    progress = object()
    jobs[0][2](progress)
    controller.receive_chunk.assert_called_once_with(7, progress)
    receiver.finish()
    jobs[0][2](progress)
    receiver.finish()
    controller.receive_chunk.assert_called_once()
    controller.finish.assert_called_once()
