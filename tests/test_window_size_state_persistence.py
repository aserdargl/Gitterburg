import json
import os
import tempfile
import unittest
from pathlib import Path

from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication, QSplitter, QVBoxLayout, QWidget

from constants import WINDOW_GEOMETRY_KEY_MAIN_WINDOW
from services.window_size_state import _WindowSizeStateController, bind_window_size_state


class WindowSizePersistenceTests(unittest.TestCase):
    def setUp(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        if QApplication.instance() is None:
            QApplication([])

    def test_window_size_roundtrip_returns_last_saved_size(self) -> None:
        """Saving and restoring by explicit key should replay the last explicit size."""
        with tempfile.TemporaryDirectory() as temp_dir:
            state_file = Path(temp_dir) / "window_geometry_state.json"
            state_file.write_text(
                json.dumps(
                    {
                        "version": 1,
                        "windows": {WINDOW_GEOMETRY_KEY_MAIN_WINDOW: {"width": 1290, "height": 820}},
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            original = QWidget()
            bind_window_size_state(original, WINDOW_GEOMETRY_KEY_MAIN_WINDOW, state_file)
            self.assertEqual((original.width(), original.height()), (1290, 820))

            # Use bounds that fit the active screen, including Qt's headless screen.
            area = original.screen().availableGeometry()
            width = min(1400, area.width() * 3 // 4)
            height = min(900, area.height() * 3 // 4)
            original.resize(width, height)
            QApplication.processEvents()
            original.close()

            reopened = QWidget()
            bind_window_size_state(reopened, WINDOW_GEOMETRY_KEY_MAIN_WINDOW, state_file)
            self.assertEqual((reopened.width(), reopened.height()), (width, height))

    def test_legacy_key_does_not_reapply_without_exact_match(self) -> None:
        """A removed/legacy key should not be used during restore for new key."""
        with tempfile.TemporaryDirectory() as temp_dir:
            state_file = Path(temp_dir) / "window_geometry_state.json"
            state_file.write_text(
                json.dumps(
                    {
                        "version": 1,
                        "windows": {"legacy_removed_dialog_key": {"width": 777, "height": 666}},
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            legacy_window = QWidget()
            legacy_window.resize(333, 444)
            bind_window_size_state(legacy_window, WINDOW_GEOMETRY_KEY_MAIN_WINDOW, state_file)
            self.assertNotEqual((legacy_window.width(), legacy_window.height()), (777, 666))

    def test_event_filter_ignores_events_before_widget_is_ready(self) -> None:
        """Early Qt events must not fail before controller initialization finishes."""
        controller = _WindowSizeStateController.__new__(_WindowSizeStateController)
        watched = QWidget()
        event = QEvent(QEvent.Type.Resize)

        self.assertFalse(controller.eventFilter(watched, event))

    def test_position_and_maximized_state_preserve_normal_bounds(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            state_file = Path(temp_dir) / "geometry.json"
            window = QWidget()
            window.resize(500, 350)
            window.move(70, 80)
            bind_window_size_state(window, "geometry", state_file)
            window.show()
            QApplication.processEvents()
            normal = window.geometry()
            window.showMaximized()
            QApplication.processEvents()
            window.close()
            reopened = QWidget()
            bind_window_size_state(reopened, "geometry", state_file)
            reopened.show()
            QApplication.processEvents()
            self.assertTrue(reopened.isMaximized())
            reopened.showNormal()
            QApplication.processEvents()
            self.assertEqual(reopened.size(), normal.size())
            self.assertEqual(reopened.geometry().topLeft(), normal.topLeft())
            reopened.close()

    def test_restored_offscreen_window_is_visible(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            state_file = Path(temp_dir) / "geometry.json"
            window = QWidget()
            window.resize(500, 350)
            bind_window_size_state(window, "geometry", state_file)
            window.move(-20000, -20000)
            window.close()
            reopened = QWidget()
            bind_window_size_state(reopened, "geometry", state_file)
            self.assertTrue(reopened.screen().availableGeometry().contains(reopened.frameGeometry()))
            reopened.close()

    def test_restores_saved_splitter_layout_with_window_size(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            state_file = Path(temp_dir) / "geometry.json"

            def open_window():
                window = QWidget()
                window.resize(480, 320)
                splitter = QSplitter(window)
                splitter.addWidget(QWidget())
                splitter.addWidget(QWidget())
                QVBoxLayout(window).addWidget(splitter)
                bind_window_size_state(window, "split", state_file, splitter=splitter)
                window.show()
                QApplication.processEvents()
                return window, splitter

            original, splitter = open_window()
            splitter.setSizes([120, 320])
            sizes = splitter.sizes()
            original.close()
            reopened, splitter = open_window()
            try:
                self.assertEqual(splitter.sizes(), sizes)
            finally:
                reopened.close()
