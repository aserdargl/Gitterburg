from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_generated_models_start_with_display_mesh_disabled() -> None:
    """Keep triangle edges off until the user enables the Display Mesh toggle."""
    state_source = (ROOT / "ui_components" / "main_window_state.py").read_text(encoding="utf-8")
    layout_source = (ROOT / "ui_components" / "main_window_layout.py").read_text(encoding="utf-8")
    render_source = (ROOT / "ui_components" / "render_camera_scene_mixin.py").read_text(encoding="utf-8")
    assert "window.surface_mesh_edges_enabled = False" in state_source
    assert 'getattr(self, "surface_mesh_edges_enabled", False)' in layout_source
    assert 'getattr(self, "surface_mesh_edges_enabled", False)' in render_source
