from __future__ import annotations

import ctypes
import importlib
from ctypes import wintypes
from functools import cache

from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, QRect, QRectF, QSize, QSizeF, QUrl, Qt
from PySide6.QtGui import (
    QColor, QDesktopServices, QFont, QLinearGradient, QMouseEvent,
    QPainter, QPaintEvent, QPixmap, QResizeEvent,
)
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QWidget
from tooltip_style import tooltip_popup_stylesheet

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


def build_splash_pixmap(
    base_pixmap: QPixmap,
    app_version: str,
    brand_name: str = "Gitterburg",
) -> QPixmap:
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
    painter.drawText(subtitle_rect, Qt.AlignmentFlag.AlignCenter, brand_name)

    version_font = QFont("Segoe UI", 9)
    painter.setFont(version_font)
    painter.setPen(QColor("#47622C"))
    painter.drawText(version_rect, Qt.AlignmentFlag.AlignCenter, f"Version {app_version}")
    painter.end()

    return composed


class ReadableToolTipFilter(QObject):
    """Reusable tooltip filter that renders every widget tooltip with readable colors."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._popup = QLabel(parent)
        self._popup.setWindowFlag(Qt.WindowType.ToolTip, True)
        self._popup.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self._popup.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._popup.setWordWrap(True)
        self._popup.setMargin(0)
        self._popup.hide()
        self.update_style()

    def update_style(self) -> None:
        """Apply tooltip popup colors."""
        self._popup.setAutoFillBackground(True)
        self._popup.setStyleSheet(tooltip_popup_stylesheet())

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
        if event.type() == QEvent.Type.ToolTip and isinstance(obj, QWidget):
            text = obj.toolTip()
            if text:
                self._show_tooltip(obj, event, text)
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

    def _show_tooltip(self, obj: QWidget, event, text: str) -> None:
        self._popup.setText(text.replace("\n", "<br>"))
        self._popup.adjustSize()
        global_pos = event.globalPos() if hasattr(event, "globalPos") else obj.mapToGlobal(QPoint(0, obj.height()))
        self._popup.move(global_pos + QPoint(14, 18))
        self._popup.show()


_WM_SIZING = 0x0214
_WM_NCDESTROY = 0x0082
_SIZING_LEFT = 1
_SIZING_RIGHT = 2
_SIZING_TOP = 3
_SIZING_TOP_LEFT = 4
_SIZING_TOP_RIGHT = 5
_SIZING_BOTTOM = 6
_SIZING_BOTTOM_LEFT = 7


@cache
def _about_window_subclass():
    """Receive interactive Windows sizing messages that Qt does not forward."""
    from ui_components.window_caption_service import WM_GETMINMAXINFO, _MinMaxInfo

    api = ctypes.WinDLL("comctl32")
    message_args = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
    callback_type = ctypes.WINFUNCTYPE(wintypes.LPARAM, *message_args, ctypes.c_size_t, ctypes.c_size_t)
    api.DefSubclassProc.argtypes = message_args
    api.DefSubclassProc.restype = wintypes.LPARAM
    api.SetWindowSubclass.argtypes = (wintypes.HWND, callback_type, ctypes.c_size_t, ctypes.c_size_t)
    api.SetWindowSubclass.restype = wintypes.BOOL
    api.RemoveWindowSubclass.argtypes = (wintypes.HWND, callback_type, ctypes.c_size_t)
    api.RemoveWindowSubclass.restype = wintypes.BOOL

    @callback_type
    def procedure(hwnd, message, wparam, lparam, subclass_id, _):
        if message == _WM_NCDESTROY:
            api.RemoveWindowSubclass(hwnd, procedure, subclass_id)
        elif message in (_WM_SIZING, WM_GETMINMAXINFO) and lparam:
            window = QWidget.find(hwnd)
            if (isinstance(window, AboutDialog) and getattr(window, "_caption_hwnd", None) == hwnd
                    and not window.isFullScreen()):
                if message == _WM_SIZING:
                    window._constrain_native_drag(wparam, wintypes.RECT.from_address(lparam))
                    return 1
                msg = wintypes.MSG(hwnd, message, wparam, lparam)
                if window._native_caption._maximize_bounds(window, msg):
                    window._constrain_native_maximum(_MinMaxInfo.from_address(lparam))
                    return 0
        return api.DefSubclassProc(hwnd, message, wparam, lparam)

    return api.SetWindowSubclass, procedure


class AboutDialog(QDialog):
    """Size the image area and leave room for the integrated caption."""

    def __init__(self, image_size: QSize, initial_side: int, minimum_side: int, parent=None):
        super().__init__(parent)
        from ui_components.window_pin import CAPTION_SIZE

        self._aspect_ratio = image_size.width() / image_size.height()
        self._image_size = QSizeF(image_size)
        caption_service = getattr(QApplication.instance(), "_window_caption_service", None)
        self._caption_height = CAPTION_SIZE if caption_service is not None else 0
        self._native_caption = getattr(caption_service, "native", None)
        self.setWindowFlag(Qt.WindowType.WindowMinMaxButtonsHint, True)
        self.setMinimumSize(self._size_for_side(minimum_side, Qt.AspectRatioMode.KeepAspectRatioByExpanding))
        self.resize(self._size_for_side(initial_side, Qt.AspectRatioMode.KeepAspectRatio))
        if self._native_caption is not None:
            install, procedure = _about_window_subclass()
            install(int(self.winId()), procedure, 0, 0)

    def _size_for_side(self, side: int, mode: Qt.AspectRatioMode) -> QSize:
        size = self._image_size.scaled(QSizeF(side, side), mode).toSize()
        size.setHeight(size.height() + self._caption_height)
        return size

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if self.isMaximized() or self.isMinimized() or self.isFullScreen():
            return
        height = self.height() - self._caption_height
        ratio = self._aspect_ratio
        if abs(self.width() - height * ratio) > max(1.0, ratio):
            # Native drags already arrive at the right size. Normalize older saved
            # geometries and programmatic sizes through Qt.
            size = self._image_size.scaled(QSizeF(self.width(), height), Qt.AspectRatioMode.KeepAspectRatio).toSize()
            self.resize(size.width(), size.height() + self._caption_height)

    def _constrain_native_maximum(self, bounds):
        extra_height = round(self._caption_height * self.devicePixelRatioF())
        width = bounds.max_size.x
        height = bounds.max_size.y - extra_height
        fitted = self._image_size.scaled(QSizeF(width, height), Qt.AspectRatioMode.KeepAspectRatio).toSize()
        bounds.max_position.x += (width - fitted.width()) // 2
        bounds.max_position.y += (height - fitted.height()) // 2
        bounds.max_size.x = fitted.width()
        bounds.max_size.y = fitted.height() + extra_height

    def _constrain_native_drag(self, edge, rect):
        extra_height = round(self._caption_height * self.devicePixelRatioF())
        ratio = self._aspect_ratio
        width = rect.right - rect.left
        height = rect.bottom - rect.top - extra_height
        horizontal = edge in (_SIZING_LEFT, _SIZING_RIGHT)
        vertical = edge in (_SIZING_TOP, _SIZING_BOTTOM)
        if horizontal:
            height = width / ratio
        elif not vertical:
            height = (ratio * width + height) / (1 + ratio * ratio)
        minimum_height = (self.minimumHeight() - self._caption_height) * self.devicePixelRatioF()
        height = max(round(minimum_height), round(height))
        width = round(height * ratio)
        height += extra_height

        # Keep the opposite corner, or the center of the opposite edge, fixed.
        if vertical:
            rect.left = (rect.left + rect.right - width) // 2
        elif edge in (_SIZING_LEFT, _SIZING_TOP_LEFT, _SIZING_BOTTOM_LEFT):
            rect.left = rect.right - width
        rect.right = rect.left + width
        if horizontal:
            rect.top = (rect.top + rect.bottom - height) // 2
        elif edge in (_SIZING_TOP, _SIZING_TOP_LEFT, _SIZING_TOP_RIGHT):
            rect.top = rect.bottom - height
        rect.bottom = rect.top + height


class AboutImageLabel(QWidget):
    """Paint the image across the dialog's content and keep its email hotspot aligned."""

    def __init__(self, mail_address: str, mail_source_rect: QRect, parent=None):
        super().__init__(parent)
        self._source_pixmap = QPixmap()
        self._mail_address = mail_address
        self._mail_source_rect = QRect(mail_source_rect)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setMouseTracking(True)

    def set_source_pixmap(self, pixmap: QPixmap) -> None:
        self._source_pixmap = pixmap
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        target = self._drawn_pixmap_rect()
        if target != QRectF(self.rect()) or self._source_pixmap.hasAlphaChannel():
            painter.fillRect(event.rect(), Qt.GlobalColor.black)
        if not self._source_pixmap.isNull():
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawPixmap(
                target,
                self._source_pixmap,
                QRectF(self._source_pixmap.rect()),
            )

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        """Show pointer cursor only when hovering the clickable mail area."""
        self.setCursor(
            Qt.CursorShape.PointingHandCursor
            if self._is_mail_point(event.position())
            else Qt.CursorShape.ArrowCursor
        )
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        """Remove cursor override while pointer leaves the image."""
        self.unsetCursor()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """Open mail client if user clicks the mail hotspot."""
        if event.button() == Qt.MouseButton.LeftButton and self._is_mail_point(event.position()):
            QDesktopServices.openUrl(QUrl(f"mailto:{self._mail_address}"))
            event.accept()
            return
        super().mousePressEvent(event)

    def _drawn_pixmap_rect(self) -> QRectF:
        """Fit the complete image, using the full widget at the matching aspect ratio."""
        if self._source_pixmap.isNull() or self.width() <= 0 or self.height() <= 0:
            return QRectF()
        source = QSizeF(self._source_pixmap.size())
        ratio = source.width() / source.height()
        if abs(self.width() - self.height() * ratio) <= max(1.0, ratio):
            return QRectF(self.rect())
        scaled_size = source.scaled(QSizeF(self.size()), Qt.AspectRatioMode.KeepAspectRatio)
        target = QRectF(QPointF(), scaled_size)
        target.moveCenter(QRectF(self.rect()).center())
        return target

    def _is_mail_point(self, point: QPointF) -> bool:
        """Test whether the point is inside the clickable mail area."""
        drawn_rect = self._drawn_pixmap_rect()
        if drawn_rect.isEmpty() or not QRectF(self.rect()).contains(point):
            return False
        source_x = (point.x() - drawn_rect.x()) * self._source_pixmap.width() / drawn_rect.width()
        source_y = (point.y() - drawn_rect.y()) * self._source_pixmap.height() / drawn_rect.height()
        return self._mail_source_rect.contains(QPoint(int(source_x), int(source_y)))
