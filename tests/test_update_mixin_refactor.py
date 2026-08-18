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

    def test_update_check_prompts_before_download(self) -> None:
        """Ensure update checks ask before installer download."""
        mixin_source = Path("ui_components/update_mixin.py").read_text(encoding="utf-8")
        check_body = mixin_source.split("def _handle_update_check_finished", maxsplit=1)[1]
        check_body = check_body.split("def _prompt_update_download", maxsplit=1)[0]
        prompt_body = mixin_source.split("def _prompt_update_download", maxsplit=1)[1]
        prompt_body = prompt_body.split("def _set_update_alert", maxsplit=1)[0]
        self.assertIn("self._prompt_update_download(update)", check_body)
        self.assertNotIn("self._start_update_download(update)", check_body)
        self.assertIn("show_question_box", prompt_body)
        self.assertIn("self._start_update_download(update)", prompt_body)

    def test_update_prompt_waits_until_download_finishes(self) -> None:
        """Ensure setup launch prompt appears only after installer download."""
        mixin_source = Path("ui_components/update_mixin.py").read_text(encoding="utf-8")
        check_body = mixin_source.split("def _handle_update_check_finished", maxsplit=1)[1]
        check_body = check_body.split("def _prompt_update_download", maxsplit=1)[0]
        download_body = mixin_source.split("def _handle_update_download_finished", maxsplit=1)[1]
        download_body = download_body.split("def _deliver_pending_update_download_result", maxsplit=1)[0]
        launch_body = mixin_source.split("def _prompt_update_setup_launch", maxsplit=1)[1]
        launch_body = launch_body.split("def _handle_update_error", maxsplit=1)[0]
        self.assertNotIn("show_question_box", check_body)
        self.assertNotIn("show_question_box", download_body)
        self.assertIn("show_question_box", launch_body)
        self.assertIn("launch_installer_after_current_process_exits", launch_body)
        self.assertNotIn("subprocess.Popen([installer_path]", mixin_source)

    def test_update_check_dialogs_wait_until_thread_cleanup(self) -> None:
        """Ensure update-check dialogs are not shown inside worker signal handlers."""
        mixin_source = Path("ui_components/update_mixin.py").read_text(encoding="utf-8")
        finished_body = mixin_source.split("def _handle_update_check_finished", maxsplit=1)[1]
        finished_body = finished_body.split("def _deliver_pending_update_check_result", maxsplit=1)[0]
        cleanup_body = mixin_source.split("def _cleanup_update_check_thread", maxsplit=1)[1]
        cleanup_body = cleanup_body.split("def _handle_update_check_failed", maxsplit=1)[0]
        result_body = mixin_source.split("def _handle_update_check_result", maxsplit=1)[1]
        result_body = result_body.split("def _prompt_update_download", maxsplit=1)[0]
        self.assertNotIn("show_info_box", finished_body)
        self.assertNotIn("self._prompt_update_download(update)", finished_body)
        self.assertIn("self._deliver_pending_update_check_result()", cleanup_body)
        self.assertIn("show_info_box", result_body)
        self.assertIn("self._prompt_update_download(update)", result_body)

    def test_update_download_dialogs_wait_until_thread_cleanup(self) -> None:
        """Ensure download dialogs are not shown inside worker signal handlers."""
        mixin_source = Path("ui_components/update_mixin.py").read_text(encoding="utf-8")
        failed_body = mixin_source.split("def _handle_update_download_failed", maxsplit=1)[1]
        failed_body = failed_body.split("def _handle_update_download_finished", maxsplit=1)[0]
        finished_body = mixin_source.split("def _handle_update_download_finished", maxsplit=1)[1]
        finished_body = finished_body.split("def _deliver_pending_update_download_result", maxsplit=1)[0]
        cleanup_body = mixin_source.split("def _cleanup_update_download_thread", maxsplit=1)[1]
        cleanup_body = cleanup_body.split("def _handle_update_download_failed", maxsplit=1)[0]
        self.assertNotIn("show_question_box", failed_body)
        self.assertNotIn("show_question_box", finished_body)
        self.assertIn("self._deliver_pending_update_download_result()", cleanup_body)

    def test_update_check_runs_automatically_after_startup(self) -> None:
        """Ensure startup schedules the shared silent update workflow."""
        main_source = Path("main_ui.py").read_text(encoding="utf-8")
        startup_body = main_source.split("def _finish_startup", maxsplit=1)[1]
        startup_body = startup_body.split("def tr", maxsplit=1)[0]
        expected = "QTimer.singleShot(UPDATE_CHECK_DELAY_MS, self.check_for_updates_silent)"
        self.assertIn(expected, startup_body)
