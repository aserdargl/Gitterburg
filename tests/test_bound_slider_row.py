from __future__ import annotations

import contextlib
import io
import os
import unittest

from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication, QLineEdit

from ui_components.bound_slider_row import create_bound_slider_row

SLIDER_MINIMUM = 0.0
SLIDER_MAXIMUM = 10.0
SLIDER_SCALE = 100.0
SLIDER_FONT_PX = 12
SOURCE_INITIAL_TEXT = "1"
SOURCE_UPDATED_TEXT = "2"
SLIDER_LABEL = "Density"


def _format_slider_value(value: float, integer: bool) -> str:
    if integer:
        return str(int(round(value)))
    text = f"{value:.2f}"
    return text.rstrip("0").rstrip(".")


class BoundSliderRowTest(unittest.TestCase):
    """Regression tests for text-bound slider lifetime handling."""

    def setUp(self) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        if QApplication.instance() is None:
            QApplication([])

    def test_text_change_after_row_delete_does_not_touch_deleted_slider(self) -> None:
        """Text edits after row deletion must not call the deleted slider."""
        source = QLineEdit()
        source.setText(SOURCE_INITIAL_TEXT)
        row = create_bound_slider_row(
            source,
            SLIDER_LABEL,
            SLIDER_MINIMUM,
            SLIDER_MAXIMUM,
            SLIDER_SCALE,
            False,
            SLIDER_FONT_PX,
            _format_slider_value,
            lambda: None,
        )
        row.widget.deleteLater()
        QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        error_stream = io.StringIO()
        with contextlib.redirect_stderr(error_stream):
            source.setText(SOURCE_UPDATED_TEXT)
            QApplication.processEvents()
        self.assertNotIn("already deleted", error_stream.getvalue())
        self.assertNotIn("RuntimeError", error_stream.getvalue())


if __name__ == "__main__":
    unittest.main()
