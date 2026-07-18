from __future__ import annotations

from pathlib import Path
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
        """Main window mixin must not own scalar overlay button strings."""
        source = Path("ui_components/main_window_generation_mixin.py").read_text(encoding="utf-8")
        render_source = Path("ui_components/render_camera_scene_mixin.py").read_text(encoding="utf-8")
        self.assertIn("self.scalar_overlay_policy.button_state", source)
        self.assertIn("self.scalar_overlay_policy.mode_state", source)
        self.assertNotIn("No scalar field is available for this model.", source)
        self.assertNotIn("No scalar field is available for this model.", render_source)


if __name__ == "__main__":
    unittest.main()
