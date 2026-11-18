"""Update prompts wait for cleanup and explicit user choices."""
import ast
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from PyQt6.QtWidgets import QMessageBox
from services.result import Result
from services.update_info import UpdateInfo
from ui_components.update_mixin import UpdateMixin

@pytest.fixture
def host():
    instance = UpdateMixin()
    instance.brand = SimpleNamespace(display_name="Gitterburg")
    instance._app_version = "1.0"
    instance.status = Mock()
    instance._pending_update_check_error = None
    instance._pending_update_check_result = None
    instance._update_check_show_no_update = True
    instance._pending_update_download_error = None
    instance._pending_update_download_path = None
    instance._update_download_show_errors = True
    instance._set_update_alert = Mock()
    instance._handle_update_error = Mock()
    instance._update_check_thread = Mock()
    instance._update_download_thread = Mock()
    return instance

@pytest.fixture
def update():
    return UpdateInfo("2.0", "v2.0", "", "https://example.test/setup.exe", "setup.exe")

def test_update_workflow_is_moved_to_mixin():
    main = ast.parse(Path("main_ui.py").read_text(encoding="utf-8"))
    owner = next(node for node in main.body if isinstance(node, ast.ClassDef) and node.name == "GitterburgApp")
    local = {node.name for node in owner.body if isinstance(node, ast.FunctionDef)}
    for name in ("check_for_updates_silent", "_start_update_check", "_handle_update_check_finished", "_settings_update_button_style", "_apply_update_alert_styles", "_start_update_download", "_handle_update_download_finished", "_normalize_error_message"):
        assert callable(getattr(UpdateMixin, name))
        assert name not in local

@pytest.mark.parametrize("answer", [QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No])
def test_update_check_prompts_before_download(host, update, monkeypatch, answer):
    question = Mock(return_value=answer)
    monkeypatch.setattr("ui_components.update_mixin.show_question_box", question)
    host._start_update_download = Mock()
    host._handle_update_check_result(update)
    question.assert_called_once()
    assert host._start_update_download.call_count == (1 if answer == QMessageBox.StandardButton.Yes else 0)
    if answer == QMessageBox.StandardButton.Yes:
        host._start_update_download.assert_called_once_with(update)


def test_update_check_dialogs_wait_until_thread_cleanup(host, update):
    host._prompt_update_download = Mock()
    thread = host._update_check_thread
    host._handle_update_check_finished(update)
    host._prompt_update_download.assert_not_called()
    host._cleanup_update_check_thread()
    thread.deleteLater.assert_called_once_with()
    assert host._update_check_thread is None and host._update_check_worker is None
    host._prompt_update_download.assert_called_once_with(update)

@pytest.mark.parametrize("success", [False, True])
def test_update_download_dialogs_wait_until_thread_cleanup(host, success):
    host._prompt_update_setup_launch = Mock()
    thread = host._update_download_thread
    if success:
        host._handle_update_download_finished("setup.exe")
    else:
        host._handle_update_download_failed("offline")
    host._prompt_update_setup_launch.assert_not_called()
    host._handle_update_error.assert_not_called()
    host._cleanup_update_download_thread()
    thread.deleteLater.assert_called_once_with()
    assert host._update_download_thread is None and host._update_download_worker is None
    if success:
        host._prompt_update_setup_launch.assert_called_once_with("setup.exe")
    else:
        host._handle_update_error.assert_called_once()

@pytest.mark.parametrize("answer", [QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No])
def test_update_prompt_waits_until_download_finishes(host, monkeypatch, answer):
    monkeypatch.setattr("ui_components.update_mixin.show_question_box", Mock(return_value=answer))
    launch = Mock(return_value=Result.fail("synthetic launch failure"))
    monkeypatch.setattr("ui_components.update_mixin.launch_installer_after_current_process_exits", launch)
    host._prompt_update_setup_launch("setup.exe")
    assert launch.call_count == (1 if answer == QMessageBox.StandardButton.Yes else 0)
    if answer == QMessageBox.StandardButton.Yes:
        launch.assert_called_once_with("setup.exe")
        host._handle_update_error.assert_called_once()


def test_update_check_runs_automatically_after_startup(monkeypatch):
    from main_ui import GitterburgApp
    from ui_components.main_window_startup_constants import UPDATE_CHECK_DELAY_MS
    startup = SimpleNamespace(current_main_tab="lattice", check_for_updates_silent=Mock())
    for name in ("_refresh_sound_button", "switch_main_tab", "apply_language", "_refresh_action_button_styles", "_refresh_input_button_styles", "_refresh_input_text_styles", "_apply_global_form_control_style", "_normalize_button_layout", "_restore_left_panel_state"):
        setattr(startup, name, Mock())
    queued = Mock()
    monkeypatch.setattr("main_ui.QTimer.singleShot", queued)
    GitterburgApp._finish_startup(startup)
    queued.assert_called_once_with(UPDATE_CHECK_DELAY_MS, startup.check_for_updates_silent)
    startup.check_for_updates_silent.assert_not_called()
    queued.call_args.args[1]()
    startup.check_for_updates_silent.assert_called_once_with()
