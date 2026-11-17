"""A compact, reversible always-on-top control for the main window."""

import ctypes
import sys
from ctypes import wintypes

from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton

from constants import C_BTN_RED


def set_window_pinned(window, enabled: bool) -> bool:
    """Keep the Windows HWND intact so native preview widgets survive toggles."""
    if sys.platform == "win32":
        set_position = ctypes.WinDLL("user32", use_last_error=True).SetWindowPos
        set_position.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int,
                                 ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
        set_position.restype = wintypes.BOOL
        # SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE | SWP_NOOWNERZORDER
        changed = bool(set_position(int(window.winId()), -1 if enabled else -2,
                                    0, 0, 0, 0, 0x0013 | 0x0200))
        caption = getattr(window, "_caption_pin_controller", None)
        if changed and caption is not None:
            set_window_pinned(caption.button, enabled)
        return changed
    visible = window.isVisible()
    state = window.windowState()
    window.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, enabled)
    window.setWindowState(state)
    if visible:
        window.show()
    return True


class WindowPinButton(QAbstractButton):
    """Draw an upright active pin and a tilted inactive pin in a fixed slot."""

    def __init__(self, window):
        super().__init__(window)
        self.owner = window
        self.setObjectName("WindowPinButton")
        self.setCheckable(True)
        self.setFixedSize(25, 25)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.toggled.connect(self._toggle_pin)
        self.refresh_language()

    def _toggle_pin(self, enabled):
        if not set_window_pinned(self.owner, enabled):
            self.blockSignals(True)
            self.setChecked(not enabled)
            self.blockSignals(False)
        self.refresh_language()

    def refresh_language(self):
        turkish = getattr(self.owner, "current_language", "EN") == "TR"
        if turkish:
            text = "Sabitlemeyi kaldir" if self.isChecked() else "Her zaman ustte tut"
        else:
            text = "Unpin window" if self.isChecked() else "Always on top"
        self.setToolTip(text)
        self.setAccessibleName(text)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        # An almost transparent surface keeps the complete click target while
        # allowing the actual native caption color to show through.
        background = QColor(0, 0, 0, 1) if self.isWindow() else self.palette().window().color()
        painter.fillRect(self.rect(), background)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.translate(self.rect().center())
        if not self.isChecked():
            painter.rotate(-35)
        color = self.palette().buttonText().color()
        if self.isChecked() or self.underMouse():
            color = QColor(C_BTN_RED)
        painter.setPen(QPen(color, 1.5 if self.isChecked() or self.underMouse() else 1))
        path = QPainterPath(QPointF(-2.5, -4.5))
        for x, y in ((2.5, -4.5), (1.5, -3.5), (1.5, -1), (3, 1.5),
                     (-3, 1.5), (-1.5, -1), (-1.5, -3.5)):
            path.lineTo(x, y)
        path.closeSubpath()
        painter.drawPath(path)
        painter.drawLine(QPointF(0, 1.5), QPointF(0, 5.5))

    def enterEvent(self, event):
        super().enterEvent(event)
        self.update()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.update()


class _CaptionPinController(QObject):
    """Place an owned tool window in the native caption, before minimize."""

    def __init__(self, window, button):
        super().__init__(window)
        self.window = window
        self.button = button
        self._styled_handle = None
        self._refresh_timer = QTimer(self)
        self._refresh_timer.setSingleShot(True)
        self._refresh_timer.timeout.connect(self.sync)
        button.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                              | Qt.WindowType.WindowDoesNotAcceptFocus
                              | Qt.WindowType.NoDropShadowWindowHint)
        button.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        button.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        window.installEventFilter(self)

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Type.Hide, QEvent.Type.Close):
            self._refresh_timer.stop()
            self.button.hide()
        elif event.type() in (QEvent.Type.Show, QEvent.Type.Move, QEvent.Type.Resize,
                              QEvent.Type.WindowStateChange, QEvent.Type.ActivationChange,
                              QEvent.Type.WinIdChange, QEvent.Type.DevicePixelRatioChange):
            self._refresh_timer.start(0)
        return False

    def sync(self):
        window = self.window
        if not window.isVisible() or window.isMinimized():
            self.button.hide()
            return
        user32 = ctypes.WinDLL("user32")
        dwm = ctypes.WinDLL("dwmapi")
        user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
        dwm.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD,
                                             ctypes.c_void_p, wintypes.DWORD]
        dwm.DwmGetWindowAttribute.restype = ctypes.c_long
        handle = int(window.winId())
        caption, frame, client = wintypes.RECT(), wintypes.RECT(), wintypes.POINT()
        if (dwm.DwmGetWindowAttribute(handle, 5, ctypes.byref(caption), ctypes.sizeof(caption))
                or not user32.GetWindowRect(handle, ctypes.byref(frame))
                or not user32.ClientToScreen(handle, ctypes.byref(client))
                or caption.bottom <= caption.top):
            self.button.hide()
            return
        ratio = window.devicePixelRatioF()
        height = round((caption.bottom - caption.top) / ratio)
        self.button.setFixedSize(25, height)
        offset = QPoint(round((frame.left + caption.left - client.x) / ratio) - 25,
                        round((frame.top + caption.top - client.y) / ratio))
        self.button.move(window.mapToGlobal(offset))
        self.button.show()
        button_handle = int(self.button.winId())
        if button_handle != self._styled_handle:
            # Apply after Show: Windows assigns the tool's DWM decoration
            # during creation. This surface must have no frame or shadow.
            dwm.DwmSetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD,
                                                 ctypes.c_void_p, wintypes.DWORD]
            for attribute, value in ((2, 1), (33, 1), (34, 0xFFFFFFFE)):
                setting = wintypes.DWORD(value)
                dwm.DwmSetWindowAttribute(button_handle, attribute,
                                          ctypes.byref(setting), ctypes.sizeof(setting))
            self._styled_handle = button_handle


def install_window_pin(window):
    """Use the native Windows caption; other platforms use the command bar."""
    button = WindowPinButton(window)
    window.window_pin_button = button
    if sys.platform == "win32":
        window._caption_pin_controller = _CaptionPinController(window, button)
