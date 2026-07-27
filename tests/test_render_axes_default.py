"""Regression checks for Render Axes startup behavior."""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RENDER_WINDOW_PATH = ROOT / "ui_components" / "main_render_settings_window.py"


def test_render_axes_toggle_starts_off() -> None:
    """Opening Render must not add numbered or orientation axes by default."""
    source = RENDER_WINDOW_PATH.read_text(encoding="utf-8")
    controls = source.split("def _build_ctrl_panel", 1)[1]
    assert 'self._make_toggle_button("Axes", False)' in controls
    assert "self._cb_axes.setChecked(False)" in controls


def test_mesh_refresh_does_not_force_axes_back_on() -> None:
    """Actor refresh must preserve the user's Axes choice."""
    source = RENDER_WINDOW_PATH.read_text(encoding="utf-8")
    sync = source.split("def _sync_mesh_capability_controls", 1)[1].split("def _sync_scalar_state", 1)[0]
    assert "setChecked" not in sync

