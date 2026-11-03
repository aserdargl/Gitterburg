from unittest.mock import Mock
from types import SimpleNamespace

from constants import GENERATION_VIEWPORT_UNAVAILABLE_MESSAGE
from ui_components.main_window_generation_mixin import MainWindowGenerationMixin


def test_model_mesh_is_built_before_viewport_guard():
    host = MainWindowGenerationMixin()
    host.current_mesh = None
    host.current_model = SimpleNamespace()
    host.plotter = None
    calls = []
    host._build_pyvista_mesh = lambda model: calls.append(("mesh", model))
    host._set_generation_ui_progress = Mock()
    host._update_gradient_button_state = Mock()
    host._ensure_preview_viewport = lambda: calls.append(
        ("viewport", host.current_model)
    )
    result = host._try_render_current_model("Normal", False)
    assert calls == [("mesh", host.current_model), ("viewport", host.current_model)]
    assert not result.viewport_available
    assert result.error == GENERATION_VIEWPORT_UNAVAILABLE_MESSAGE
