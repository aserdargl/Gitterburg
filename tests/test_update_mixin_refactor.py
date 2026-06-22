from __future__ import annotations

from pathlib import Path
import unittest


class UpdateMixinRefactorTest(unittest.TestCase):
    """Regression tests for the update flow extraction from the main UI."""

    def test_update_workflow_is_moved_to_mixin(self) -> None:
        """Ensure update logic is no longer duplicated in main_ui.py."""
        main_source = Path("main_ui.py").read_text(encoding="utf-8")
        mixin_source = Path("ui_components/update_mixin.py").read_text(encoding="utf-8")
        for marker in (
            "def check_for_updates_silent",
            "def _start_update_check",
            "def _handle_update_check_finished",
            "def _settings_update_button_style",
            "def _apply_update_alert_styles",
            "def _start_update_download",
            "def _handle_update_download_finished",
            "def _normalize_error_message",
        ):
            self.assertIn(marker, mixin_source)
            self.assertNotIn(marker, main_source)
        self.assertIn("class UpdateMixin", mixin_source)
