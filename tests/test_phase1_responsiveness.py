"""Exercise Phase 1 entry points with measured GUI heartbeat and real meshes."""
from time import sleep
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import numpy as np
import pyvista as pv
import pytest
from PySide6.QtCore import QProcess, QThread
from PySide6.QtWidgets import QComboBox, QLabel, QLineEdit

from services.region_project_domain import RegionProject
from services.result import Result
from services.texture.disk_history_repository import DiskTextureHistoryRepository
from services.texture.history import TextureGeometryHistory
from services.texture.history_mesh_serializer import PyVistaTextureHistoryMeshSerializer
from services.texture.operation_tree import TextureOperationTree
from services.wall_parameter_solver import FamilyCalibration
from tests.qt_heartbeat import measure_operation
from tests.test_keyed_background_tasks import TaskHost
from ui_components.mode_page_fields_mixin import ModePageFieldsMixin
from ui_components.region_designer_preview_mixin import RegionDesignerPreviewMixin
from ui_components.region_studio_contacts_mixin import RegionStudioContactsMixin
from ui_components.region_studio_generation_mixin import RegionStudioGenerationMixin
from ui_components.texture_selection_mixin import TextureSelectionMixin
from ui_components.topology_workspace import TopologyWorkspace


def delayed(value, app):
    def work(*args, **kwargs):
        assert QThread.currentThread() != app.thread()
        sleep(.3)
        return value
    return work


def responsive(host, start, label):
    maximum, p95 = measure_operation(start, lambda: not host._background_tasks and not host._background_pending)
    assert maximum < 100, (label, maximum)
    print(f"{label}: max={maximum:.1f}, p95={p95:.1f} ms")


def gui_callback(app, callback=lambda *a: None):
    def commit(*args, **kwargs):
        assert QThread.currentThread() == app.thread()
        return callback(*args)
    return commit


@pytest.mark.parametrize("wall", [False, True])
def test_calibration_responsiveness(monkeypatch, qt_application, wall):
    app = TaskHost()
    app.current_main_tab = "tpms"
    app.inputs = {}
    host = SimpleNamespace(app=app)
    for name in dir(ModePageFieldsMixin):
        if name.startswith(("_density_thickness", "_wall_", "_write_wall", "_write_density", "_capture_wall", "_revert_wall")):
            setattr(host, name, getattr(ModePageFieldsMixin, name).__get__(host) if not isinstance(ModePageFieldsMixin.__dict__.get(name), staticmethod) else getattr(ModePageFieldsMixin, name))
    mode = "Wall Layers" if wall else "Normal"
    for suffix, value in [("dens", "30"), ("field_thickness", "1"), ("cell", "4"), ("layer_thickness", "1"), ("layer_count", "2")]:
        app.inputs[f"{mode}_{suffix}"] = QLineEdit(value)
    combo = QComboBox()
    combo.addItem("Gyroid")
    app.inputs[f"{mode}_type"] = combo
    calibration = FamilyCalibration(np.array([1., 99.]), np.array([.01, .99]))
    monkeypatch.setattr("ui_components.mode_page_fields_mixin.build_calibration", delayed(calibration, qt_application))
    call = (lambda: ModePageFieldsMixin._recompute_wall_params(host, "density")) if wall else (lambda: ModePageFieldsMixin._recompute_density_thickness_pair(host, mode))
    responsive(app, call, "wall calibration" if wall else "paired calibration")


def test_region_import_and_preview_responsiveness(monkeypatch, qt_application, tmp_path):
    path = tmp_path / "region.stl"
    pv.Cube().triangulate().save(path)
    app = TaskHost()
    app.region_studio_project = RegionProject()
    app.region_studio_status = QLabel()
    committed = []
    app._show_imported_mesh = gui_callback(qt_application, lambda mesh: committed.append(mesh))
    host = SimpleNamespace(app=app, _region_studio_refresh_table=Mock(), _region_contacts_refresh=Mock())
    host._commit_region_import_preview = lambda value: RegionStudioContactsMixin._commit_region_import_preview(host, value)
    monkeypatch.setattr("ui_components.region_studio_contacts_mixin.get_open_file_names", lambda *a: [str(path)])
    from services.region_project_mesh import create_project_from_stl_paths
    def load(*args, **kwargs):
        assert QThread.currentThread() != qt_application.thread()
        sleep(.3)
        return create_project_from_stl_paths(*args, **kwargs)
    monkeypatch.setattr("services.region_project_mesh.create_project_from_stl_paths", load)
    responsive(app, lambda: RegionStudioContactsMixin._region_studio_import(host), "region import + preview")
    assert committed[0].n_cells == 12


@pytest.mark.parametrize("preview", [True, False])
def test_designer_generation_responsiveness(monkeypatch, qt_application, preview):
    host = TaskHost()
    host.project = RegionProject()
    host._sync_project_from_table = Mock()
    host.preview_hint = QLabel()
    host.send_btn = Mock()
    host._set_host_status = Mock()
    host._render_model = gui_callback(qt_application)
    model = SimpleNamespace(vertices=np.zeros((3, 3)), faces=np.array([[0, 1, 2]]))
    monkeypatch.setattr("services.region_project_generation.generate_region_project", delayed(model, qt_application))
    responsive(host, lambda: RegionDesignerPreviewMixin.generate(host, preview), f"designer preview={preview}")
    assert host.current_model is model


def test_studio_result_loading_responsiveness(monkeypatch, qt_application, tmp_path):
    app = TaskHost()
    output = tmp_path / "result.npz"
    output.touch()
    app._region_generation_output_path = output
    app.region_single_model_builder = Mock()
    app.region_model_cache_loader = SimpleNamespace(load=lambda *args: Result.ok(None))
    app.product_action_queue = Mock()
    app._gradient_data_available = lambda _: False
    app._render_current_model = gui_callback(qt_application)
    app.record_last_generated_product = Mock()
    app._complete_product_action = Mock()
    app.current_mode = "Region Studio"
    model = SimpleNamespace(vertices=np.zeros((3, 3)), faces=np.array([[0, 1, 2]]))
    host = SimpleNamespace(app=app, _qobject_is_valid=lambda _: True,
                           _region_studio_generation_cleanup=Mock(), _region_studio_set_status=Mock(),
                           _region_studio_model_status=lambda *a: "done", _region_studio_show_generation_warnings=Mock())
    process = Mock()
    process.readAllStandardError.return_value = b""
    monkeypatch.setattr("ui_components.region_studio_generation_mixin.load_generated_model_npz", delayed(model, qt_application))
    responsive(app, lambda: RegionStudioGenerationMixin._region_studio_generation_finished(host, process, 0, QProcess.ExitStatus.NormalExit, []), "studio result/cache")
    assert app.current_model is model
    host._region_studio_generation_cleanup.assert_called_once()


def test_topology_preprocessing_and_export(monkeypatch, qt_application, tmp_path):
    app = TaskHost()
    mesh = pv.Sphere(theta_resolution=24, phi_resolution=24)
    page = SimpleNamespace(status=QLabel(), sync_actions=Mock())
    committed = []
    host = SimpleNamespace(app=app, page=page, cancel_region_edit=Mock(), _commit_source=gui_callback(qt_application, lambda surface, name: committed.append(surface)))
    original = pv.PolyData.clean
    def clean(mesh, *args, **kwargs):
        assert QThread.currentThread() != qt_application.thread()
        sleep(.3)
        return original(mesh, *args, **kwargs)
    monkeypatch.setattr(pv.PolyData, "clean", clean)
    responsive(app, lambda: TopologyWorkspace.set_source(host, mesh, "sphere"), "topology preprocessing")
    assert committed[0].n_cells == mesh.n_cells
    host.busy = False
    host.output = SimpleNamespace(surface=committed[0])
    target = tmp_path / "result.stl"
    monkeypatch.setattr("ui_components.topology_workspace.get_save_file_name", lambda *a: str(target))
    original_save = pv.PolyData.save
    def save(mesh, *args, **kwargs):
        assert QThread.currentThread() != qt_application.thread()
        sleep(.3)
        return original_save(mesh, *args, **kwargs)
    monkeypatch.setattr(pv.PolyData, "save", save)
    responsive(app, lambda: TopologyWorkspace.export_result(host), "topology STL export")
    assert pv.read(target).n_cells == mesh.n_cells


class HistoryHost(TextureSelectionMixin, TaskHost):
    def _restore_texture_preview_mesh(self):
        pass

    def _update_texture_history_controls(self):
        pass

    def _clear_texture_preview_cache(self):
        pass

    def apply_render_settings(self, **kwargs):
        assert QThread.currentThread() == self.thread()


def test_history_persistence_undo_redo_responsiveness(monkeypatch, qt_application, tmp_path):
    host = HistoryHost()
    serializer = PyVistaTextureHistoryMeshSerializer()
    original = serializer.save
    def save(*args):
        assert QThread.currentThread() != qt_application.thread()
        sleep(.3)
        return original(*args)
    monkeypatch.setattr(serializer, "save", save)
    repository = DiskTextureHistoryRepository(tmp_path, serializer, lambda: uuid4().hex)
    host.texture_history = TextureGeometryHistory(repository, Mock(), 20, 10000000)
    host.texture_operation_tree = TextureOperationTree(lambda: uuid4().hex, 20)
    host.selection_controller = SimpleNamespace(selected_face_indices={1}, set_mesh=gui_callback(qt_application), update_selection_visual=Mock())
    original_mesh = pv.Cube().triangulate()
    host.current_mesh = original_mesh.copy()
    responsive(host, lambda: host._record_texture_history(original_mesh, {1}), "history persistence")
    host.current_mesh.points += 2
    changed = host.current_mesh.points.copy()
    responsive(host, host.undo_texture_geometry, "history undo")
    assert np.allclose(host.current_mesh.points, original_mesh.points)
    responsive(host, host.redo_texture_geometry, "history redo")
    assert np.allclose(host.current_mesh.points, changed)


def test_rapid_calibration_edits_keep_latest_value(monkeypatch, qt_application):
    from tests.test_standard_density_thickness_pair import StandardDensityThicknessPairTest
    case = StandardDensityThicknessPairTest()
    case.setUp()
    app = case.host.app
    calibration = FamilyCalibration(np.array([1., 99.]), np.array([.01, .99]))
    monkeypatch.setattr("ui_components.mode_page_fields_mixin.build_calibration", delayed(calibration, qt_application))

    def start():
        app.inputs["Normal_dens"].setText("20")
        case.host._recompute_density_thickness_pair("Normal", "density")
        app.inputs["Normal_dens"].setText("80")
        case.host._recompute_density_thickness_pair("Normal", "density")

    responsive(app, start, "rapid calibration edits")
    assert app.inputs["Normal_field_thickness"].text() == "1.6"
    assert not app.inputs["Normal_field_thickness"].property("calculating")


def test_calibration_cancellation_does_not_populate_cache():
    from services.task_cancellation import TaskCancelledError
    from services.wall_parameter_solver import run_calibration_task
    with pytest.raises(TaskCancelledError):
        run_calibration_task(lambda: pytest.fail("Cancelled work must not start"), lambda: True)


def test_studio_standalone_cache_load(monkeypatch, qt_application):
    app = TaskHost()
    value = SimpleNamespace(cache={"region": 1}, signature="signature")
    app.region_model_cache_loader = SimpleNamespace(load=delayed(Result.ok(value), qt_application))
    host = SimpleNamespace(app=app, _region_studio_clear_region_model_cache=Mock())
    responsive(app, lambda: RegionStudioGenerationMixin._region_studio_load_region_model_cache(host), "standalone region cache")
    assert app.region_studio_region_model_cache == value.cache


def test_topology_mesh_preparation_progress(monkeypatch, qt_application):
    app = TaskHost()
    mesh = pv.ImageData(dimensions=(3, 3, 3)).cast_to_unstructured_grid()
    domain = SimpleNamespace(mesh=mesh)
    committed, progress = [], []
    page = SimpleNamespace(settings=lambda: object(), progress=Mock(), reveal_section=Mock(), sync_actions=Mock())
    host = SimpleNamespace(app=app, page=page, source=pv.Cube(), busy=False, editing=False,
                           _mesh_completed=gui_callback(qt_application, committed.append),
                           _progress=gui_callback(qt_application, lambda *args: progress.append(args)))

    def prepare(source, settings, *, progress, cancelled):
        assert QThread.currentThread() != qt_application.thread()
        progress(20, "Preparing...", None)
        sleep(.3)
        assert not cancelled()
        return Result.ok(domain)

    monkeypatch.setattr("ui_components.topology_workspace.prepare_topology_mesh", prepare)
    responsive(app, lambda: TopologyWorkspace.preview_mesh(host), "topology solver mesh + surface")
    assert committed[0][0].value is domain
    assert committed[0][1].n_cells > 0
    assert progress[0][:2] == (20, "Preparing...")
    assert not host._preparing


def make_history_host(path, app):
    host = HistoryHost()
    serializer = PyVistaTextureHistoryMeshSerializer()
    repository = DiskTextureHistoryRepository(path, serializer, lambda: uuid4().hex)
    host.texture_history = TextureGeometryHistory(repository, Mock(), 20, 10000000)
    host.texture_operation_tree = TextureOperationTree(lambda: uuid4().hex, 20)
    host.selection_controller = SimpleNamespace(selected_face_indices={1}, set_mesh=gui_callback(app), update_selection_visual=Mock())
    return host


def test_rapid_history_moves_preserve_order(qt_application, tmp_path):
    host = make_history_host(tmp_path, qt_application)
    host.current_mesh = pv.Cube().triangulate()
    initial = host.current_mesh.points.copy()
    for _ in range(3):
        responsive(host, lambda: host._record_texture_history(host.current_mesh, {1}), "record ordered state")
        host.current_mesh.points += 1
    final = host.current_mesh.points.copy()
    responsive(host, lambda: [host.undo_texture_geometry() for _ in range(3)], "three queued undo requests")
    assert np.allclose(host.current_mesh.points, initial)
    responsive(host, lambda: [host.redo_texture_geometry() for _ in range(3)], "three queued redo requests")
    assert np.allclose(host.current_mesh.points, final)
    assert host.texture_operation_tree.cursor == 2


def test_history_reset_rejects_inflight_restore(qt_application, tmp_path, monkeypatch):
    host = make_history_host(tmp_path, qt_application)
    host.current_mesh = pv.Cube().triangulate()
    responsive(host, lambda: host._record_texture_history(host.current_mesh, {1}), "initial record")
    host.current_mesh.points += 1
    undo = host.texture_history.undo

    def slow_undo(*args):
        sleep(.3)
        return undo(*args)

    monkeypatch.setattr(host.texture_history, "undo", slow_undo)
    replacement = pv.Sphere(theta_resolution=8, phi_resolution=8)

    def start():
        host.undo_texture_geometry()
        host._reset_texture_history()
        host.current_mesh = replacement

    responsive(host, start, "reset during history restore")
    assert host.current_mesh is replacement
    assert not host.texture_history.can_undo()
    assert not host.texture_history.can_redo()
    assert host.texture_operation_tree.nodes == ()
    assert not list(tmp_path.iterdir())


def test_history_failure_preserves_mesh_and_tree(qt_application, tmp_path, monkeypatch):
    host = make_history_host(tmp_path, qt_application)
    host.current_mesh = pv.Cube().triangulate()
    responsive(host, lambda: host._record_texture_history(host.current_mesh, {1}), "initial record")
    host.current_mesh.points += 1
    current = host.current_mesh
    cursor = host.texture_operation_tree.cursor
    monkeypatch.setattr(host.texture_history._repository, "load", lambda _: Result.fail("read failed"))
    responsive(host, host.undo_texture_geometry, "history read error")
    assert host.current_mesh is current
    assert host.texture_operation_tree.cursor == cursor
    assert host.texture_history.can_undo()
    assert "read failed" in host.status.text()


def test_designer_reject_drops_result(monkeypatch, qt_application):
    from ui_components.region_designer_dialog import RegionDesignerDialog
    dialog = RegionDesignerDialog(None)
    dialog._sync_project_from_table = Mock()
    dialog._render_model = Mock()
    monkeypatch.setattr("services.region_project_generation.generate_region_project", delayed(object(), qt_application))

    def start():
        dialog.generate(True)
        dialog.reject()

    responsive(dialog, start, "designer reject during generation")
    dialog._render_model.assert_not_called()
    assert dialog.current_model is None
