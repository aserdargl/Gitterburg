"""Regression coverage for advanced brick STL apply diagnostics."""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_worker_and_ui_record_apply_lifecycle(monkeypatch) -> None:
    from types import SimpleNamespace
    from unittest.mock import Mock
    import numpy as np
    import pyvista as pv
    from services.background_task_worker import BackgroundTaskWorker
    from ui_components.main_window_geometry_project_mixin import MainWindowGeometryProjectMixin
    from services.texture.advanced_brick_visual_constants import ADVANCED_BRICK_REGION_ARRAY
    records = []
    def log(message, *args):
        records.append(message % args if args else message)
    monkeypatch.setattr("services.background_task_worker.log_advanced_brick_apply", log)
    monkeypatch.setattr("services.advanced_brick_apply_log.log_advanced_brick_apply", log)
    BackgroundTaskWorker("unrelated", lambda: None).run()
    assert records == []
    BackgroundTaskWorker("advanced-brick-apply", lambda: "baked").run()
    mesh = pv.Plane(i_resolution=1, j_resolution=1).triangulate()
    host = Mock()
    host.inputs = {}
    host.current_mesh = mesh
    host.selection_controller.selected_face_indices = {0}
    host._texture_mesh_from_payload.return_value = mesh.copy()
    host._advanced_brick_definition.return_value = SimpleNamespace(kind="brick")
    monkeypatch.setattr("ui_components.texture_coating_controls.pattern_uses_coating", lambda owner: False)
    MainWindowGeometryProjectMixin.apply_advanced_brick_pattern(host)
    host._start_background_task.assert_called_once()
    regions = np.asarray([0, 1], dtype=np.uint8)
    MainWindowGeometryProjectMixin._commit_advanced_brick_pattern(host, ("payload", regions), mesh, {0}, SimpleNamespace(kind="brick"), None)
    np.testing.assert_array_equal(host.current_mesh.cell_data[ADVANCED_BRICK_REGION_ARRAY], regions)
    MainWindowGeometryProjectMixin._handle_advanced_brick_apply_failed(host, "disk full")
    for fragment in ("worker started", "worker finished", "UI STL apply requested", "UI commit complete", "UI failure reported: disk full"):
        assert any(fragment in entry for entry in records), f"Missing lifecycle diagnostic: {fragment}"


def test_apply_log_path_honors_override_and_checkout_default(monkeypatch, tmp_path) -> None:
    """Diagnostic paths stay anchored unless explicitly redirected."""
    from services.app_data_paths import diagnostic_log_dir

    monkeypatch.setenv("GITTERBURG_LOG_DIR", str(tmp_path))
    assert diagnostic_log_dir() == tmp_path
    monkeypatch.delenv("GITTERBURG_LOG_DIR")
    assert diagnostic_log_dir() == ROOT / "logs"
