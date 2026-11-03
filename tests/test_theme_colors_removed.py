from source_behavior_fixtures import behavior_window as behavior_window
"""Fixed palette settings and persisted appearance contract."""
from PySide6.QtWidgets import QGroupBox

def test_settings_dialog_does_not_build_theme_colors_group(window):
    window._build_theme_dialog()
    assert "Theme Colors" not in [group.title() for group in window.theme_dialog.findChildren(QGroupBox)]
    for name in ("_set_theme_color", "_reset_theme_color", "_add_theme_color_row"):
        assert not hasattr(window, name)

def test_project_state_no_longer_persists_or_loads_theme_colors(window):
    state = window.collect_project_state()
    assert "theme_colors" not in state.get("appearance", {})

def test_runtime_theme_uses_fixed_internal_palette_name(window):
    assert window.ui_theme == window._default_ui_theme()
    assert not hasattr(window, "theme_colors")
