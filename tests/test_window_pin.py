import ctypes
import sys
import unittest
from ctypes import wintypes

from PySide6.QtWidgets import QApplication, QMainWindow, QWidget

from ui_components.window_pin import WindowPinButton, install_window_pin


class WindowPinTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_native_toggle_keeps_handle_geometry_and_other_windows(self):
        if sys.platform != "win32" or self.app.platformName() != "windows":
            self.skipTest("Requires native Windows windows")
        user32 = ctypes.WinDLL("user32")
        user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.GetWindowLongW.restype = wintypes.LONG
        pinned = lambda window: bool(user32.GetWindowLongW(int(window.winId()), -20) & 8)
        window, other = QMainWindow(), QWidget()
        install_window_pin(window)
        button = window.window_pin_button
        window.resize(640, 480)
        window.show()
        other.show()
        self.app.processEvents()
        handle, geometry = int(window.winId()), window.geometry()
        try:
            for maximized in (False, True):
                if maximized:
                    window.showMaximized()
                    self.app.processEvents()
                    geometry = window.geometry()
                for enabled in (True, False, True, False):
                    button.click()
                    self.app.processEvents()
                    self.assertEqual(button.isChecked(), enabled)
                    self.assertEqual(pinned(window), enabled)
                    self.assertFalse(pinned(other))
                    self.assertEqual(int(window.winId()), handle)
                    self.assertEqual(window.geometry(), geometry)
                    self.assertEqual(window.isMaximized(), maximized)
                    self.assertTrue(button.isVisible())
                    self.assertLess(button.geometry().bottom(), window.mapToGlobal(window.rect().topLeft()).y())
                    self.assertEqual(pinned(button), enabled)
            window.showMinimized()
            self.app.processEvents()
            self.assertFalse(button.isVisible())
        finally:
            window.close()
            other.close()

    def test_labels_follow_language_and_checked_state(self):
        from unittest.mock import patch
        window = QMainWindow()
        button = WindowPinButton(window)
        with patch("ui_components.window_pin.set_window_pinned", return_value=True):
            self.assertEqual(button.toolTip(), "Always on top")
            button.click()
            self.assertEqual(button.toolTip(), "Unpin window")
            window.current_language = "TR"
            button.refresh_language()
            self.assertEqual(button.toolTip(), "Sabitlemeyi kaldir")
            button.click()
            self.assertEqual(button.toolTip(), "Her zaman ustte tut")
        window.close()

    def test_failed_native_change_rolls_back_button(self):
        from unittest.mock import patch
        window = QMainWindow()
        button = WindowPinButton(window)
        with patch("ui_components.window_pin.set_window_pinned", return_value=False):
            button.click()
        self.assertFalse(button.isChecked())
        window.close()
