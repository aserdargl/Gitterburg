"""Compact Datenburg-style controls painted inside the owning Qt window."""

import ctypes
import sys
from ctypes import wintypes
from functools import cache

from PySide6.QtCore import QPointF, Qt, QSignalBlocker
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QApplication, QAbstractButton, QStyle, QStyleOptionFocusRect, QWidget

CAPTION_SIZE = 25
TITLE_INSET = 8
ICON_SIZE = 16
ICON_GAP = 5


@cache
def _pin_api():
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
    user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.IsWindow.argtypes = [wintypes.HWND]
    user32.IsWindow.restype = wintypes.BOOL
    user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int,
                                    ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
    user32.SetWindowPos.restype = wintypes.BOOL
    return user32


def _set_windows_topmost(window, enabled):
    api = _pin_api()
    hwnd = int(window.winId())
    owner = api.GetWindowLongPtrW(hwnd, -8)  # GWLP_HWNDPARENT
    if enabled and owner:
        # Keep Qt's parent and modality while taking this HWND out of its
        # native owner's z-order group.
        ctypes.set_last_error(0)
        if not api.SetWindowLongPtrW(hwnd, -8, 0) and ctypes.get_last_error():
            return False
    if not api.SetWindowPos(hwnd, -1 if enabled else -2, 0, 0, 0, 0, 0x0213):
        if enabled and owner:
            api.SetWindowLongPtrW(hwnd, -8, owner)
        return False
    if enabled and owner:
        window._pin_previous_owner = (hwnd, owner)
    elif not enabled:
        old_handle, old_owner = getattr(window, "_pin_previous_owner", (None, None))
        if old_handle == hwnd and api.IsWindow(old_owner):
            ctypes.set_last_error(0)
            if not api.SetWindowLongPtrW(hwnd, -8, old_owner) and ctypes.get_last_error():
                api.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x0213)
                return False
        window._pin_previous_owner = (None, None)
    return True


def set_window_pinned(window, enabled: bool) -> bool:
    """Keep the Windows HWND intact so native preview widgets survive toggles."""
    if sys.platform == "win32" and QApplication.platformName() == "windows":
        return _set_windows_topmost(window, enabled)
    visible = window.isVisible()
    state = window.windowState()
    window.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, enabled)
    window.setWindowState(state)
    if visible:
        window.show()
    return True


class _CaptionButton(QAbstractButton):
    def __init__(self, window, action, parent=None):
        super().__init__(parent if parent is not None else window)
        self.owner = window
        self.action = action
        self.setFixedSize(CAPTION_SIZE, CAPTION_SIZE)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setObjectName("WindowCaption" + action.title())

    def refresh_language(self):
        ancestor = self.owner
        language = None
        while ancestor is not None and language is None:
            language = getattr(ancestor, "current_language", None)
            ancestor = ancestor.parentWidget()
        turkish = language == "TR"
        action = self.action
        if action == "pin":
            if self.isChecked():
                label = "Sabitlemeyi kaldir" if turkish else "Unpin window"
            else:
                label = "Her zaman ustte tut" if turkish else "Always on top"
        elif action == "maximize" and self.owner.isMaximized():
            label = "Geri yukle" if turkish else "Restore"
        else:
            label = {
                "close": ("Close", "Kapat"),
                "minimize": ("Minimize", "Kucult"),
                "maximize": ("Maximize", "Buyut"),
                "help": ("What's This?", "Bu nedir?"),
            }[action][turkish]
        self.setToolTip(label)
        self.setAccessibleName(label)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        hot = self.underMouse()
        selected = self.isChecked()
        if hot and self.isDown():
            painter.fillRect(self.rect(), QColor(0, 0, 0, 16))
            color = "#C42B1C"
        elif hot or selected:
            color = "#E81123"
        else:
            color = "#1A1A1A" if self.owner.isActiveWindow() else "#777777"
        painter.setPen(QPen(QColor(color), 2 if hot or selected else 1))
        painter.save()
        self._draw_glyph(painter)
        painter.restore()
        if self.hasFocus() and self.window().testAttribute(Qt.WidgetAttribute.WA_KeyboardFocusChange):
            option = QStyleOptionFocusRect()
            option.initFrom(self)
            option.rect = self.rect().adjusted(2, 2, -2, -2)
            self.style().drawPrimitive(QStyle.PrimitiveElement.PE_FrameFocusRect, option, painter, self)

    def _draw_glyph(self, painter):
        if self.action == "pin":
            self._draw_pin(painter)
        elif self.action == "close":
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            pen = painter.pen()
            pen.setCapStyle(Qt.PenCapStyle.FlatCap)
            painter.setPen(pen)
            ratio = painter.device().devicePixelRatioF()
            center = round(CAPTION_SIZE * ratio) / (2 * ratio)
            painter.translate(center, center)
            painter.drawLine(QPointF(-4.5, -4.5), QPointF(4.5, 4.5))
            painter.drawLine(QPointF(-4.5, 4.5), QPointF(4.5, -4.5))
        elif self.action == "help":
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "?")
        else:
            painter.translate((self.width() - 10) / 2, (self.height() - 10) / 2)
            if self.action == "minimize":
                painter.drawLine(0, 5, 9, 5)
            elif self.owner.isMaximized():
                painter.drawLine(2, 0, 9, 0)
                painter.drawLine(9, 0, 9, 7)
                painter.drawLine(2, 0, 2, 1)
                painter.drawRect(0, 2, 7, 7)
            else:
                painter.drawRect(0, 0, 9, 9)

    def _draw_pin(self, painter):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.translate(self.width() / 2, self.height() / 2)
        if not self.isChecked():
            painter.rotate(-35)
        painter.translate(-6, -6)
        outline = QPainterPath(QPointF(3.5, 1.5))
        for x, y in ((8.5, 1.5), (7.5, 2.5), (7.5, 5), (9, 7.5),
                     (3, 7.5), (4.5, 5), (4.5, 2.5)):
            outline.lineTo(x, y)
        outline.closeSubpath()
        painter.drawPath(outline)
        painter.drawLine(QPointF(6, 7.5), QPointF(6, 11.5))

    def enterEvent(self, event):
        super().enterEvent(event)
        self.update()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.update()


class WindowPinButton(_CaptionButton):
    def __init__(self, window, parent=None):
        super().__init__(window, "pin", parent)
        self.setObjectName("WindowPinButton")
        self.setCheckable(True)
        self.toggled.connect(self._toggle_pin)
        self.refresh_language()

    def _toggle_pin(self, enabled):
        if not set_window_pinned(self.owner, enabled):
            with QSignalBlocker(self):
                self.setChecked(not enabled)
        self.refresh_language()


class WindowCaption(QWidget):
    """Title, independent pin, and the window's supported frame actions."""

    def __init__(self, window):
        super().__init__(window)
        self.owner = window
        self.setObjectName("WindowCaption")
        self.title_font = QFont("Segoe UI", 9)
        self.pin = WindowPinButton(window, self)
        self.actions = {}
        for action, callback in (
            ("help", self._show_help),
            ("minimize", window.showMinimized),
            ("maximize", self.toggle_maximized),
            ("close", window.close),
        ):
            button = _CaptionButton(window, action, self)
            button.clicked.connect(callback)
            self.actions[action] = button
        self.setFixedHeight(CAPTION_SIZE)
        self.sync()

    def sync(self):
        flags = self.owner.windowFlags()
        right = self.width()
        for action, hint in (
            ("close", Qt.WindowType.WindowCloseButtonHint),
            ("maximize", Qt.WindowType.WindowMaximizeButtonHint),
            ("minimize", Qt.WindowType.WindowMinimizeButtonHint),
            ("help", Qt.WindowType.WindowContextHelpButtonHint),
        ):
            button = self.actions[action]
            button.setVisible(bool(flags & hint))
            if flags & hint:
                right -= CAPTION_SIZE
                button.move(right, 0)
                button.refresh_language()
        self.pin.move(right - CAPTION_SIZE, 0)
        self.pin.refresh_language()
        self.update()

    def resizeEvent(self, event):
        self.sync()

    def toggle_maximized(self):
        if self.owner.isMaximized():
            self.owner.showNormal()
        else:
            self.owner.showMaximized()

    def _show_help(self):
        from PySide6.QtWidgets import QWhatsThis
        QWhatsThis.enterWhatsThisMode()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), self.owner.palette().window().color())
        left = TITLE_INSET
        icon = self.owner.windowIcon()
        if not icon.isNull():
            icon.paint(painter, left, (CAPTION_SIZE - ICON_SIZE) // 2, ICON_SIZE, ICON_SIZE)
            left += ICON_SIZE + ICON_GAP
        painter.setPen(self.owner.palette().windowText().color())
        painter.setFont(self.title_font)
        bounds = self.rect().adjusted(left, 0, 0, 0)
        bounds.setWidth(max(0, self.pin.x() - left - ICON_GAP))
        title = painter.fontMetrics().elidedText(self.owner.windowTitle(),
                                                Qt.TextElideMode.ElideRight, bounds.width())
        painter.drawText(bounds, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, title)

    def mousePressEvent(self, event):
        handle = self.owner.windowHandle()
        if event.button() == Qt.MouseButton.LeftButton and handle is not None:
            handle.startSystemMove()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.actions["maximize"].isVisible():
            self.toggle_maximized()
