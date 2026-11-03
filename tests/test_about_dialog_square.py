"""Behavioral regression checks for the About dialog aspect policy."""

from types import SimpleNamespace
from unittest.mock import patch

import pytest
from PySide6.QtCore import QPoint, QRect, QSize
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QWidget

from constants import ABOUT_DIALOG_INITIAL_SIDE, ABOUT_DIALOG_MIN_SIDE
from ui_components import main_window_language_audio_mixin as language
from ui_components.app_bootstrap_components import AboutImageLabel, SquareDialog


@pytest.mark.parametrize("image_size", [(1352, 1163), (600, 1200)])
def test_about_uses_square_dialog(qt_application, image_size):
    """Portrait and landscape images retain the same square dialog policy."""
    class Host(QWidget, language.MainWindowLanguageAudioMixin):
        brand = SimpleNamespace(about_relative_path="unused.png")

        def _play_about_music(self):
            calls.append("play")

        def _stop_about_music(self):
            calls.append("stop")

    calls = []
    host = Host()
    pixmap = QPixmap(*image_size)
    pixmap.fill()

    def inspect_dialog(dialog):
        calls.append("exec")
        assert isinstance(dialog, SquareDialog)
        assert dialog.size() == QSize(ABOUT_DIALOG_INITIAL_SIDE, ABOUT_DIALOG_INITIAL_SIDE)
        assert dialog.minimumSize() == QSize(ABOUT_DIALOG_MIN_SIDE, ABOUT_DIALOG_MIN_SIDE)
        assert isinstance(dialog.layout().itemAt(0).widget(), AboutImageLabel)
        dialog.show()
        dialog.resize(800, 600)
        qt_application.processEvents()
        assert dialog.width() == dialog.height()
        dialog.close()
        return 0

    try:
        with patch.object(language, "QPixmap", return_value=pixmap), patch.object(
            language, "bind_window_size_state"
        ), patch.object(SquareDialog, "exec", inspect_dialog):
            host.show_about()
        assert calls == ["play", "exec", "stop"]
    finally:
        host.close()
        host.deleteLater()


def test_about_mail_area_is_mapped_after_square_crop(qt_application):
    """The actual image label maps hits through the centered square crop."""
    label = AboutImageLabel("user@example.com", QRect(455, 575, 445, 45))
    pixmap = QPixmap(1352, 1163)
    pixmap.fill()
    try:
        label.set_source_pixmap(pixmap)
        label.resize(1163, 1163)
        assert label._source_crop_rect == QRect(94, 0, 1163, 1163)
        assert label._mapped_mail_source_rect == QRect(361, 575, 445, 45)
        assert label._is_mail_point(QPoint(361, 575))
        assert label._is_mail_point(QPoint(805, 619))
        assert not label._is_mail_point(QPoint(360, 575))
        assert not label._is_mail_point(QPoint(806, 619))
        label.resize(581, 581)
        assert label._is_mail_point(QPoint(250, 295))
        assert not label._is_mail_point(QPoint(0, 0))
    finally:
        label.close()
        label.deleteLater()
