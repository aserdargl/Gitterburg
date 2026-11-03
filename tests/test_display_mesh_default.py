



def test_generated_models_start_with_display_mesh_disabled() -> None:
    from types import SimpleNamespace
    from unittest.mock import Mock
    from ui_components.main_window_state import MainWindowInitialState, _apply_render_state
    from ui_components.render_mixin import RenderMixin

    host = SimpleNamespace()
    _apply_render_state(host, MainWindowInitialState())
    assert host.surface_mesh_edges_enabled is False
    owner = type("Owner", (RenderMixin,), {"designer_render_enabled": False})()
    prop = Mock()
    actor = Mock()
    actor.GetProperty.return_value = prop
    owner._style_main_mesh_actor(actor)
    prop.EdgeVisibilityOff.assert_called_once_with()
