"""Stable inspector sizing across every mode and legacy state restoration."""
from types import SimpleNamespace

from ui_components.main_window_mode_state_mixin import MainWindowModeStateMixin
from ui_components.left_panel_state_mixin import LeftPanelStateMixin
from ui_components.command_bar_constants import INSPECTOR_DEFAULT_WIDTH


def test_same_width_for_every_mode():
    """Switching modes cannot replace the user selected inspector width."""
    owner = SimpleNamespace(inspector_width=410)
    for mode in ("Normal", "Hybrid", "Texture Studio", "Custom Field"):
        assert MainWindowModeStateMixin._resolve_input_panel_width(owner, mode) == 410


def test_old_rail_widths_are_ignored():
    """Old total workbench widths must never expand the new inspector."""
    owner = SimpleNamespace(_clamp_input_panel_width=lambda width: int(width))
    LeftPanelStateMixin._restore_input_panel_widths(owner, {"input_panel_widths_by_mode": {"Normal": 600}})
    assert owner.inspector_width == INSPECTOR_DEFAULT_WIDTH


def test_invalid_width_uses_inspector_default():
    """An invalid saved width must not prevent startup."""
    owner = SimpleNamespace(_clamp_input_panel_width=lambda width: int(width))
    LeftPanelStateMixin._restore_input_panel_widths(owner, {"inspector_width": "invalid"})
    assert owner.inspector_width == INSPECTOR_DEFAULT_WIDTH
