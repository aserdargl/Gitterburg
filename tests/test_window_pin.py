import ctypes
import sys
import unittest
from ctypes import wintypes

import pytest
from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QApplication, QDialog, QDialogButtonBox, QFileDialog, QMainWindow, QMenu, QSplitter, QWidget

from ui_components.window_caption_service import install_window_captions
from ui_components.window_pin import CAPTION_SIZE, WindowPinButton


@pytest.fixture
def caption_app(qt_application, tmp_path, monkeypatch):
    monkeypatch.setenv("GITTERBURG_APP_DATA_DIR", str(tmp_path))
    attr = Qt.ApplicationAttribute.AA_DontUseNativeDialogs
    native_dialogs_were_disabled = qt_application.testAttribute(attr)
    install_window_captions(qt_application)
    service = qt_application._window_caption_service
    try:
        yield qt_application
    finally:
        qt_application.removeEventFilter(service)
        if service.native is not None:
            qt_application.removeNativeEventFilter(service.native)
        qt_application.setAttribute(attr, native_dialogs_were_disabled)
        del qt_application._window_caption_service
        service.deleteLater()


def test_integrated_caption_covers_regular_windows_and_excludes_popups(caption_app):
    window = QMainWindow()
    content = QWidget(window)
    window.setCentralWidget(content)
    window.resize(640, 480)
    window.show()
    dialog = QFileDialog(window, "Select a file")
    dialog.setWindowModality(Qt.WindowModality.WindowModal)
    dialog.show()
    popup = QMenu(window)
    popup.addAction("Choice")
    try:
        bar = window._integrated_caption
        assert bar.geometry().getRect() == (0, 0, window.width(), CAPTION_SIZE)
        assert content.y() >= CAPTION_SIZE
        buttons = [bar.pin, *(bar.actions[action] for action in ("minimize", "maximize", "close"))]
        assert [button.x() for button in buttons] == list(range(window.width() - 100, window.width(), 25))
        assert all(button.isVisible() for button in buttons)
        assert dialog.window_pin_button.isVisible()
        assert dialog.windowModality() == Qt.WindowModality.WindowModal
        dialog._integrated_caption.actions["close"].click()
        assert not dialog.isVisible()
        popup.show()
        assert not hasattr(popup, "_integrated_caption")
    finally:
        popup.close()
        dialog.close()
        window.close()


@pytest.mark.parametrize("picker", [
    QFileDialog.getOpenFileName,
    QFileDialog.getOpenFileNames,
    QFileDialog.getSaveFileName,
    QFileDialog.getExistingDirectory,
])
def test_file_pickers_use_the_full_width(caption_app, tmp_path, picker):
    observed = []

    def inspect_picker():
        dialog = caption_app.activeModalWidget()
        if not isinstance(dialog, QFileDialog):
            return
        try:
            sidebar = dialog.findChild(QWidget, "sidebar")
            splitter = dialog.findChild(QSplitter, "splitter")
            buttons = dialog.findChild(QDialogButtonBox)
            roles = [buttons.buttonRole(button) for button in buttons.buttons() if button.property("primary")]
            observed.append((sidebar.isHidden(), splitter.sizes(), splitter.contentsRect().width(), roles))
        finally:
            dialog.reject()

    QTimer.singleShot(0, inspect_picker)
    picker(None, "Choose a path", str(tmp_path))

    [(sidebar_hidden, sizes, width, roles)] = observed
    assert sidebar_hidden
    assert sizes == [0, width]
    assert roles == [QDialogButtonBox.ButtonRole.AcceptRole]


def test_native_toggle_keeps_handle_geometry_and_other_windows(caption_app):
    if sys.platform != "win32" or caption_app.platformName() != "windows":
        pytest.skip("Requires native Windows windows")
    user32 = ctypes.WinDLL("user32")
    user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.GetWindowLongW.restype = wintypes.LONG
    user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
    user32.GetWindow.restype = wintypes.HWND

    def style(window, index):
        return user32.GetWindowLongW(int(window.winId()), index)

    window = QMainWindow()
    dialog = QDialog(window)
    dialog.setWindowTitle("Owned")
    window.resize(640, 480)
    window.show()
    dialog.show()
    caption_app.processEvents()
    try:
        assert not style(window, -16) & 0x00400000
        dialog_handle = int(dialog.winId())
        assert user32.GetWindow(dialog_handle, 4) == int(window.winId())
        for target, other in ((dialog, window), (window, dialog)):
            button = target.window_pin_button
            handle, geometry = int(target.winId()), target.geometry()
            for enabled in (True, False):
                button.click()
                caption_app.processEvents()
                assert button.isChecked() == enabled
                assert bool(style(target, -20) & 8) == enabled
                assert not other.window_pin_button.isChecked()
                if target is dialog:
                    assert not style(other, -20) & 8
                    assert user32.GetWindow(dialog_handle, 4) == (None if enabled else int(window.winId()))
                assert int(target.winId()) == handle
                assert target.geometry() == geometry
                assert button.isVisible()
        dialog.close()
        window._integrated_caption.actions["minimize"].click()
        assert window.isMinimized()
        assert not window.window_pin_button.isVisible()
        window.showNormal()
        assert window.window_pin_button.isVisible()
    finally:
        dialog.close()
        window.close()


@pytest.mark.parametrize("window_type", [QMainWindow, QFileDialog])
def test_integrated_caption_reopens_maximized_and_restores_normal_bounds(caption_app, window_type):
    window = window_type()
    window.resize(640, 480)
    window.show()
    window.move(85, 90)
    caption_app.processEvents()
    bounds = window.geometry()
    bar = window._integrated_caption
    bar.actions["maximize"].click()
    caption_app.processEvents()
    assert window.isMaximized() and not window.isFullScreen()
    assert window.screen().availableGeometry().contains(window.geometry())
    bar.actions["minimize"].click()
    window.close()
    reopened = window_type()
    reopened.show()
    caption_app.processEvents()
    try:
        assert reopened.isMaximized() and not reopened.isMinimized()
        reopened._integrated_caption.actions["maximize"].click()
        caption_app.processEvents()
        assert reopened.geometry() == bounds
    finally:
        reopened.close()


class WindowPinTests(unittest.TestCase):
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
