from __future__ import annotations

import importlib

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QUrl, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPixmap, QMouseEvent, QResizeEvent, QDesktopServices
from PySide6.QtWidgets import QLabel, QDialog, QSizePolicy

try:
    from shiboken6 import isValid as _is_valid_qt_object
except Exception:  # pragma: no cover
    _is_valid_qt_object = None

try:
    from PySide6 import sip as _qt_sip
except Exception:  # pragma: no cover
    try:
        _qt_sip = importlib.import_module("sip")
    except Exception:  # pragma: no cover
        _qt_sip = None


_isdeleted = getattr(_qt_sip, "isdeleted", None)


def is_qt_object_deleted(obj: object) -> bool:
    """Return True when a Qt object is invalid or already deleted."""
    if obj is None:
        return True
    if _isdeleted is not None:
        try:
            return bool(_isdeleted(obj))
        except Exception:
            return False
    if _is_valid_qt_object is not None:
        try:
            return not bool(_is_valid_qt_object(obj))
        except Exception:
            return False
    return False


def build_splash_pixmap(base_pixmap: QPixmap, app_version: str) -> QPixmap:
    """Compose the splash screen background with the footer panel."""
    gap_height = 18
    footer_height = 62
    composed = QPixmap(base_pixmap.width(), base_pixmap.height() + gap_height + footer_height)
    composed.fill(Qt.GlobalColor.transparent)

    painter = QPainter(composed)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.drawPixmap(0, 0, base_pixmap)

    panel_margin_x = 34
    panel_rect = QRect(
        panel_margin_x,
        base_pixmap.height() + gap_height,
        composed.width() - (panel_margin_x * 2),
        footer_height - 12,
    )

    shadow_rect = panel_rect.adjusted(0, 4, 0, 4)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(66, 52, 28, 40))
    painter.drawRoundedRect(shadow_rect, 18, 18)

    parchment_gradient = QLinearGradient(panel_rect.topLeft(), panel_rect.bottomLeft())
    parchment_gradient.setColorAt(0.0, QColor("#F4E9C8"))
    parchment_gradient.setColorAt(0.35, QColor("#EADCB6"))
    parchment_gradient.setColorAt(0.7, QColor("#E2CF9D"))
    parchment_gradient.setColorAt(1.0, QColor("#D7C08A"))
    painter.setBrush(parchment_gradient)
    painter.setPen(QColor("#C1A56A"))
    painter.drawRoundedRect(panel_rect, 18, 18)

    painter.setPen(Qt.PenStyle.NoPen)
    for x, y, r, color in (
        (22, 20, 10, QColor(255, 250, 232, 38)),
        (96, 58, 7, QColor(181, 145, 86, 28)),
        (172, 28, 8, QColor(255, 244, 214, 30)),
        (248, 68, 6, QColor(166, 129, 72, 24)),
        (326, 24, 9, QColor(255, 248, 223, 26)),
        (418, 60, 7, QColor(173, 139, 84, 22)),
        (512, 30, 8, QColor(255, 244, 214, 24)),
        (604, 62, 10, QColor(169, 134, 76, 20)),
        (698, 26, 7, QColor(255, 247, 220, 22)),
    ):
        painter.setBrush(color)
        painter.drawEllipse(panel_rect.left() + x, panel_rect.top() + y, r, r)

    subtitle_rect = QRect(panel_rect.left(), panel_rect.top() + 9, panel_rect.width(), 18)
    version_rect = QRect(panel_rect.left(), panel_rect.top() + 30, panel_rect.width(), 14)

    subtitle_font = QFont("Segoe UI", 11)
    subtitle_font.setBold(True)
    painter.setFont(subtitle_font)
    painter.setPen(QColor("#5F4721"))
    painter.drawText(subtitle_rect, Qt.AlignmentFlag.AlignCenter, "Gitterburg")

    version_font = QFont("Segoe UI", 9)
    painter.setFont(version_font)
    painter.setPen(QColor("#47622C"))
    painter.drawText(version_rect, Qt.AlignmentFlag.AlignCenter, f"Version {app_version}")
    painter.end()

    return composed


def centered_square_crop_rect(source_width: int, source_height: int) -> QRect:
    """Return the centered square crop rectangle for a source image."""
    source_width = max(1, source_width)
    source_height = max(1, source_height)
    side = min(source_width, source_height)
    x = max(0, (source_width - side) // 2)
    y = max(0, (source_height - side) // 2)
    return QRect(x, y, side, side)


class ReadableToolTipFilter(QObject):
    """Reusable tooltip filter that converts multiline tooltip text to HTML tooltip."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._popup = QLabel(parent)
        self._popup.setWindowFlag(Qt.WindowType.ToolTip, True)
        self._popup.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self._popup.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._popup.setWordWrap(True)
        self._popup.setMargin(0)
        self._popup.hide()
        self.update_style("#FFFDF7", "#D5DFEA", "#1F2937")

    def update_style(self, background: str, border: str, text: str) -> None:
        """Apply tooltip popup colors."""
        self._popup.setStyleSheet(
            "QLabel {"
            f"background: {background}; "
            f"color: {text}; "
            f"border: 1px solid {border}; "
            "border-radius: 8px; "
            "padding: 0px; "
            "font-size: 10pt; "
            "}"
        )

    def hide_tooltip(self) -> None:
        """Hide the currently shown tooltip popup."""
        if not is_qt_object_deleted(self._popup):
            self._popup.hide()

    def eventFilter(self, obj, event) -> bool:
        """Render Qt tooltip events through the shared QLabel popup."""
        if is_qt_object_deleted(self._popup):
            return False
        if is_qt_object_deleted(obj):
            return super().eventFilter(obj, event)
        if event.type() == QEvent.Type.ToolTip and isinstance(obj, QLabel):
            text = obj.toolTip()
            if text:
                self._popup.setText(text.replace("\n", "<br>"))
                self._popup.adjustSize()
                global_pos = event.globalPos() if hasattr(event, "globalPos") else obj.mapToGlobal(QPoint(0, obj.height()))
                self._popup.move(global_pos + QPoint(14, 18))
                self._popup.show()
                return True
            if not is_qt_object_deleted(self._popup):
                self._popup.hide()
            return False
        if event.type() in {
            QEvent.Type.Leave,
            QEvent.Type.MouseButtonPress,
            QEvent.Type.FocusOut,
            QEvent.Type.WindowDeactivate,
        }:
            if not is_qt_object_deleted(self._popup):
                self._popup.hide()
        return super().eventFilter(obj, event)


class AspectRatioPixmapLabel(QLabel):
    """Label that keeps the source pixmap's aspect ratio while resizing."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._source_pixmap = QPixmap()
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumHeight(150)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_source_pixmap(self, pixmap: QPixmap) -> None:
        """Store a source pixmap and render it with current label geometry."""
        self._source_pixmap = pixmap
        self._update_scaled_pixmap()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._update_scaled_pixmap()

    def _update_scaled_pixmap(self) -> None:
        """Scale source image to current widget area."""
        if self._source_pixmap.isNull() or self.width() <= 0 or self.height() <= 0:
            self.clear()
            return
        self.setPixmap(
            self._source_pixmap.scaled(
                self.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )


def square_dialog_side(width: int, height: int) -> int:
    """Return a positive square side that fits both dimensions."""
    return max(1, min(width, height))


class SquareDialog(QDialog):
    """Dialog that enforces square geometry during resize events."""

    def __init__(self, side: int, minimum_side: int, parent=None):
        super().__init__(parent)
        self._ignore_resize = False
        self._minimum_side = max(1, minimum_side)
        self.setMinimumSize(self._minimum_side, self._minimum_side)
        side = max(self._minimum_side, max(1, int(side)))
        self.resize(side, side)

    def resizeEvent(self, event: QResizeEvent) -> None:
        """Keep width and height synchronized."""
        super().resizeEvent(event)
        if self._ignore_resize:
            return
        dialog_side = square_dialog_side(self.width(), self.height())
        if self.width() == dialog_side and self.height() == dialog_side:
            return
        self._ignore_resize = True
        self.resize(dialog_side, dialog_side)
        self._ignore_resize = False


class AboutImageLabel(AspectRatioPixmapLabel):
    """Clickable image used by About dialog."""

    def __init__(self, mail_address: str, mail_source_rect: QRect, parent=None):
        super().__init__(parent)
        self._mail_address = mail_address
        self._mail_source_rect = QRect(mail_source_rect)
        self._mail_source_rect_source = QRect(mail_source_rect)
        self._mapped_mail_source_rect = QRect()
        self._source_crop_rect = QRect()
        self.setMinimumHeight(0)
        self.setMouseTracking(True)

    def set_source_pixmap(self, pixmap: QPixmap) -> None:
        """Store a square-cropped source pixmap for fit-and-fill rendering."""
        if pixmap.isNull():
            self._source_pixmap = QPixmap()
            self._source_crop_rect = QRect()
            self._mapped_mail_source_rect = QRect()
            self.clear()
            return
        self._source_crop_rect = centered_square_crop_rect(pixmap.width(), pixmap.height())
        self._mapped_mail_source_rect = self._mail_source_rect_source.intersected(self._source_crop_rect)
        if not self._mapped_mail_source_rect.isNull():
            self._mapped_mail_source_rect.translate(-self._source_crop_rect.x(), -self._source_crop_rect.y())
        self._source_pixmap = pixmap.copy(self._source_crop_rect)
        self._update_scaled_pixmap()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        """Show pointer cursor only when hovering the clickable mail area."""
        self.setCursor(
            Qt.CursorShape.PointingHandCursor
            if self._is_mail_point(event.position().toPoint())
            else Qt.CursorShape.ArrowCursor
        )
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        """Remove cursor override while pointer leaves the image."""
        self.unsetCursor()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """Open mail client if user clicks the mail hotspot."""
        if event.button() == Qt.MouseButton.LeftButton and self._is_mail_point(event.position().toPoint()):
            QDesktopServices.openUrl(QUrl(f"mailto:{self._mail_address}"))
            event.accept()
            return
        super().mousePressEvent(event)

    def _drawn_pixmap_rect(self) -> QRect:
        """Return current visible source image rectangle."""
        if self._source_pixmap.isNull() or self.width() <= 0 or self.height() <= 0:
            return QRect()
        scaled_size = self._source_pixmap.size()
        scaled_size.scale(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
        x = (self.width() - scaled_size.width()) // 2
        y = (self.height() - scaled_size.height()) // 2
        return QRect(x, y, scaled_size.width(), scaled_size.height())

    def _is_mail_point(self, point: QPoint) -> bool:
        """Test whether the point is inside the clickable mail area."""
        drawn_rect = self._drawn_pixmap_rect()
        if drawn_rect.isNull() or self._mapped_mail_source_rect.isNull() or not drawn_rect.contains(point):
            return False
        source_width = max(1, self._source_pixmap.width())
        source_height = max(1, self._source_pixmap.height())
        source_x = (point.x() - drawn_rect.x()) * source_width / drawn_rect.width()
        source_y = (point.y() - drawn_rect.y()) * source_height / drawn_rect.height()
        return self._mapped_mail_source_rect.contains(QPoint(int(source_x), int(source_y)))
