"""Focused chunked-generation cache, signal, and measurement contracts."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
import pytest
from PySide6.QtWidgets import QWidget, QGridLayout

from services.streamed_field_cache import StreamedFieldCache
from services.persistent_streamed_field_store import PersistentStreamedFieldStore
from services.process_memory import (
    format_generation_measurements, format_generation_measurements_compact, format_generation_measurements_tiny,
)
from services.streamed_generation_settings import set_streamed_generation_enabled, streamed_generation_enabled
from services.generation_request import GenerationRequest
from services.generation_worker import ModelGenerationWorker
from services.result import Result
from ui_components.chunked_generation_controller import ChunkedGenerationController


def test_spill_readback_and_cleanup(tmp_path):
    cache = StreamedFieldCache(0)
    values = np.arange(16, dtype=np.float32)
    assert cache.store(1, values, True, object())
    directory = Path(cache._temporary.name)
    assert cache.ram_bytes == 0
    assert cache.spilled_bytes == values.nbytes
    assert cache.peek(1).grid is None
    np.testing.assert_array_equal(cache.take(1).values, values)
    assert not list(directory.glob("*.npy"))
    assert cache.hits == 1
    cache.close()
    assert not directory.exists()


def test_disk_failure_falls_back():
    cache = StreamedFieldCache(0)
    with patch("services.streamed_field_cache.np.save", side_effect=OSError("full")):
        assert not cache.store(0, np.ones(5, np.float32))
    assert cache.take(0) is None
    assert (cache.hits, cache.misses, cache.spilled_count) == (0, 1, 0)
    cache.close()


def test_persistent_store_cap():
    store = PersistentStreamedFieldStore()
    with patch("services.persistent_streamed_field_store.STREAMED_FIELD_CACHE_RAM_CAP_BYTES", 16):
        store.configure(1000)
    assert not store.put("test", 0, object(), 17)
    assert store.put("test", 0, object(), 16)
    assert store.put("test", 1, object(), 16)
    assert store.stored_bytes == 16
    assert store.get("test", 0) is None


@pytest.mark.parametrize("cancel", [True, False])
def test_generation_finally_cleans_spills(cancel):
    from services import model_slab_pipeline as pipeline
    from test_streamed_field_cache import _generation_input
    values, context, resolution = _generation_input()
    cache = StreamedFieldCache(0)
    cache.store(99, np.ones(4, np.float32))
    directory = Path(cache._temporary.name)
    with patch.object(pipeline, "_generation_field_cache", return_value=cache):
        if cancel:
            with pytest.raises(Exception):
                pipeline.generate_model_streamed("Normal", values, context, resolution, lambda: True, False, slab_target_voxels=600)
        else:
            with patch.object(pipeline, "_streamed_outer_threshold", side_effect=RuntimeError("failed")):
                with pytest.raises(RuntimeError):
                    pipeline.generate_model_streamed("Normal", values, context, resolution, None, False, slab_target_voxels=600)
    assert not directory.exists()


@pytest.mark.parametrize("enabled", [False, True])
def test_worker_reporter_signal(enabled):
    set_streamed_generation_enabled(enabled)
    request = GenerationRequest(7, "Normal", {}, False, None, None, "Max", "test")
    generator = Mock()
    generator.generate.return_value = Result.ok(None)
    worker = ModelGenerationWorker(request, generator, Mock())
    received = []
    worker.mesh_chunk_ready.connect(lambda ident, chunk: received.append((ident, chunk)))
    worker._generate_model()
    reporter = generator.generate.call_args.args[-1]
    if enabled:
        reporter("first")
        reporter("second")
        assert received == [(7, "first"), (7, "second")]
    else:
        assert reporter is None
        assert not received
    set_streamed_generation_enabled(False)


def test_panel_toggle_and_state_roundtrip(qt_application):
    from constants import STREAMED_GENERATION_STATE_KEY
    from ui_components.left_panel_state_mixin import LeftPanelStateMixin
    window = QWidget()
    window.preview_container = QWidget(window)
    window.preview_layout = QGridLayout(window.preview_container)
    window.plotter = None
    window._schedule_left_panel_state_save = Mock()
    window.chunked_generation = ChunkedGenerationController(window)
    controller = window.chunked_generation
    assert not controller.button.isChecked()
    controller.button.setChecked(True)
    assert streamed_generation_enabled()
    window._schedule_left_panel_state_save.assert_called_once()
    # Exercise the production persistence functions with unrelated UI paths stubbed.
    host = Mock()
    host.chunked_generation = controller
    host._collect_left_panel_inputs.return_value = {}
    host._collect_feature_workbench_routes.return_value = []
    with patch("ui_components.left_panel_state_mixin.collect_scalar_bar_state", return_value={}):
        state = LeftPanelStateMixin._collect_left_panel_state(host)
    assert state[STREAMED_GENERATION_STATE_KEY] is True
    controller.button.setChecked(False)
    with patch("ui_components.production_model_button.restore_generation_settings"):
        LeftPanelStateMixin._apply_left_panel_state_values(host, state)
    assert controller.button.isChecked()
    assert streamed_generation_enabled()
    controller.start(SimpleNamespace(generation_id=3))
    assert controller.timer.interval() == 500
    assert controller.render_timer.interval() == 200
    controller.finish()
    assert controller.started is None
    assert not controller.timer.isActive()
    controller.button.setChecked(False)
    window.close()


def test_panel_formatting():
    assert format_generation_measurements(1024**2, 2*1024**2, 1.23, (3, 8)) == "RAM 1 MiB | Peak 2 MiB\nBlocks 3/8 | Elapsed 1.2 s"
    assert format_generation_measurements(1024**2, 2*1024**2, 1.23) == "RAM 1 MiB | Peak 2 MiB\nElapsed 1.2 s"
    assert format_generation_measurements(None, 0, 2) == "Elapsed 2.0 s"
    assert format_generation_measurements_compact(1024**2, 1.23) == "RAM 1 MiB\n1.2 s"
    assert format_generation_measurements_compact(None, 2) == "2.0 s"
    assert format_generation_measurements_tiny(1536 * 1024**2, 12.34) == "1.5 GiB\n12.3 s"


def test_worker_queue_is_bounded_and_cancellation_releases_waiter():
    from threading import Thread
    worker = ModelGenerationWorker(GenerationRequest(9, "Normal", {}, False, None, None, "Max", "queue"), Mock(), Mock())
    worker.enable_chunk_backpressure()
    received = []
    worker.mesh_chunk_ready.connect(lambda ident, chunk: received.append(chunk))
    worker._report_mesh_chunk("first")
    worker._report_mesh_chunk("second")
    assert not worker._chunk_slots.acquire(blocking=False)
    worker.acknowledge_chunk(9)
    assert worker._chunk_slots.acquire(blocking=False)
    worker.cancel()
    thread = Thread(target=worker._report_mesh_chunk, args=("discarded",))
    thread.start()
    thread.join(timeout=2)
    assert not thread.is_alive()
    assert received == ["first", "second"]


def test_progress_delivery_is_queued_to_gui_thread(qt_application):
    from PySide6.QtCore import QThread, Qt, QEventLoop
    from time import monotonic
    window = QWidget()
    window.preview_container = QWidget(window)
    window.preview_layout = QGridLayout(window.preview_container)
    window.plotter = None
    window._schedule_left_panel_state_save = Mock()
    controller = ChunkedGenerationController(window)
    controller.generation_id = 12
    request = GenerationRequest(12, "Normal", {}, False, None, None, "Max", "threads")
    worker = ModelGenerationWorker(request, Mock(), Mock())
    worker.enable_chunk_backpressure()
    received = []
    controller._append_chunk = lambda ident, progress: received.append(QThread.currentThread())
    worker.mesh_chunk_ready.connect(controller.receive_chunk, Qt.ConnectionType.QueuedConnection)
    controller.chunk_consumed.connect(worker.acknowledge_chunk, Qt.ConnectionType.DirectConnection)
    from threading import Thread
    thread = Thread(target=worker._report_mesh_chunk, args=(object(),))
    thread.start()
    thread.join(timeout=2)
    assert not received
    deadline = monotonic() + 2
    while not received and monotonic() < deadline:
        qt_application.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 10)
    assert received == [qt_application.thread()]
    controller.finish()
    window.close()


def test_live_geometry_stays_inside_display_budget(qt_application, monkeypatch):
    import pyvista as pv
    from services.mesh_chunk import MeshChunk
    from services.mesh_chunk_progress import MeshChunkProgress
    from services import bounded_mesh_display
    monkeypatch.setattr(bounded_mesh_display, "DISPLAY_FACE_BUDGET", 100)
    window = QWidget()
    window.preview_container = QWidget(window)
    window.preview_layout = QGridLayout(window.preview_container)
    window.plotter = Mock()
    window._clear_render_scene = Mock()
    window._schedule_left_panel_state_save = Mock()
    controller = ChunkedGenerationController(window)
    controller.blocks = (0, 4)
    controller.generation_id = 1
    mesh = pv.Sphere(theta_resolution=20, phi_resolution=20)
    chunk = MeshChunk(np.asarray(mesh.points), mesh.faces.reshape(-1, 4)[:, 1:].astype(np.int32))
    for index in range(4):
        controller.receive_chunk(1, MeshChunkProgress(index+1, 4, chunk, tuple(mesh.bounds)))
        assert controller.faces <= 100
    assert not controller.actors
    assert window.plotter.render.call_count == 0
    controller.flush()
    assert len(controller.actors) == 1
    assert controller.actors[0].dataset is controller._mesh_buffer.data
    assert controller._mesh_buffer.data.GetNumberOfCells() == controller.faces
    window._clear_render_scene.assert_called_once()
    controller.flush()
    assert window.plotter.render.call_count == 1
    controller.finish()
    assert not controller.actors
    assert window.plotter.remove.call_count == 1
    assert controller._mesh_buffer is None
    assert controller.faces == 0
    window.close()


def test_spill_directory_is_removed_at_interpreter_exit():
    import subprocess
    import sys
    script = "from services.streamed_field_cache import StreamedFieldCache; import numpy as np; c=StreamedFieldCache(0); c.store(0,np.ones(4,np.float32)); print(c._temporary.name)"
    completed = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, check=True)
    assert not Path(completed.stdout.strip()).exists()


@pytest.mark.parametrize("finish", [False, True])
def test_single_actor_grows_reclaims_unused_budget_and_clears(qt_application, monkeypatch, finish):
    from services import bounded_mesh_display
    from services.mesh_chunk import MeshChunk
    from services.mesh_chunk_progress import MeshChunkProgress

    monkeypatch.setattr(bounded_mesh_display, "DISPLAY_FACE_BUDGET", 12)
    window = QWidget()
    window.preview_container = QWidget(window)
    window.preview_layout = QGridLayout(window.preview_container)
    window.plotter = Mock()
    window._schedule_left_panel_state_save = Mock()
    controller = ChunkedGenerationController(window)
    controller.button.setChecked(True)
    controller.start(SimpleNamespace(generation_id=17))
    triangle = MeshChunk(np.eye(3, dtype=np.float32), np.array([[0, 1, 2]], np.int32))
    empty = MeshChunk(np.empty((0, 3), np.float32), np.empty((0, 3), np.int32))
    bounds = (0., 1., 0., 1., 0., 1.)
    controller.receive_chunk(17, MeshChunkProgress(1, 4, empty, bounds))
    controller.receive_chunk(17, MeshChunkProgress(2, 4, triangle, bounds))
    controller.flush()
    actor = controller.actors[0]
    data = actor.dataset
    controller.receive_chunk(17, MeshChunkProgress(3, 4, triangle, bounds))
    controller.flush()
    assert controller.actors == [actor]
    assert actor.dataset is data
    assert data.GetNumberOfCells() == 2
    dense = MeshChunk(triangle.vertices, np.tile(triangle.faces, (20, 1)))
    # A deterministic reducer isolates the budget-allocation contract.
    allowances = []
    def reduce(chunk, budget):
        allowances.append(budget)
        return MeshChunk(chunk.vertices, chunk.faces[:budget])
    monkeypatch.setattr(bounded_mesh_display, "sampled_progress_chunk", reduce)
    controller.receive_chunk(17, MeshChunkProgress(4, 4, dense, bounds))
    assert allowances == [10]
    controller.flush()
    assert data.GetNumberOfCells() == 12
    assert data.GetNumberOfPoints() <= 36
    assert window.plotter.add.call_count == 1
    if finish:
        controller.finish()
    else:
        # Cancellation/failure use finish; clear also releases unpublished data.
        controller.clear()
        controller.finish()
    assert not controller.actors
    assert controller._mesh_buffer is None
    assert not controller.dirty
    assert controller.faces == 0
    controller.receive_chunk(17, MeshChunkProgress(4, 4, dense, bounds))
    controller.flush()
    assert not controller.actors
    controller.button.setChecked(False)
    window.close()
