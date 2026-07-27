from __future__ import annotations

from PySide6.QtCore import QObject, QTimer
from PySide6.QtWidgets import QFrame, QPushButton

from .scrolling_status_label import ScrollingStatusLabel
from .status_notification_classifier import classify_status_message
from .status_notification_constants import (
    STATUS_BUTTON_STYLES,
    STATUS_FRAME_STYLE,
    STATUS_NOTIFICATION_BLINK_INTERVAL_MS,
    STATUS_NOTIFICATION_HISTORY_LIMIT,
    STATUS_TEXT_STYLES,
)
from .status_notification_model import StatusNotification, StatusSeverity


class StatusNotificationController(QObject):
    """Coordinate status history and semantic unread-button alerts."""

    def __init__(
        self,
        frame: QFrame,
        status: ScrollingStatusLabel,
        message_button: QPushButton,
    ) -> None:
        super().__init__(frame)
        self._frame = frame
        self._status = status
        self._message_button = message_button
        self._initialize_state()
        self._timer = self._create_timer()
        self._status.messageChanged.connect(self._capture_message)
        self._apply_visual_state()

    def _initialize_state(self) -> None:
        self._history: list[StatusNotification] = []
        self._severity = StatusSeverity.INFORMATION
        self._unread = False
        self._blink_on = False
        self._publishing = False
        self._active_alert_message = ""
        self._latest_information = ""

    def publish(self, message: str, severity: StatusSeverity) -> None:
        """Publish and retain a status message with an explicit severity."""
        self._publishing = True
        self._status.setText(message)
        self._publishing = False
        self._record(StatusNotification(str(message), severity))

    def mark_read(self) -> None:
        """Acknowledge alerts and restore the latest operational information."""
        self._unread = False
        self._severity = StatusSeverity.INFORMATION
        self._active_alert_message = ""
        self._timer.stop()
        self._blink_on = False
        if self._latest_information:
            self._set_status_text(self._latest_information)
        self._apply_visual_state()

    def history_text(self) -> str:
        """Return saved messages in readable chronological order."""
        return "\n\n".join(
            f"[{item.severity.value.upper()}] {item.message}"
            for item in self._history
        )

    def _create_timer(self) -> QTimer:
        timer = QTimer(self)
        timer.setInterval(STATUS_NOTIFICATION_BLINK_INTERVAL_MS)
        timer.timeout.connect(self._toggle_blink)
        return timer

    def _capture_message(self, message: str) -> None:
        if self._publishing or not message.strip():
            return
        notification = StatusNotification(message, classify_status_message(message))
        self._record(notification)

    def _record(self, notification: StatusNotification) -> None:
        if self._retain_information_behind_alert(notification):
            return
        self._history.append(notification)
        self._history = self._history[-STATUS_NOTIFICATION_HISTORY_LIMIT:]
        self._severity = notification.severity
        self._remember_message_role(notification)
        self._unread = True
        self._blink_on = True
        self._timer.start()
        self._apply_visual_state()

    def _retain_information_behind_alert(self, notification: StatusNotification) -> bool:
        if notification.severity is not StatusSeverity.INFORMATION:
            return False
        if not self._unread or self._severity is StatusSeverity.INFORMATION:
            return False
        self._latest_information = notification.message
        self._append_history(notification)
        self._set_status_text(self._active_alert_message)
        return True

    def _append_history(self, notification: StatusNotification) -> None:
        self._history.append(notification)
        self._history = self._history[-STATUS_NOTIFICATION_HISTORY_LIMIT:]

    def _remember_message_role(self, notification: StatusNotification) -> None:
        if notification.severity is StatusSeverity.INFORMATION:
            self._latest_information = notification.message
            return
        self._active_alert_message = notification.message

    def _set_status_text(self, message: str) -> None:
        self._publishing = True
        self._status.setText(message)
        self._publishing = False

    def _toggle_blink(self) -> None:
        self._blink_on = not self._blink_on
        self._apply_visual_state()

    def _apply_visual_state(self) -> None:
        self._frame.setStyleSheet(STATUS_FRAME_STYLE)
        self._status.setTextStyleSheet(STATUS_TEXT_STYLES[self._severity.value])
        button_key = self._button_style_key()
        self._message_button.setStyleSheet(STATUS_BUTTON_STYLES[button_key])

    def _button_style_key(self) -> str:
        if not self._unread:
            return "normal"
        phase = "on" if self._blink_on else "dim"
        return f"{self._severity.value}_{phase}"
