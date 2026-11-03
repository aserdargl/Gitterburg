"""Regression checks that heavy desktop paths stay outside the UI thread."""

from pathlib import Path
import time
from threading import Event

from PySide6.QtCore import QCoreApplication, QEventLoop, QObject, QTimer

from ui_components.background_task_mixin import BackgroundTaskMixin


def test_geometry_import_and_exact_export_use_background_tasks():
    from unittest.mock import Mock
    from ui_components.main_window_geometry_project_mixin import MainWindowGeometryProjectMixin

    host = MainWindowGeometryProjectMixin()
    host._start_background_task = Mock()
    host._read_imported_geometry = Mock(return_value="geometry")
    host._load_imported_geometry_from_path("shape.stl", 0.2)
    host._read_imported_geometry.assert_not_called()
    task = host._start_background_task.call_args.args
    assert task[2]() == "geometry"
    host._read_imported_geometry.assert_called_once_with("shape.stl", 0.2)
    assert task[3] == host._commit_imported_geometry
    assert task[4] == host._handle_imported_geometry_failed
    model, mesh = object(), object()
    host._current_export_sources = lambda: (model, mesh)
    host._export_current_mesh_files = Mock(return_value=["out.stl"])
    host._start_surface_mesh_export("out.stl", "STL")
    host._export_current_mesh_files.assert_not_called()
    task = host._start_background_task.call_args.args
    assert task[2]() == ["out.stl"]
    host._export_current_mesh_files.assert_called_once_with("out.stl", model, mesh, "STL")
    assert task[3] == host._handle_surface_mesh_exported


def test_fem_preparation_has_no_direct_ui_execution():
    from types import SimpleNamespace
    from unittest.mock import Mock, patch
    from ui_components import mesh_workspace_page as module

    host = module.MeshWorkspacePageMixin()
    host.app = SimpleNamespace(current_mesh=object(), current_model=object(), _start_background_task=Mock())
    with patch.object(module, "prepare_solid_mesh", return_value="solid") as prepare:
        host._solid_mesh_current_object()
        prepare.assert_not_called()
        task = host.app._start_background_task.call_args.args
        assert task[2]() == "solid"
        prepare.assert_called_once_with(host.app.current_mesh, host.app.current_model)
        assert task[3] == host._commit_solid_mesh


def test_project_fdm_and_texture_imports_keep_shared_worker_boundary():
    from unittest.mock import Mock, patch
    from ui_components import main_window_project_file_mixin as project
    from ui_components.main_window_mode_state_mixin import MainWindowModeStateMixin
    from ui_components.fdm_background_operations_mixin import FdmBackgroundOperationsMixin
    from ui_components.texture_selection_mixin import TextureSelectionMixin

    host = project.MainWindowProjectFileMixin()
    host._start_background_task = Mock()
    with patch.object(project, "_read_project_state", return_value="state") as read:
        host._read_project_file("project.json")
        read.assert_not_called()
        task = host._start_background_task.call_args.args
        assert task[2]() == "state"
        read.assert_called_once_with(Path("project.json"))
        assert task[3] == host._handle_project_opened
    fdm = MainWindowModeStateMixin()
    fdm._begin_fdm_apply_feedback = Mock()
    fdm._collect_fdm_printing_profile = Mock(return_value={"layer_thickness": 0.2})
    fdm._start_gcode_import_task = Mock(return_value=True)
    assert fdm._import_gcode_for_fdm_path("part.gcode")
    fdm._start_gcode_import_task.assert_called_once_with("part.gcode", {"layer_thickness": 0.2})
    worker = FdmBackgroundOperationsMixin()
    worker._start_background_task = Mock()
    worker._read_gcode_model = Mock(return_value="gcode")
    worker._start_gcode_import_task("part.gcode", {})
    worker._read_gcode_model.assert_not_called()
    assert worker._start_background_task.call_args.args[2]() == "gcode"
    worker._read_gcode_model.assert_called_once_with("part.gcode", {})
    texture = TextureSelectionMixin()
    texture._start_background_task = Mock()
    texture._read_texture_geometry = Mock(return_value="texture")
    texture._load_texture_stl("texture.stl")
    texture._read_texture_geometry.assert_not_called()
    assert texture._start_background_task.call_args.args[2]() == "texture"
    texture._read_texture_geometry.assert_called_once_with("texture.stl")


def test_viewport_does_not_restore_removed_lod_generation():
    from types import SimpleNamespace
    import numpy as np
    from services.mesh_chunk import MeshChunk
    from services.bounded_mesh_display import iter_display_mesh_parts

    part = MeshChunk(np.zeros((3, 3)), np.array([[0, 1, 2]]))
    model = SimpleNamespace(mesh_chunks=(part,))
    displayed, = iter_display_mesh_parts(model)
    assert displayed is part
    assert displayed.vertices is part.vertices
    assert displayed.faces is part.faces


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
