import ctypes
import sys
import unittest
from ctypes import wintypes

import pytest
from PySide6.QtCore import QDir, QRect, QStandardPaths, QTimer, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPixmap
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFileDialog, QLineEdit, QMainWindow, QMenu, QPushButton, QSplitter,
    QToolButton, QWidget,
)

from services.file_dialog_history import get_open_file_name, get_save_file_name
from source_behavior_fixtures import behavior_window  # noqa: F401

from ui_components.window_caption_service import install_window_captions
from ui_components.window_icon import square_window_icon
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


def test_workspace_objects_popup_has_no_window_caption(caption_app, window):
    window.workspace_objects_button.click()
    panel = window.workspace_objects_window
    assert panel.isVisible()
    assert panel.windowType() == Qt.WindowType.Popup
    assert not hasattr(panel, "_integrated_caption")
    panel.close()


def test_integrated_caption_covers_regular_windows_and_excludes_popups(caption_app):
    window = QMainWindow()
    content = QWidget(window)
    window.setCentralWidget(content)
    window.setWindowTitle("Caption reference")
    artwork = QPixmap(48, 48)
    artwork.fill(QColor("#2563EB"))
    window.setWindowIcon(QIcon(artwork))
    window.resize(640, 480)
    window.show()
    dialog = QFileDialog(window, "Select a file")
    dialog.setWindowModality(Qt.WindowModality.WindowModal)
    dialog.show()
    popup = QMenu(window)
    popup.addAction("Choice")
    try:
        bar = window._integrated_caption
        assert bar.geometry().getRect() == (0, 0, window.width(), 35)
        assert bar.title_font.family() == "Segoe UI"
        assert bar.title_font.pointSizeF() == 9.5 and bar.title_font.weight() == QFont.Weight.Normal
        assert bar.icon_rect() == QRect(8, 11, 20, 20)
        assert content.y() >= CAPTION_SIZE
        buttons = [bar.pin, *(bar.actions[action] for action in ("minimize", "maximize", "close"))]
        assert [button.x() for button in buttons] == list(range(window.width() - 100, window.width(), 25))
        assert all((button.width(), button.height()) == (25, 35) for button in buttons)
        assert all(button.isVisible() for button in buttons)
        assert dialog._integrated_caption.geometry().getRect() == (0, 0, dialog.width(), 35)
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


@pytest.mark.parametrize("turkish,save", [(False, False), (True, True)])
def test_file_picker_locations_navigate_to_the_desktop(caption_app, tmp_path, monkeypatch, turkish, save):
    desktop = tmp_path / "Redirected Desktop"
    desktop.mkdir()
    monkeypatch.setattr(
        QStandardPaths, "writableLocation",
        lambda location: str(desktop) if location == QStandardPaths.StandardLocation.DesktopLocation else "",
    )
    owner = QWidget()
    owner.current_language = "TR" if turkish else "EN"
    dialog = QFileDialog(owner, "Choose a file", str(tmp_path), "Meshes (*.stl)")
    if save:
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dialog.selectFile("mesh.stl")
    dialog.show()
    try:
        button = dialog.findChild(QToolButton, "filePickerLocations")
        assert button is not None and button.isVisible()
        assert button.text() == ("Konumlar" if turkish else "Locations")
        computer, desktop_action = button.menu().actions()
        assert computer.text() == ("Bilgisayar" if turkish else "Computer")
        assert desktop_action.text() == ("Masa\u00fcst\u00fc" if turkish else "Desktop")
        desktop_action.trigger()
        assert dialog.directory().path() == QDir.fromNativeSeparators(str(desktop))
        assert dialog.selectedNameFilter() == "Meshes (*.stl)"
        if save:
            assert dialog.findChild(QLineEdit, "fileNameEdit").text() == "mesh.stl"
        back = dialog.findChild(QToolButton, "backButton")
        assert back.isEnabled()
        back.click()
        assert dialog.directory().path() == QDir.fromNativeSeparators(str(tmp_path))
    finally:
        dialog.close()


@pytest.mark.parametrize(("picker", "mode"), [
    (get_open_file_name, QFileDialog.AcceptMode.AcceptOpen),
    (get_save_file_name, QFileDialog.AcceptMode.AcceptSave),
])
def test_file_picker_keeps_the_launch_button_icon(caption_app, tmp_path, picker, mode):
    owner = QWidget()
    button = QPushButton(owner)
    artwork = QPixmap(48, 48)
    artwork.fill(QColor("#2563EB"))
    button.setIcon(QIcon(artwork))
    observed = []

    def inspect_picker():
        dialog = caption_app.activeModalWidget()
        try:
            sidebar = dialog.findChild(QWidget, "sidebar")
            observed.append((dialog.windowIcon().cacheKey(), dialog.acceptMode(), sidebar.isHidden()))
            dialog.selectFile(str(path))
            dialog.accept()
        finally:
            if dialog.isVisible():
                dialog.reject()

    path = tmp_path / "workspace.ald.json"
    if mode == QFileDialog.AcceptMode.AcceptOpen:
        path.write_text("{}", encoding="utf-8")
    QTimer.singleShot(0, inspect_picker)
    name = picker(owner, "Workspace", str(tmp_path), "Projects (*.ald.json)", launcher=button)
    assert name == path.as_posix()
    assert observed == [(square_window_icon(button.icon()).cacheKey(), mode, True)]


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


def _doe_window():
    from ui_components.sample_naming import SampleNamingDialog

    owner = QMainWindow()
    owner.current_language = "TR"
    owner.current_main_tab = ""
    owner.main_tabs = []
    owner.placeholder_modes = set()
    dialog = SampleNamingDialog(owner)
    dialog.open_batch()
    return dialog


def test_doe_secondary_windows_use_the_shared_caption(caption_app, window, tmp_path, monkeypatch):
    from ui_components.doe_preview import DoePreviewDialog
    from ui_components.doe_rename import DoeRenameDialog
    from ui_components.doe_slicer_dialog import DoeSlicerDialog
    from ui_components.sample_naming import SampleNamingDialog

    monkeypatch.setattr(DoePreviewDialog, "submit_background", lambda *args, **kwargs: None)
    root = SampleNamingDialog(window)
    try:
        root.open_batch()
        batch = root.batch
        assert batch.build_matrix(), batch.status.text()
        root.show()
        dialogs = (
            batch.run_options,
            DoeRenameDialog(root, batch),
            DoePreviewDialog(batch, "Structure preview", None, None, None, False),
            DoeSlicerDialog(batch, tmp_path / "batch.csv", ()),
        )
        for dialog in dialogs:
            try:
                dialog.show()
                caption_app.processEvents()
                bar = dialog._integrated_caption
                assert bar.geometry() == QRect(0, 0, dialog.width(), 35)
                assert bar.title_font.family() == "Segoe UI"
                assert bar.title_font.pointSizeF() == 9.5 and bar.title_font.weight() == QFont.Weight.Normal
                assert bar.pin.isVisible()
                assert dialog.contentsMargins().top() == 35
            finally:
                dialog.reject()
    finally:
        root.reject()
        root.deleteLater()


@pytest.mark.parametrize("window_type", [QMainWindow, QFileDialog, _doe_window])
def test_integrated_caption_reopens_maximized_and_restores_normal_bounds(caption_app, window_type):
    window = window_type()
    window.resize(640, 480)
    window.show()
    window.move(85, 90)
    caption_app.processEvents()
    bounds = window.geometry()
    bar = window._integrated_caption
    assert bar.height() == CAPTION_SIZE
    assert bar.title_font.family() == "Segoe UI"
    assert bar.title_font.pointSizeF() == 9.5 and bar.title_font.weight() == QFont.Weight.Normal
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
