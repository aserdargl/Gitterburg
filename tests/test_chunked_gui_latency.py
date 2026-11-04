"""Progress delivery must never run production-scale VTK reduction on Qt."""

from time import perf_counter, sleep
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import vtk
from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QWidget

from services.bounded_mesh_display import sampled_progress_chunk
from services.mesh_chunk import MeshChunk
from services.mesh_chunk_progress import MeshChunkProgress
from ui_components.chunked_generation_controller import ChunkedGenerationController


def test_large_chunk_delivery_preserves_gui_heartbeat(qt_application, monkeypatch):
    """Model a slow native reducer; queued progress must leave cancel timers free."""
    reducer = Mock()
    reducer.Update.side_effect = lambda: sleep(0.4)
    reducer.GetOutput.return_value = vtk.vtkPolyData()
    monkeypatch.setattr(vtk, "vtkQuadricDecimation", lambda: reducer)
    window = QWidget()
    window.plotter = Mock()
    window._schedule_left_panel_state_save = Mock()
    controller = ChunkedGenerationController(window)
    controller.button.setChecked(True)
    controller.start(SimpleNamespace(generation_id=1))
    controller.render_timer.stop()
    chunk = MeshChunk(np.eye(3, dtype=np.float32), np.tile([[0, 1, 2]], (1_000_000, 1)))
    progress = MeshChunkProgress(1, 100, chunk, (0., 1., 0., 1., 0., 1.))
    # Exclude one-time lazy module loading from the delivery latency contract.
    empty = MeshChunk(np.empty((0, 3), np.float32), np.empty((0, 3), np.int32))
    controller.receive_chunk(1, MeshChunkProgress(1, 100, empty, progress.model_bounds))
    ticks = []
    heartbeat = QTimer()
    heartbeat.timeout.connect(lambda: ticks.append(perf_counter()))
    heartbeat.start(10)
    loop = QEventLoop()
    QTimer.singleShot(20, lambda: controller.receive_chunk(1, progress))
    QTimer.singleShot(100, loop.quit)
    try:
        loop.exec()
        assert len(ticks) >= 4
        assert max(b - a for a, b in zip(ticks, ticks[1:])) < 0.2
        assert controller.faces == 2_000
        reducer.Update.assert_not_called()
    finally:
        heartbeat.stop()
        controller.finish()
        controller.button.setChecked(False)
        window.close()


def test_progress_sampling_preserves_source_and_spans_block():
    vertices = np.arange(900, dtype=np.float32).reshape(-1, 3)
    faces = np.arange(300, dtype=np.int32).reshape(-1, 3)
    chunk = MeshChunk(vertices, faces)
    before = (vertices.tobytes(), faces.tobytes())
    sampled = sampled_progress_chunk(chunk, 7)
    assert len(sampled.faces) == 7
    np.testing.assert_array_equal(sampled.vertices[sampled.faces[0]], vertices[faces[0]])
    np.testing.assert_array_equal(sampled.vertices[sampled.faces[-1]], vertices[faces[-1]])
    assert before == (vertices.tobytes(), faces.tobytes())
