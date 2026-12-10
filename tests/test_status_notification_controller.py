from __future__ import annotations

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QFrame, QPushButton

from ui_components.scrolling_status_label import ScrollingStatusLabel
from ui_components.status_notification_controller import StatusNotificationController
from ui_components.status_notification_model import StatusSeverity
from ui_components.status_notification_constants import STATUS_BUTTON_CHECKED_STYLE, STATUS_FRAME_STYLE, STATUS_BUTTON_STYLES


class StatusNotificationControllerTest(unittest.TestCase):
    """Protect the centralized status severity and unread behavior."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        self.frame = QFrame()
        self.frame.setObjectName("PanelFrame")
        self.label = ScrollingStatusLabel("Ready")
        self.button = QPushButton()
        self.controller = StatusNotificationController(
            self.frame,
            self.label,
            self.button,
        )

    def test_information_uses_one_static_unread_style(self) -> None:
        """Ordinary information must not restart the removed heartbeat animation."""
        self.label.setText("Export completed.")
        first_frame_style = self.frame.styleSheet()
        first_button_style = self.button.styleSheet()
        self.app.processEvents()

        self.assertEqual(STATUS_FRAME_STYLE, first_frame_style)
        self.assertEqual(STATUS_BUTTON_STYLES["information_on"] + STATUS_BUTTON_CHECKED_STYLE, first_button_style)
        self.assertEqual(first_frame_style, self.frame.styleSheet())
        self.assertEqual(first_button_style, self.button.styleSheet())
        self.assertFalse(hasattr(self.controller, "_timer"))
        self.assertIn("[INFORMATION] Export completed.", self.controller.history_text())

    def test_warning_and_error_keep_static_severity_colors(self) -> None:
        """Warnings and errors must remain visible without alternating styles."""
        frame_style = self.frame.styleSheet()
        self.controller.publish("Large Auto Mesh workload.", StatusSeverity.WARNING)
        self.assertIn("#FFE16B", self.button.styleSheet())
        warning_style = self.button.styleSheet()
        self.label.setText("Generation stage 1...")
        self.assertEqual("Large Auto Mesh workload.", self.label.text())
        self.app.processEvents()
        self.assertEqual(warning_style, self.button.styleSheet())
        self.assertEqual(frame_style, self.frame.styleSheet())

        self.label.setText("Export failed: disk is full.")
        self.assertIn("#D75A4A", self.button.styleSheet())
        error_style = self.button.styleSheet()
        self.app.processEvents()
        self.assertEqual(error_style, self.button.styleSheet())
        self.assertEqual(frame_style, self.frame.styleSheet())

    def test_reading_alert_restores_latest_operational_message(self) -> None:
        """Acknowledging an alert reveals status updates retained behind it."""
        self.controller.publish("Large Auto Mesh workload.", StatusSeverity.WARNING)
        self.label.setText("Generating Gyroid...")
        self.controller.mark_read()

        self.assertEqual("Generating Gyroid...", self.label.text())
        self.assertEqual(STATUS_FRAME_STYLE, self.frame.styleSheet())
        self.assertEqual(STATUS_BUTTON_STYLES["normal"] + STATUS_BUTTON_CHECKED_STYLE, self.button.styleSheet())

    def test_opening_saved_messages_clears_static_unread_style(self) -> None:
        """Reading history clears the unread indication."""
        self.label.setText("Project loaded.")
        self.controller.mark_read()

        self.assertIn("#F7F4E8", self.button.styleSheet())
        self.assertFalse(hasattr(self.controller, "_timer"))


if __name__ == "__main__":
    unittest.main()
