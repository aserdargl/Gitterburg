"""Regression checks that heavy desktop paths stay outside the UI thread."""

from pathlib import Path
import time
from threading import Event

from PySide6.QtCore import QCoreApplication, QEventLoop, QObject, QTimer

from ui_components.background_task_mixin import BackgroundTaskMixin


ROOT = Path(__file__).resolve().parents[1]


def _source(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def _method(source: str, name: str, next_name: str) -> str:
    return source.split(f"def {name}", 1)[1].split(f"def {next_name}", 1)[0]


def test_geometry_import_and_exact_export_use_background_tasks() -> None:
    source = _source("ui_components/main_window_geometry_project_mixin.py")
    imported = _method(source, "_load_imported_geometry_from_path", "_read_imported_geometry")
    exported = _method(source, "_start_surface_mesh_export", "_export_current_mesh_files")

    assert "_start_background_task" in imported
    assert "load_imported_geometry(" not in imported
    assert "_start_background_task" in exported
    assert "_export_mesh_arrays(" not in exported


def test_fem_preparation_has_no_direct_ui_execution() -> None:
    workspace = _source("ui_components/mesh_workspace_page.py")
    tetra = _method(workspace, "_solid_mesh_current_object", "_fast_hex_mesh_current_object")

    assert "_start_solid_mesh_task" in tetra
    assert "prepare_solid_mesh(" not in tetra


def test_project_fdm_and_texture_imports_keep_shared_worker_boundary() -> None:
    project = _source("ui_components/main_window_project_file_mixin.py")
    fdm = _source("ui_components/main_window_mode_state_mixin.py")
    fdm_tasks = _source("ui_components/fdm_background_operations_mixin.py")
    texture = _source("ui_components/texture_selection_mixin.py")

    assert "_start_background_task" in _method(project, "_read_project_file", "_handle_project_saved")
    assert "_start_gcode_import_task" in _method(fdm, "_import_gcode_for_fdm_path", "_apply_gcode_metadata")
    assert "_start_background_task" in _method(fdm_tasks, "_start_gcode_import_task", "_read_gcode_model")
    assert "_start_background_task" in _method(texture, "_load_texture_stl", "_read_texture_geometry")


def test_viewport_does_not_restore_removed_lod_generation() -> None:
    generation = _source("ui_components/main_window_generation_mixin.py")
    result = _source("services/model_generation_result.py")

    assert "prepare_model_viewport_proxy" not in generation
    assert "prepare_model_viewport_proxy" not in result
    from types import SimpleNamespace
    import numpy as np
    from services.mesh_chunk import MeshChunk
    from services.bounded_mesh_display import iter_display_mesh_parts
    part = MeshChunk(np.zeros((3, 3)), np.array([[0, 1, 2]]))
    model = SimpleNamespace(mesh_chunks=(part,))
    assert tuple(iter_display_mesh_parts(model)) == (part,)


def test_qt_event_loop_keeps_ticking_while_heavy_task_runs() -> None:
    """A worker task must not starve the main Qt event loop."""
    app = QCoreApplication.instance() or QCoreApplication([])
    host = _BackgroundTaskHost()
    event_loop = QEventLoop()
    ticks: list[int] = []
    results: list[str] = []
    heartbeat = QTimer()
    heartbeat.setInterval(10)
    release = Event()
    def tick():
        ticks.append(len(ticks))
        if len(ticks) >= 5:
            release.set()
    heartbeat.timeout.connect(tick)
    heartbeat.start()
    host._start_background_task(
        "responsiveness-probe",
        "Working...",
        lambda: "done" if release.wait(5) else "heartbeat timed out",
        lambda result: (results.append(result), event_loop.quit()),
    )
    timeout = QTimer(event_loop)
    timeout.setSingleShot(True)
    timeout.timeout.connect(event_loop.quit)
    timeout.start(10000)
    event_loop.exec()
    heartbeat.stop()
    timeout.stop()
    app.processEvents()
    assert results == ["done"]
    assert len(ticks) >= 5


def _slow_worker_result() -> str:
    """Simulate a blocking library call in the worker thread."""
    time.sleep(0.15)
    return "done"


class _BackgroundTaskHost(QObject, BackgroundTaskMixin):
    """Minimal QObject host for the shared background lifecycle."""

    def __init__(self) -> None:
        super().__init__()
        self.status = _Status()
        self._init_background_task_state()


class _Status:
    """Capture status text without constructing widgets."""

    def setText(self, _text: str) -> None:
        """Accept background lifecycle status updates."""
