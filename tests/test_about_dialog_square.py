"""Behavioral regression checks for the About dialog aspect policy."""

from types import SimpleNamespace
from unittest.mock import patch

import pytest
from PySide6.QtCore import QPointF, QRect, QRectF, QSizeF, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QWidget

from constants import ABOUT_DIALOG_INITIAL_SIDE, ABOUT_DIALOG_MIN_SIDE
from ui_components import main_window_language_audio_mixin as language
from ui_components.app_bootstrap_components import AboutDialog, AboutImageLabel


@pytest.mark.parametrize("image_size", [(1352, 1163), (600, 1200)])
def test_about_sizes_its_content_to_the_image(qt_application, image_size):
    """Portrait and landscape images retain their aspect ratio."""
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
        assert isinstance(dialog, AboutDialog)
        image = QSizeF(pixmap.size())
        initial = QSizeF(ABOUT_DIALOG_INITIAL_SIDE, ABOUT_DIALOG_INITIAL_SIDE)
        minimum = QSizeF(ABOUT_DIALOG_MIN_SIDE, ABOUT_DIALOG_MIN_SIDE)
        initial_size = image.scaled(initial, Qt.AspectRatioMode.KeepAspectRatio).toSize()
        minimum_size = image.scaled(minimum, Qt.AspectRatioMode.KeepAspectRatioByExpanding).toSize()
        assert dialog.size() == initial_size.expandedTo(minimum_size)
        assert dialog.minimumSize() == minimum_size
        label = dialog.layout().itemAt(0).widget()
        assert isinstance(label, AboutImageLabel)
        dialog.show()
        dialog.resize(800, 600)
        qt_application.processEvents()
        assert label.size() == dialog.size()
        ratio = pixmap.width() / pixmap.height()
        assert abs(label.width() - label.height() * ratio) <= max(1.0, ratio)
        dialog.close()
        return 0

    try:
        with patch.object(language, "QPixmap", return_value=pixmap), patch.object(
            language, "bind_window_size_state"
        ), patch.object(AboutDialog, "exec", inspect_dialog):
            host.show_about()
        assert calls == ["play", "exec", "stop"]
    finally:
        host.close()
        host.deleteLater()


def test_about_image_fills_the_widget_and_maps_mail_after_resizing(qt_application):
    """The complete image and clickable email area scale together."""
    label = AboutImageLabel("user@example.com", QRect(455, 575, 445, 45))
    pixmap = QPixmap(1352, 1163)
    pixmap.fill()
    try:
        label.set_source_pixmap(pixmap)
        label.resize(pixmap.size())
        assert label._drawn_pixmap_rect() == QRectF(label.rect())
        assert label._is_mail_point(QPointF(455, 575))
        assert label._is_mail_point(QPointF(899, 619))
        assert not label._is_mail_point(QPointF(454, 575))
        assert not label._is_mail_point(QPointF(900, 619))
        label.resize(676, 582)
        assert label._drawn_pixmap_rect() == QRectF(label.rect())
        assert label._is_mail_point(QPointF(300, 299))
        assert not label._is_mail_point(QPointF(0, 0))
    finally:
        label.close()
        label.deleteLater()
