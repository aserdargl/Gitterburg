from __future__ import annotations

from PyQt6.QtCore import QThread, QTimer, pyqtSlot as Slot
from PyQt6.QtWidgets import QApplication, QMessageBox

from version_display import display_version

from services.update_installer_launcher import launch_installer_after_current_process_exits
from services.automatic_update_task import request_automatic_update
from services.update_service import UpdateInfo
from ui_components.button_styles import settings_alert_button_style, settings_update_button_style
from ui_components.navigation_styles import main_tab_action_style
from ui_components.message_dialogs import show_info_box, show_question_box, show_warning_box

CHECKING_FOR_UPDATES_MESSAGE = "Checking for updates..."
NO_UPDATE_FOUND_MESSAGE = "No update found."
UPDATE_FAILED_TEMPLATE = "{title} failed:\n{message}"
UPDATE_STATUS_MESSAGE = "Download {title} setup now..."
UPDATE_AVAILABLE_MESSAGE = "Update {version} is available."
SETUP_DOWNLOADED_MESSAGE = "Update setup downloaded: {path}"
SILENT_DOWNLOAD_FAILED_MESSAGE = "Update download failed."
UP_TO_DATE_TEMPLATE = "{brand} {version} is up to date."
DOWNLOAD_SETUP_PROMPT = "{brand} {version} is available.\n\nDownload setup now?"
RUN_SETUP_PROMPT = "{brand} {version} is ready.\n\nClose {brand} and run setup now?"
UPDATE_CHECK_TITLE = "Update Check"
SETUP_DOWNLOAD_TITLE = "Setup Download"
UPDATE_AVAILABLE_TITLE = "Update Available"
SETUP_LAUNCH_TITLE = "Setup Launch"
UNKNOWN_ERROR_MESSAGE = "Unknown error."
INVALID_UPDATE_PAYLOAD_MESSAGE = "Invalid update payload returned by check service."
UPDATE_ALERT_FLASH_MS = 650
UPDATE_RECHECK_INTERVAL_MS = 60 * 60 * 1000


class UpdateMixin:
    """Encapsulates application update UI workflow and threading orchestration."""

    def _init_update_state(self) -> None:
        """Initialize update flow state and alert animation timer."""
        self._update_check_thread = None
        self._update_check_worker = None
        self._update_download_thread = None
        self._update_download_worker = None
        self._last_update_info = None
        self._pending_update_check_result = None
        self._pending_update_check_error = None
        self._pending_update_download_path = None
        self._pending_update_download_error = None
        self._update_check_show_no_update = False
        self._update_download_show_errors = False
        self._update_alert_active = False
        self._settings_header_alert_active = False
        self._update_alert_flash_on = False
        self.update_alert_timer = QTimer(self)
        self.update_alert_timer.setInterval(UPDATE_ALERT_FLASH_MS)
        self.update_alert_timer.timeout.connect(self._toggle_update_alert_flash)
        self.automatic_update_timer = QTimer(self)
        self.automatic_update_timer.setInterval(UPDATE_RECHECK_INTERVAL_MS)
        self.automatic_update_timer.timeout.connect(self.check_for_updates_silent)
        self.automatic_update_timer.start()
        self._automatic_update_requested = None

    @Slot()
    def check_for_updates_silent(self) -> None:
        """Trigger update check without user-facing no-update dialog."""
        self._start_update_check(show_no_update=False)

    @Slot()
    def check_for_updates_manual(self) -> None:
        """Trigger update check and show explicit no-update feedback."""
        self._start_update_check(show_no_update=True)

    def _start_update_check(self, *, show_no_update: bool) -> None:
        """Start the background update-check worker if not already running."""
        if self._update_check_thread is not None:
            if show_no_update:
                self._update_check_show_no_update = True
                self.status.setText(CHECKING_FOR_UPDATES_MESSAGE)
            return
        self._update_check_show_no_update = show_no_update
        self._update_check_thread = QThread(self)
        self._update_check_worker = self.worker_factory.create_update_check_worker(
            self._app_version,
            self._app_update_sequence,
        )
        self._update_check_worker.moveToThread(self._update_check_thread)
        self._update_check_thread.started.connect(self._update_check_worker.run)
        self._update_check_worker.finished.connect(self._handle_update_check_finished)
        self._update_check_worker.failed.connect(self._handle_update_check_failed)
        self._update_check_worker.finished.connect(self._update_check_thread.quit)
        self._update_check_worker.failed.connect(self._update_check_thread.quit)
        self._update_check_worker.finished.connect(self._update_check_worker.deleteLater)
        self._update_check_worker.failed.connect(self._update_check_worker.deleteLater)
        self._update_check_thread.finished.connect(self._cleanup_update_check_thread)
        if show_no_update:
            self.status.setText(CHECKING_FOR_UPDATES_MESSAGE)
        self._update_check_thread.start()

    @Slot()
    def _cleanup_update_check_thread(self) -> None:
        """Release update-check worker and thread objects."""
        if self._update_check_thread is not None:
            self._update_check_thread.deleteLater()
        self._update_check_thread = None
        self._update_check_worker = None
        self._deliver_pending_update_check_result()

    @Slot(str)
    def _handle_update_check_failed(self, reason: str) -> None:
        """Store a failed update check result until thread cleanup."""
        self._pending_update_check_error = reason

    @Slot(object)
    def _handle_update_check_finished(self, update: UpdateInfo | None) -> None:
        """Store update-check success until thread cleanup."""
        if update is not None and not isinstance(update, UpdateInfo):
            self._pending_update_check_error = INVALID_UPDATE_PAYLOAD_MESSAGE
            return
        self._pending_update_check_result = update

    def _deliver_pending_update_check_result(self) -> None:
        """Show update-check feedback after the worker thread has stopped."""
        error = self._pending_update_check_error
        self._pending_update_check_error = None
        if error is not None:
            if self._update_check_show_no_update:
                self._handle_update_error(UPDATE_CHECK_TITLE, error)
            return
        self._handle_update_check_result(self._pending_update_check_result)
        self._pending_update_check_result = None

    def _handle_update_check_result(self, update: UpdateInfo | None) -> None:
        """Apply update-check result and prompt only after thread cleanup."""
        if update is None:
            self._set_update_alert(None)
            if self._update_check_show_no_update:
                message = UP_TO_DATE_TEMPLATE.format(
                    brand=self.brand.display_name,
                    version=display_version(self._app_version),
                )
                show_info_box(self, UPDATE_CHECK_TITLE, message)
                self.status.setText(NO_UPDATE_FOUND_MESSAGE)
            return
        self._last_update_info = update
        self._set_update_alert(update)
        self.status.setText(UPDATE_AVAILABLE_MESSAGE.format(version=display_version(update.version)))
        if self._update_check_show_no_update:
            self._prompt_update_download(update)
        elif self.brand.display_name == "Gitterburg":
            self._request_automatic_update(update)

    def _request_automatic_update(self, update: UpdateInfo) -> None:
        """Wake setup's privileged task once per discovered release."""
        identity = (update.tag_name, update.update_sequence)
        if self._automatic_update_requested == identity:
            return
        result = request_automatic_update()
        if result.is_success:
            self._automatic_update_requested = identity
            self.status.setText("Update will download in the background and install after closing Gitterburg.")

    def _prompt_update_download(self, update: UpdateInfo) -> None:
        """Ask whether the available installer should be downloaded."""
        answer = show_question_box(
            self,
            UPDATE_AVAILABLE_TITLE,
            DOWNLOAD_SETUP_PROMPT.format(
                brand=self.brand.display_name,
                version=display_version(update.version),
            ),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self._start_update_download(update)

    def _set_update_alert(self, update: UpdateInfo | None) -> None:
        """Set alert state and start/stop flash timer."""
        self._last_update_info = update
        self._update_alert_active = update is not None
        theme_dialog_visible = bool(self.theme_dialog is not None and self.theme_dialog.isVisible())
        self._settings_header_alert_active = update is not None and not theme_dialog_visible
        self._update_alert_flash_on = False
        if self._update_alert_active and not self.update_alert_timer.isActive():
            self.update_alert_timer.start()
        if not self._update_alert_active:
            self.update_alert_timer.stop()
        self._apply_update_alert_styles()

    @Slot()
    def _toggle_update_alert_flash(self) -> None:
        """Toggle update alert visual flash state."""
        if not self._update_alert_active:
            self.update_alert_timer.stop()
            self._apply_update_alert_styles()
            return
        self._update_alert_flash_on = not self._update_alert_flash_on
        self._apply_update_alert_styles()

    def _acknowledge_settings_update_alert(self) -> None:
        """Clear settings header update indicator."""
        self._settings_header_alert_active = False
        self._apply_update_alert_styles()

    def _settings_alert_style(self) -> str:
        """Shared alert style used by settings button."""
        return settings_alert_button_style()

    def _settings_update_button_style(self, flash: bool = False, update_available: bool = False) -> str:
        """Shared style used by settings update action button."""
        return settings_update_button_style(flash, update_available)

    def _apply_update_alert_styles(self) -> None:
        """Apply update alert style and button label on current UI widgets."""
        update = getattr(self, "_last_update_info", None)
        update_available = update is not None
        flash = bool(self._update_alert_flash_on)
        if hasattr(self, "btn_settings"):
            if self._settings_header_alert_active and flash:
                self.btn_settings.setStyleSheet(self._settings_alert_style())
            else:
                self.btn_settings.setStyleSheet(main_tab_action_style())
        settings_update_button = getattr(self, "settings_update_button", None)
        if settings_update_button is None:
            return
        try:
            settings_update_button.setStyleSheet(
                self._settings_update_button_style(flash, update_available)
            )
            settings_update_button.setText(
                f"Update {display_version(update.version)}" if update is not None else "Check Updates"
            )
        except RuntimeError:
            self.settings_update_button = None

    def _start_update_download(self, update: UpdateInfo) -> None:
        """Start the installer download in a background worker."""
        if self._update_download_thread is not None:
            return
        self._update_download_show_errors = self._update_check_show_no_update
        self.status.setText(UPDATE_STATUS_MESSAGE.format(title=display_version(update.version)))
        self._update_download_thread = QThread(self)
        self._update_download_worker = self.worker_factory.create_update_download_worker(update)
        self._update_download_worker.moveToThread(self._update_download_thread)
        self._update_download_thread.started.connect(self._update_download_worker.run)
        self._update_download_worker.finished.connect(self._handle_update_download_finished)
        self._update_download_worker.failed.connect(self._handle_update_download_failed)
        self._update_download_worker.finished.connect(self._update_download_thread.quit)
        self._update_download_worker.failed.connect(self._update_download_thread.quit)
        self._update_download_worker.finished.connect(self._update_download_worker.deleteLater)
        self._update_download_worker.failed.connect(self._update_download_worker.deleteLater)
        self._update_download_thread.finished.connect(self._cleanup_update_download_thread)
        self._update_download_thread.start()

    @Slot()
    def _cleanup_update_download_thread(self) -> None:
        """Release installer download worker and thread objects."""
        if self._update_download_thread is not None:
            self._update_download_thread.deleteLater()
        self._update_download_thread = None
        self._update_download_worker = None
        self._deliver_pending_update_download_result()

    @Slot(str)
    def _handle_update_download_failed(self, reason: str) -> None:
        """Store failed installer download until thread cleanup."""
        self._pending_update_download_error = reason

    @Slot(str)
    def _handle_update_download_finished(self, installer_path: str) -> None:
        """Store downloaded installer path until thread cleanup."""
        self._pending_update_download_path = installer_path

    def _deliver_pending_update_download_result(self) -> None:
        """Show download feedback after the worker thread has stopped."""
        error = self._pending_update_download_error
        self._pending_update_download_error = None
        if error is not None:
            self._handle_update_download_error(error)
            return
        path = self._pending_update_download_path
        self._pending_update_download_path = None
        if path is not None:
            self._prompt_update_setup_launch(path)

    def _handle_update_download_error(self, reason: str) -> None:
        """Apply download failure feedback after thread cleanup."""
        if self._update_download_show_errors:
            self._handle_update_error(SETUP_DOWNLOAD_TITLE, reason)
            return
        self.status.setText(SILENT_DOWNLOAD_FAILED_MESSAGE)

    def _prompt_update_setup_launch(self, installer_path: str) -> None:
        """Ask whether the downloaded installer should be launched."""
        self.status.setText(SETUP_DOWNLOADED_MESSAGE.format(path=installer_path))
        update = getattr(self, "_last_update_info", None)
        version = update.version if update is not None else self._app_version
        answer = show_question_box(
            self,
            UPDATE_AVAILABLE_TITLE,
            RUN_SETUP_PROMPT.format(
                brand=self.brand.display_name,
                version=display_version(version),
            ),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if answer == QMessageBox.StandardButton.Yes:
            result = launch_installer_after_current_process_exits(installer_path)
            if not result.is_success:
                self._handle_update_error(SETUP_LAUNCH_TITLE, result.error)
                return
            app = QApplication.instance()
            if app is not None:
                app.quit()

    def _handle_update_error(self, title: str, reason: str) -> None:
        """Display update-related error state in a warning modal."""
        friendly = self._normalize_error_message(reason)
        show_warning_box(self, title, UPDATE_FAILED_TEMPLATE.format(title=title, message=friendly))
        self.status.setText(f"{title.lower()} failed.")

    def _normalize_error_message(self, reason: object) -> str:
        """Normalize raw reason values for user messaging."""
        text = str(reason or "").strip()
        if not text:
            return UNKNOWN_ERROR_MESSAGE
        return "\n".join(line.strip() for line in text.splitlines() if line.strip())[:500]
