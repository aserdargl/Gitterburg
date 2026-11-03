from __future__ import annotations

import unittest

from ui_components.scalar_overlay_policy import (
    ScalarOverlayButtonInput,
    ScalarOverlayModeInput,
    ScalarOverlayPolicy,
)
from ui_components.scalar_overlay_policy_constants import (
    SCALAR_OVERLAY_GRADIENT_UNAVAILABLE_KEY,
    SCALAR_OVERLAY_MODE_CSA,
    SCALAR_OVERLAY_MODE_FIELD,
    SCALAR_OVERLAY_MODE_GRADIENT,
    SCALAR_OVERLAY_NO_FIELD_TOOLTIP,
)


def button_input(**overrides) -> ScalarOverlayButtonInput:
    """Build scalar overlay button input for focused tests."""
    defaults = dict(
        current_model_exists=True,
        visual_preview_active=False,
        gradient_data_available=True,
        csa_data_available=True,
        field_data_available=True,
        gradient_enabled=False,
        csa_enabled=False,
        field_view_enabled=False,
    )
    defaults.update(overrides)
    return ScalarOverlayButtonInput(**defaults)


class ScalarOverlayPolicyTest(unittest.TestCase):
    """Regression tests for centralized scalar overlay decisions."""

    def test_gradient_wins_when_both_overlays_are_enabled(self) -> None:
        """Gradient and Field must not remain checked at the same time."""
        decision = ScalarOverlayPolicy().button_state(
            button_input(gradient_enabled=True, field_view_enabled=True)
        )
        self.assertTrue(decision.gradient_enabled)
        self.assertFalse(decision.csa_enabled)
        self.assertFalse(decision.field_view_enabled)

    def test_csa_wins_over_field_when_enabled_without_gradient(self) -> None:
        """CSA and Field must not remain checked at the same time."""
        decision = ScalarOverlayPolicy().button_state(button_input(csa_enabled=True, field_view_enabled=True))
        self.assertFalse(decision.gradient_enabled)
        self.assertTrue(decision.csa_enabled)
        self.assertFalse(decision.field_view_enabled)

    def test_visual_preview_disables_overlay_buttons(self) -> None:
        """Visual preview mode must disable scalar overlay controls."""
        decision = ScalarOverlayPolicy().button_state(button_input(visual_preview_active=True))
        self.assertFalse(decision.gradient_button.is_enabled)
        self.assertFalse(decision.csa_button.is_enabled)
        self.assertFalse(decision.field_button.is_enabled)
        self.assertEqual(SCALAR_OVERLAY_GRADIENT_UNAVAILABLE_KEY, decision.gradient_button.tooltip)
        self.assertEqual(SCALAR_OVERLAY_NO_FIELD_TOOLTIP, decision.field_button.tooltip)

    def test_unavailable_requested_mode_is_cleared(self) -> None:
        """Requested overlay mode must clear when its data is unavailable."""
        decision = ScalarOverlayPolicy().mode_state(
            ScalarOverlayModeInput(SCALAR_OVERLAY_MODE_GRADIENT, True, False, True, True)
        )
        self.assertFalse(decision.gradient_enabled)
        self.assertFalse(decision.csa_enabled)
        self.assertFalse(decision.field_view_enabled)

    def test_available_field_mode_is_selected(self) -> None:
        """Available Field mode must become the active overlay."""
        decision = ScalarOverlayPolicy().mode_state(
            ScalarOverlayModeInput(SCALAR_OVERLAY_MODE_FIELD, True, True, True, True)
        )
        self.assertFalse(decision.gradient_enabled)
        self.assertFalse(decision.csa_enabled)
        self.assertTrue(decision.field_view_enabled)
        self.assertTrue(decision.should_render)

    def test_available_csa_mode_is_selected_without_falling_back_to_gradient(self) -> None:
        """Available CSA mode must become the active overlay."""
        decision = ScalarOverlayPolicy().mode_state(
            ScalarOverlayModeInput(SCALAR_OVERLAY_MODE_CSA, True, True, True, True)
        )
        self.assertFalse(decision.gradient_enabled)
        self.assertTrue(decision.csa_enabled)
        self.assertFalse(decision.field_view_enabled)

    def test_main_window_delegates_scalar_overlay_decisions(self) -> None:
        from unittest.mock import Mock
        from ui_components.main_window_generation_mixin import MainWindowGenerationMixin
        host = MainWindowGenerationMixin()
        host.scalar_overlay_policy = Mock(wraps=ScalarOverlayPolicy())
        input_value = button_input(gradient_enabled=True, field_view_enabled=True)
        host._scalar_overlay_button_input = lambda: input_value
        host._apply_scalar_button_state = Mock()
        host._update_gradient_button_state()
        host.scalar_overlay_policy.button_state.assert_called_once_with(input_value)
        self.assertTrue(host.gradient_enabled)
        self.assertFalse(host.field_view_enabled)
        mode_value = ScalarOverlayModeInput(SCALAR_OVERLAY_MODE_FIELD, True, True, True, True)
        host._scalar_overlay_mode_input = lambda mode: mode_value
        host._begin_scalar_overlay_performance = Mock()
        host._record_scalar_overlay_step = Mock()
        host._schedule_scalar_overlay_render = Mock()
        host._set_scalar_overlay_mode(SCALAR_OVERLAY_MODE_FIELD)
        host.scalar_overlay_policy.mode_state.assert_called_once_with(mode_value)
        self.assertTrue(host.field_view_enabled)
        self.assertFalse(host.gradient_enabled)
        host._schedule_scalar_overlay_render.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
