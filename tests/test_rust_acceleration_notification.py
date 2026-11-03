from __future__ import annotations

from pathlib import Path

from core.acceleration_warning_state import set_rust_acceleration_warning
from ui_components.main_window_generation_mixin import MainWindowGenerationMixin
from ui_components.status_notification_model import StatusSeverity


ROOT = Path(__file__).resolve().parents[1]
GENERATION_MIXIN_PATH = ROOT / "ui_components" / "main_window_generation_mixin.py"


class _NotificationProbe(MainWindowGenerationMixin):
    def __init__(self) -> None:
        self.notifications: list[tuple[str, StatusSeverity]] = []

    def publish_status_notification(
        self,
        message: str,
        severity: StatusSeverity = StatusSeverity.INFORMATION,
    ) -> None:
        self.notifications.append((message, severity))


def test_rust_failure_is_retained_as_error_without_modal_dialog(monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    def unexpected(*args, **kwargs):
        raise AssertionError("Rust fallback must publish status without a modal dialog")

    monkeypatch.setattr(QMessageBox, "exec", unexpected)
    probe = _NotificationProbe()
    set_rust_acceleration_warning("module unavailable")
    probe._show_rust_acceleration_warning()
    assert probe.notifications == [("Rust Acceleration error: module unavailable", StatusSeverity.ERROR)]

