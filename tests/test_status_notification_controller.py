from __future__ import annotations

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QFrame, QPushButton

from ui_components.scrolling_status_label import ScrollingStatusLabel
from ui_components.status_notification_controller import StatusNotificationController
from ui_components.status_notification_model import StatusSeverity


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

    def test_information_is_green_and_only_message_button_blinks(self) -> None:
        """Ordinary information keeps the bar static green."""
        self.label.setText("Export completed.")
        first_frame_style = self.frame.styleSheet()
        first_button_style = self.button.styleSheet()
        self.controller._toggle_blink()

        self.assertIn("#DCEED8", first_frame_style)
        self.assertEqual(first_frame_style, self.frame.styleSheet())
        self.assertNotEqual(first_button_style, self.button.styleSheet())
        self.assertIn("[INFORMATION] Export completed.", self.controller.history_text())

    def test_warning_and_error_blink_only_the_information_button(self) -> None:
        """Warnings and errors must leave the status frame static."""
        frame_style = self.frame.styleSheet()
        self.controller.publish("Large Auto Mesh workload.", StatusSeverity.WARNING)
        self.assertIn("#FFE16B", self.button.styleSheet())
        self.label.setText("Generation stage 1...")
        self.assertEqual("Large Auto Mesh workload.", self.label.text())
        self.controller._toggle_blink()
        self.assertIn("#FFF4BD", self.button.styleSheet())
        self.assertEqual(frame_style, self.frame.styleSheet())

        self.label.setText("Export failed: disk is full.")
        self.assertIn("#D75A4A", self.button.styleSheet())
        self.controller._toggle_blink()
        self.assertIn("#F6B1A8", self.button.styleSheet())
        self.assertEqual(frame_style, self.frame.styleSheet())

    def test_reading_alert_restores_latest_operational_message(self) -> None:
        """Acknowledging an alert reveals status updates retained behind it."""
        self.controller.publish("Large Auto Mesh workload.", StatusSeverity.WARNING)
        self.label.setText("Generating Gyroid...")
        self.controller.mark_read()

        self.assertEqual("Generating Gyroid...", self.label.text())
        self.assertIn("#DCEED8", self.frame.styleSheet())

    def test_opening_saved_messages_stops_information_button_blink(self) -> None:
        """Reading history clears the unread indication."""
        self.label.setText("Project loaded.")
        self.controller.mark_read()

        self.assertIn("#F7F4E8", self.button.styleSheet())
        self.assertFalse(self.controller._timer.isActive())


if __name__ == "__main__":
    unittest.main()
