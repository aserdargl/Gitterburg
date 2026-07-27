from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_export_notification_has_required_actions_and_timeout() -> None:
    """Export notification must expose file/folder actions and auto-hide quickly."""
    source = (ROOT / "ui_components" / "export_notification.py").read_text(encoding="utf-8")

    assert "EXPORT_NOTIFICATION_TIMEOUT_MS = 3000" in source
    assert '"Open Folder"' in source
    assert '"Open File"' in source
    assert "QDesktopServices.openUrl" in source


def test_main_stl_export_shows_export_notification() -> None:
    """Main mesh export must notify only after its background task finishes."""
    source = (ROOT / "ui_components" / "main_window_geometry_project_mixin.py").read_text(encoding="utf-8")
    constants = (ROOT / "services" / "responsiveness_constants.py").read_text(encoding="utf-8")

    assert "from ui_components.export_notification import show_export_notification" in source
    assert "SURFACE_EXPORT_TASK_ID" in source
    assert 'SURFACE_EXPORT_TASK_ID = "surface-mesh-export"' in constants
    assert "def _handle_surface_mesh_exported" in source
    assert "show_export_notification(self, paths[0])" in source
    assert "def _show_export_notification" in source


def test_region_studio_export_uses_shared_notification_path() -> None:
    """Region Studio export must notify through the async completion path."""
    source = (ROOT / "ui_components" / "region_studio_visual_sync_mixin.py").read_text(encoding="utf-8")

    assert '"region-studio-mesh-export"' in source
    assert "def _handle_region_studio_exported" in source
    assert "self.app._show_export_notification(str(path))" in source

