"""Background scheduling and one compact Settings opt-out control."""

from threading import Thread
from pathlib import Path
import os

from PyQt6.QtCore import QObject, QTimer, pyqtSignal as Signal
from PyQt6.QtWidgets import QCheckBox, QGroupBox, QLabel, QMessageBox, QVBoxLayout

from branding import active_brand
from services.app_data_paths import app_data_dir
from services.usage_tracking import PostHogUsageTransport, UsageTrackingService, usage_tracking_disabled
from services.usage_tracking_constants import (
    USAGE_CHECK_INTERVAL_MS, USAGE_DATABASE_NAME, USAGE_START_DELAY_MS,
)
from services.usage_tracking_store import SharedInstallationIdentity, UsageTrackingStore


def build_usage_service() -> UsageTrackingService:
    """Compose the existing writable app-data path with public ingestion."""
    identity = None
    if os.name == "nt":
        identity = SharedInstallationIdentity(
            Path(os.environ.get("PROGRAMDATA", "C:/ProgramData")) / "Gitterburg" / "anonymous_installation_id"
        )
    return UsageTrackingService(
        UsageTrackingStore(app_data_dir(create=False) / USAGE_DATABASE_NAME, identity), PostHogUsageTransport(),
    )


class UsageTrackingController(QObject):
    """Keep all networking outside the Qt event loop and worker subprocesses."""

    preference_changed = Signal(bool)

    def __init__(self, window, service: UsageTrackingService, app_version: str) -> None:
        super().__init__(window)
        self._window = window
        self._service = service
        self._version = app_version
        self._thread = None
        self._timer = QTimer(self)
        self._timer.setInterval(USAGE_CHECK_INTERVAL_MS)
        self._timer.timeout.connect(self.record_activity)

    def start(self) -> None:
        """Start silently; the saved opt-out is checked before every delivery."""
        self._timer.start()
        self.record_activity()

    def set_enabled(self, enabled: bool) -> bool:
        """Save the choice and synchronize any open Settings control."""
        result = self._service.set_enabled(enabled)
        if not result.is_success:
            QMessageBox.warning(self._window, "Usage statistics", result.error)
            return False
        self.preference_changed.emit(enabled)
        return True

    def record_activity(self) -> None:
        """Schedule bounded background work without delaying startup or shutdown."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._thread = Thread(target=self._service.record_activity, args=(self._version,), daemon=True)
        self._thread.start()


def attach_usage_tracking(window, app_version: str) -> None:
    """Attach telemetry only to the main Gitterburg application."""
    if active_brand().key != "gitterburg" or usage_tracking_disabled():
        return
    controller = UsageTrackingController(window, build_usage_service(), app_version)
    window.usage_tracking_controller = controller
    QTimer.singleShot(USAGE_START_DELAY_MS, controller.start)


def build_usage_settings(parent, window) -> QGroupBox:
    """Build an opt-out control using the existing Settings styling."""
    is_tr = getattr(window, "current_language", "EN") == "TR"
    group = QGroupBox("Kullanim istatistikleri" if is_tr else "Usage statistics", parent)
    group.setObjectName("usageStatistics")
    window.usage_statistics_group = group
    layout = QVBoxLayout(group)
    layout.setContentsMargins(6, 10, 6, 6)
    checkbox = QCheckBox("Anonim kullanim verilerini paylas" if is_tr else "Share anonymous usage statistics", group)
    checkbox.setObjectName("anonymousUsageEnabled")
    checkbox.setToolTip(
        "Random installation ID, app version, usage day and country; no names, files, recordings, city or coordinates."
    )
    service = build_usage_service()
    preference = service.enabled()
    checkbox.setChecked(preference.is_success and preference.value is True)
    checkbox.setEnabled(preference.is_success and not usage_tracking_disabled())
    controller = getattr(window, "usage_tracking_controller", None)

    def persist(enabled):
        success = controller.set_enabled(enabled) if controller else service.set_enabled(enabled).is_success
        if not success:
            checkbox.blockSignals(True)
            checkbox.setChecked(not enabled)
            checkbox.blockSignals(False)
        elif enabled and controller:
            controller.record_activity()

    checkbox.toggled.connect(persist)
    if controller:
        controller.preference_changed.connect(checkbox.setChecked)
    layout.addWidget(checkbox)
    description = QLabel(group)
    description.setObjectName("anonymousUsageDescription")
    description.setWordWrap(True)
    layout.addWidget(description)
    refresh_usage_settings_language(group, is_tr)
    return group


def refresh_usage_settings_language(group, is_tr: bool) -> None:
    """Update an already open Settings group when the language changes."""
    group.setTitle("Kullanim istatistikleri" if is_tr else "Usage statistics")
    group.findChild(QCheckBox, "anonymousUsageEnabled").setText(
        "Anonim kullanim verilerini paylas" if is_tr else "Share anonymous usage statistics"
    )
    group.findChild(QLabel, "anonymousUsageDescription").setText(
        "Rastgele kurulum kimligi, surum, kullanim gunu ve ulke PostHog'da (AB) tutulur. IP adresi, sehir ve koordinatlar kaydedilmez."
        if is_tr else
        "A random installation ID, version, usage day and country are stored in PostHog (EU). IP addresses, city and coordinates are not retained."
    )
