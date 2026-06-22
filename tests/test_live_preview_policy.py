from __future__ import annotations

import unittest

from ui_components.live_preview_policy import (
    LivePreviewPolicy,
    LivePreviewScheduleInput,
)


def build_input(**overrides) -> LivePreviewScheduleInput:
    """Build live preview policy input for focused tests."""
    defaults = dict(
        mode="Normal",
        current_mode="Normal",
        live_preview_enabled=True,
        sender_is_toggle=False,
        visual_preview_active=False,
        current_model_exists=True,
    )
    defaults.update(overrides)
    return LivePreviewScheduleInput(**defaults)


class LivePreviewPolicyTest(unittest.TestCase):
    """Regression tests for centralized live preview scheduling decisions."""

    def test_toggle_key_handles_custom_field(self) -> None:
        """Custom Field must keep the legacy compact live-preview key."""
        policy = LivePreviewPolicy()
        self.assertEqual("cf_live_preview", policy.toggle_key("Custom Field"))
        self.assertEqual("Normal_live_preview", policy.toggle_key("Normal"))

    def test_disabled_preview_clears_reset_and_restores_hint(self) -> None:
        """Disabled preview must clear pending reset and restore hint if needed."""
        decision = LivePreviewPolicy().schedule(
            build_input(
                live_preview_enabled=False,
                visual_preview_active=True,
                current_model_exists=False,
            )
        )
        self.assertTrue(decision.should_discard_reset)
        self.assertTrue(decision.should_hide_visual_preview)
        self.assertTrue(decision.should_show_preview_hint)

    def test_enabled_inactive_mode_does_nothing(self) -> None:
        """Enabled preview must not schedule when another mode is active."""
        decision = LivePreviewPolicy().schedule(
            build_input(current_mode="Gyroid", mode="Voronoi")
        )
        self.assertFalse(decision.should_start_timer)
        self.assertIsNone(decision.next_live_preview_mode)

    def test_enabled_current_mode_starts_timer(self) -> None:
        """Enabled preview must schedule the current mode."""
        decision = LivePreviewPolicy().schedule(
            build_input(sender_is_toggle=True)
        )
        self.assertTrue(decision.should_mark_reset_pending)
        self.assertEqual("Normal", decision.next_live_preview_mode)
        self.assertTrue(decision.should_start_timer)


if __name__ == "__main__":
    unittest.main()
