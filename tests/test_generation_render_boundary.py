from unittest.mock import Mock

import pytest
from services.render_result import RenderResult
from ui_components.main_window_generation_mixin import MainWindowGenerationMixin


@pytest.mark.parametrize("available", [True, False])
def test_render_current_model_uses_viewport_result_boundary(available):
    host = MainWindowGenerationMixin()
    host.status = Mock()
    host._try_render_current_model = Mock(
        return_value=RenderResult.available()
        if available
        else RenderResult.unavailable("viewport failed")
    )
    calls = []
    host._stop_generation_progress_updates = lambda: calls.append("stop")
    host._set_generation_status_text = lambda *args: calls.append(args)
    host._report_error = Mock()
    host._render_current_model("Normal", False)
    assert calls == ["stop", ("Normal", False, available)]
    host._report_error.assert_not_called()
    if not available:
        host.status.setToolTip.assert_called_once_with("viewport failed")


def test_render_failure_does_not_report_generation_error():
    host = MainWindowGenerationMixin()
    host.apply_render_settings = Mock(side_effect=RuntimeError("bad viewport"))
    host._report_error = Mock()
    result = host._apply_current_render_settings(False)
    assert not result.viewport_available
    assert "bad viewport" in result.error
    host._report_error.assert_not_called()


@pytest.mark.parametrize("failed_stage", ["mesh", "viewport", None])
def test_try_render_current_model_short_circuits_failed_preparation(failed_stage):
    host = MainWindowGenerationMixin()
    host.current_mesh = object()
    calls = []

    def prepare(stage):
        calls.append(stage)
        return (
            RenderResult.unavailable(stage)
            if failed_stage == stage
            else RenderResult.available()
        )

    host._prepare_render_mesh_with_progress = lambda: prepare("mesh")
    host._prepare_viewport_with_progress = lambda mode: prepare("viewport")
    host._set_generation_ui_progress = Mock()
    host._apply_current_model_render = lambda *args: prepare("render")
    result = host._try_render_current_model("Normal", False)
    assert calls == (
        ["mesh"]
        if failed_stage == "mesh"
        else ["mesh", "viewport"]
        if failed_stage
        else ["mesh", "viewport", "render"]
    )
    assert result.viewport_available == (failed_stage is None)
