"""Bounded preview requests, cancellation, and worker delivery behavior."""

from unittest.mock import Mock

import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication, QWidget

from source_behavior_fixtures import clean_widgets as _clean_widgets

clean_widgets = _clean_widgets
from services.generation_lifecycle import GenerationLifecycle
from services.generation_request import GenerationRequest
from ui_components.main_window_generation_mixin import MainWindowGenerationMixin


def _request(identifier=1):
    return GenerationRequest(identifier, "Normal", {}, True, 9, 60_000, "balanced", str(identifier))


def test_live_preview_uses_lightweight_budgets():
    from ui_components.main_window_state import MainWindowInitialState
    from ui_components.main_window_state_constants import DEFAULT_CAD_LIVE_PREVIEW_MESH_POINTS

    state = MainWindowInitialState()
    assert state.preview_point_budget == 120_000
    assert state.live_preview_point_budget == 60_000
    assert state.cad_live_preview_point_budget == 120_000
    assert state.cad_live_preview_mesh_points == DEFAULT_CAD_LIVE_PREVIEW_MESH_POINTS
    host = MainWindowGenerationMixin()
    host.preview_point_budget = state.preview_point_budget
    host.live_preview_point_budget = state.live_preview_point_budget
    for light, expected in ((False, 120_000), (True, 60_000)):
        host._live_preview_lightweight_active = light
        assert host._point_budget_for_run(True) == expected
        assert host._point_budget_for_run(False) is None


def test_active_preview_is_replaced_instead_of_queued():
    host = MainWindowGenerationMixin()
    host.generation_lifecycle = GenerationLifecycle()
    host.status = Mock()
    host.mode_titles = {"Normal": "Normal"}
    thread, worker = Mock(), Mock()
    host.generation_lifecycle.start(_request(), thread, worker)
    replacement = _request(2)
    assert host._replace_active_preview_request(replacement)
    assert host.generation_lifecycle.pending_request is replacement
    worker.cancel.assert_called_once()
    thread.requestInterruption.assert_called_once()
    thread.quit.assert_called_once()
    thread.wait.assert_not_called()
    thread.terminate.assert_not_called()
    host.generation_lifecycle.active_request = GenerationRequest(3, "Normal", {}, False, 9, None, "balanced", "3")
    assert not host._replace_active_preview_request(_request(4))


def test_mode_off_preserves_complete_model_delivery(qt_application):
    from services.generation_worker import ModelGenerationWorker
    from services.result import Result

    expected = object()
    generator = Mock()
    generator.generate.return_value = Result.ok(expected)
    worker = ModelGenerationWorker(_request(), generator, Mock())
    results = []
    worker.finished.connect(lambda *args: results.append(args[-1]))
    try:
        assert hasattr(worker, "mesh_chunk_ready")
        worker.run()
        assert results == [expected]
        assert generator.generate.call_args.args[-1] is None
    finally:
        worker.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_live_preview_toggle_keys_are_centralized():
    from ui_components.live_preview_policy import LivePreviewPolicy

    host = MainWindowGenerationMixin()
    host.live_preview_policy = LivePreviewPolicy()
    host.live_input_validation_controller = Mock()
    toggle, editor = Mock(), object()
    toggle.isChecked.return_value = True
    assert host.live_preview_policy.toggle_key("Custom Field") == "cf_live_preview"
    host.inputs = {"cf_live_preview": toggle}
    host._track_live_preview_input("Custom Field", editor)
    host.live_input_validation_controller.track.assert_called_once_with("Custom Field", editor)
    host.inputs.clear()
    host._track_live_preview_input("Custom Field", editor)
    host.live_input_validation_controller.clear.assert_called_once_with("Custom Field")


@pytest.mark.parametrize("preview", [True, False])
def test_region_preview_does_not_clear_scene_before_worker(clean_widgets, monkeypatch, preview):
    from services.region_project_domain import RegionProject, RegionRecipe
    from ui_components import region_studio_generation_mixin as module

    host = module.RegionStudioGenerationMixin()
    host.app = QWidget()
    host.app.region_studio_project = RegionProject(regions=[RegionRecipe("R1", "part.stl")])
    host.app.status = Mock()
    host._region_studio_process_running = lambda: False
    host._region_studio_sync_project = Mock()
    host._region_studio_clear_view_before_generate = Mock()
    process = Mock()
    monkeypatch.setattr(module, "QProcess", lambda parent: process)
    try:
        host._region_studio_generate_async(preview)
        assert host._region_studio_clear_view_before_generate.call_count == int(not preview)
        process.start.assert_called_once()
        assert host.app._region_generation_preview == preview
    finally:
        timer = getattr(host.app, "_region_generation_watchdog", None)
        if timer is not None:
            timer.stop()
        directory = getattr(host.app, "_region_generation_temp_dir", None)
        if directory is not None:
            directory.cleanup()
        QApplication.restoreOverrideCursor()
