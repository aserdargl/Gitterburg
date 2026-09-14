from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_top_toolbar_cannot_restore_duplicate_model_or_view_actions() -> None:
    """Keep model and camera commands in their existing contextual controls."""
    toolbar = (ROOT / "ui_components" / "workbench_toolbar.py").read_text(encoding="utf-8")
    assert "_add_model_actions" not in toolbar
    assert "_add_view_actions" not in toolbar
    assert "_output_command" not in toolbar


def test_contextual_model_and_camera_controls_remain_available() -> None:
    """Removing top duplicates must preserve the shared lower and right controls."""
    sticky = (ROOT / "ui_components" / "sticky_actions_bar.py").read_text(encoding="utf-8")
    layout = (ROOT / "ui_components" / "main_window_layout.py").read_text(encoding="utf-8")
    assert "owner.sticky_preview_btn" in sticky
    assert "owner.sticky_output_btn" in sticky
    assert "CAMERA_VIEW_BUTTON_NAMES" in layout


def test_about_remains_visible_immediately_before_settings() -> None:
    """About must stay on the toolbar directly before Settings."""
    toolbar = (ROOT / "ui_components" / "workbench_toolbar.py").read_text(encoding="utf-8")
    assert 'self.app.btn_about = self._command("About", self.app.show_about)' in toolbar
    about_position = toolbar.index("layout.addWidget(self.app.btn_about)")
    settings_position = toolbar.index("layout.addWidget(self.app.btn_settings)")
    assert about_position < settings_position
