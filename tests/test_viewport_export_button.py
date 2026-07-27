from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_viewport_export_button_uses_camera_icon_without_text_label() -> None:
    """Keep viewport export visually distinct from mesh export actions."""
    source = (ROOT / "ui_components" / "main_window_layout.py").read_text(encoding="utf-8")
    assert 'QPushButton(self.preview_container)' in source
    assert 'image_asset_path("camera_export.svg")' in source
    assert "CAMERA_VIEW_ACTION_ICON_SIZE" in source
    navigation = (ROOT / "ui_components" / "navigation.py").read_text(encoding="utf-8")
    assert "self.app.export_btn" in navigation
    assert "self.app.visual_mesh_overlay_button" not in navigation
    assert "self.app.subd_button" not in navigation
    assert "SUB_TAB_ACTION_BUTTON_SIZE" in navigation
    assert "set_button_family(self.export_btn, ButtonFamily.VIEW_TOOL)" in source
    assert "self.export_btn.setToolTip(VIEWPORT_EXPORT_DIALOG_TITLE)" in source
    assert "visual_mesh_overlay_button" not in source
    assert "subd_button" not in source
    assert 'QPushButton("Export", self.preview_container)' not in source
