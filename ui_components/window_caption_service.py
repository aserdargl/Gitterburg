"""Install one integrated caption on each regular application window."""

import ctypes
from ctypes import wintypes

from PySide6.QtCore import QAbstractNativeEventFilter, QEvent, QObject, QPoint, QRect, Qt, QSignalBlocker
from PySide6.QtWidgets import QApplication, QDialogButtonBox, QFileDialog, QMessageBox, QSplitter, QWidget

from services.window_size_state import bind_window_size_state
from ui_components.datenburg_theme import file_picker_stylesheet
from ui_components.window_pin import CAPTION_SIZE, ICON_SIZE, TITLE_INSET, WindowCaption, set_window_pinned

WS_DLGFRAME = 0x00400000
WS_BORDER = 0x00800000
GWL_STYLE = -16
GWL_EXSTYLE = -20
SWP_FRAMECHANGED = 0x0237  # Keep size, position, activation and both z-orders.

WM_STYLECHANGING = 0x007C
WM_GETMINMAXINFO = 0x0024
WM_NCCALCSIZE = 0x0083
WM_NCHITTEST = 0x0084
WM_NCLBUTTONDBLCLK = 0x00A3
WM_NCRBUTTONUP = 0x00A5
HTCAPTION = 2
HTSYSMENU = 3
CAPTION_UPDATE_EVENTS = {
    QEvent.Type.Resize, QEvent.Type.WindowTitleChange, QEvent.Type.WindowIconChange,
    QEvent.Type.WindowActivate, QEvent.Type.WindowDeactivate, QEvent.Type.PaletteChange,
    QEvent.Type.LanguageChange,
}


class _StyleChange(ctypes.Structure):
    _fields_ = [("old", wintypes.DWORD), ("new", wintypes.DWORD)]


class _MonitorInfo(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("monitor", wintypes.RECT),
                ("work", wintypes.RECT), ("flags", wintypes.DWORD)]


class _MinMaxInfo(ctypes.Structure):
    _fields_ = [(name, wintypes.POINT) for name in (
        "reserved", "max_size", "max_position", "min_track", "max_track")]


class _WindowsCaptionFrame(QAbstractNativeEventFilter):
    """Remove the native title while keeping the HWND and native sizing frame."""

    def __init__(self):
        super().__init__()
        api = ctypes.WinDLL("user32")
        self.get_style = api.GetWindowLongW
        self.get_style.argtypes = [wintypes.HWND, ctypes.c_int]
        self.get_style.restype = wintypes.LONG
        self.set_style = api.SetWindowLongW
        self.set_style.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.LONG]
        self.set_style.restype = wintypes.LONG
        self.set_pos = api.SetWindowPos
        self.set_pos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
        self.set_pos.restype = wintypes.BOOL
        self.client_origin = api.ClientToScreen
        self.client_origin.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
        self.client_origin.restype = wintypes.BOOL
        self.default_proc = api.DefWindowProcW
        self.default_proc.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        self.default_proc.restype = wintypes.LPARAM
        self.is_iconic = api.IsIconic
        self.is_iconic.argtypes = [wintypes.HWND]
        self.is_iconic.restype = wintypes.BOOL
        self.get_dpi = api.GetDpiForWindow
        self.get_dpi.argtypes = [wintypes.HWND]
        self.get_dpi.restype = wintypes.UINT
        self.adjust_rect = api.AdjustWindowRectExForDpi
        self.adjust_rect.argtypes = [ctypes.POINTER(wintypes.RECT), wintypes.DWORD, wintypes.BOOL,
                                     wintypes.DWORD, wintypes.UINT]
        self.adjust_rect.restype = wintypes.BOOL
        self.monitor_from_window = api.MonitorFromWindow
        self.monitor_from_window.argtypes = [wintypes.HWND, wintypes.DWORD]
        self.monitor_from_window.restype = wintypes.HMONITOR
        self.get_monitor_info = api.GetMonitorInfoW
        self.get_monitor_info.argtypes = [wintypes.HMONITOR, ctypes.POINTER(_MonitorInfo)]
        self.get_monitor_info.restype = wintypes.BOOL
        self.system_menu = api.GetSystemMenu
        self.system_menu.argtypes = [wintypes.HWND, wintypes.BOOL]
        self.system_menu.restype = wintypes.HMENU
        self.popup_menu = api.TrackPopupMenu
        self.popup_menu.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int, wintypes.HWND, ctypes.c_void_p]
        self.popup_menu.restype = wintypes.UINT
        self.post_message = api.PostMessageW
        self.post_message.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        self.post_message.restype = wintypes.BOOL

    def refresh(self, window):
        handle = int(window.winId())
        style = self.get_style(handle, GWL_STYLE)
        integrated = (style & ~WS_DLGFRAME) | WS_BORDER
        if integrated != style:
            self.set_style(handle, GWL_STYLE, integrated)
            self.set_pos(handle, None, 0, 0, 0, 0, SWP_FRAMECHANGED)

    @staticmethod
    def _point(position):
        return ctypes.c_short(position).value, ctypes.c_short(position >> 16).value

    def _frame_insets(self, window, handle):
        rect = wintypes.RECT()
        style = self.get_style(handle, GWL_STYLE) | WS_DLGFRAME | WS_BORDER
        self.adjust_rect(ctypes.byref(rect), style, False, self.get_style(handle, GWL_EXSTYLE),
                         self.get_dpi(handle))
        return rect, max(0, -rect.top - round(CAPTION_SIZE * window.devicePixelRatioF()))

    def _maximize_bounds(self, window, msg):
        monitor_info = _MonitorInfo()
        monitor_info.size = ctypes.sizeof(monitor_info)
        monitor = self.monitor_from_window(msg.hWnd, 2)
        if not self.get_monitor_info(monitor, ctypes.byref(monitor_info)):
            return False
        frame, top = self._frame_insets(window, msg.hWnd)
        work, screen = monitor_info.work, monitor_info.monitor
        bounds = _MinMaxInfo.from_address(msg.lParam)
        bounds.max_position = wintypes.POINT(work.left - screen.left + frame.left,
                                             work.top - screen.top - top)
        bounds.max_size = wintypes.POINT(work.right - work.left + frame.right - frame.left,
                                         work.bottom - work.top + frame.bottom + top)
        scale = window.devicePixelRatioF()
        bounds.min_track.x = round(window.minimumWidth() * scale) + frame.right - frame.left
        bounds.min_track.y = round(window.minimumHeight() * scale) + frame.bottom + top
        bounds.max_track.x = round(window.maximumWidth() * scale) + frame.right - frame.left
        bounds.max_track.y = round(window.maximumHeight() * scale) + frame.bottom + top
        return True

    def nativeEventFilter(self, event_type, message):
        if event_type != b"windows_generic_MSG":
            return False, 0
        msg = wintypes.MSG.from_address(int(message))
        if msg.message not in {WM_STYLECHANGING, WM_GETMINMAXINFO, WM_NCCALCSIZE,
                               WM_NCHITTEST, WM_NCLBUTTONDBLCLK, WM_NCRBUTTONUP}:
            return False, 0
        window = QWidget.find(int(msg.hWnd or 0))
        caption = getattr(window, "_integrated_caption", None)
        if caption is None or window.isFullScreen() or not _eligible(window):
            return False, 0
        if msg.message == WM_STYLECHANGING and ctypes.c_int(msg.wParam).value == GWL_STYLE:
            change = _StyleChange.from_address(msg.lParam)
            change.new = (change.new & ~WS_DLGFRAME) | WS_BORDER
        elif msg.message == WM_NCCALCSIZE and msg.lParam and not self.is_iconic(msg.hWnd):
            proposed = wintypes.RECT.from_address(msg.lParam)
            top = proposed.top
            self.default_proc(msg.hWnd, msg.message, msg.wParam, msg.lParam)
            _, inset = self._frame_insets(window, msg.hWnd)
            proposed.top = top + inset
            return True, 0
        elif msg.message == WM_GETMINMAXINFO and msg.lParam:
            return self._maximize_bounds(window, msg), 0
        elif msg.message == WM_NCHITTEST and caption.isVisible() and not window.isMinimized():
            edge = self.default_proc(msg.hWnd, msg.message, msg.wParam, msg.lParam)
            if 10 <= edge <= 17 and not window.isMaximized():
                return True, edge
            origin = wintypes.POINT()
            if self.client_origin(msg.hWnd, ctypes.byref(origin)):
                x, y = self._point(msg.lParam)
                scale = window.devicePixelRatioF()
                point = QPoint(int((x - origin.x) // scale), int((y - origin.y) // scale))
                if caption.rect().contains(point) and caption.childAt(point) is None:
                    if (not window.windowIcon().isNull()
                            and QRect(TITLE_INSET, (CAPTION_SIZE - ICON_SIZE) // 2,
                                      ICON_SIZE, ICON_SIZE).contains(point)):
                        return True, HTSYSMENU
                    return True, HTCAPTION
        elif msg.message == WM_NCLBUTTONDBLCLK and msg.wParam == HTCAPTION:
            if not window.windowFlags() & Qt.WindowType.WindowMaximizeButtonHint:
                return True, 0
        elif msg.message == WM_NCRBUTTONUP and msg.wParam in (HTCAPTION, HTSYSMENU):
            menu = self.system_menu(msg.hWnd, False)
            x, y = self._point(msg.lParam)
            command = self.popup_menu(menu, 0x0102, x, y, 0, msg.hWnd, None)
            if command:
                self.post_message(msg.hWnd, 0x0112, command, 0)
            return True, 0
        return False, 0


def _eligible(window):
    if not isinstance(window, QWidget) or not window.isWindow():
        return False
    flags = window.windowFlags()
    return (window.windowType() in {Qt.WindowType.Window, Qt.WindowType.Dialog,
                                    Qt.WindowType.Tool, Qt.WindowType.Sheet}
            and not flags & Qt.WindowType.FramelessWindowHint
            and bool(flags & Qt.WindowType.WindowTitleHint))


def _storage_key(window):
    kind = type(window).__name__
    if isinstance(window, QFileDialog):
        return f"FileDialog/{window.acceptMode().name}/{window.fileMode().name}"
    if window.objectName():
        return window.objectName()
    if kind == "QDialog":
        return f"Dialog/{window.windowTitle()}" if window.windowTitle() else None
    return kind


def _prepare_file_picker(dialog):
    sidebar = dialog.findChild(QWidget, "sidebar")
    if sidebar is not None:
        sidebar.hide()
        splitter = sidebar.parentWidget()
        if isinstance(splitter, QSplitter):
            splitter.setHandleWidth(0)
    buttons = dialog.findChild(QDialogButtonBox)
    if buttons is not None:
        for button in buttons.buttons():
            button.setProperty("primary", buttons.buttonRole(button) == QDialogButtonBox.ButtonRole.AcceptRole)
    dialog.setStyleSheet(dialog.styleSheet() + file_picker_stylesheet())


class _WindowCaptionService(QObject):
    def __init__(self, app):
        super().__init__(app)
        self.native = None
        if app.platformName() == "windows":
            self.native = _WindowsCaptionFrame()
            app.installNativeEventFilter(self.native)
        app.installEventFilter(self)

    def eventFilter(self, window, event):
        kind = event.type()
        if kind == QEvent.Type.Show:
            if _eligible(window):
                self._show_caption(window)
            return False
        if kind != QEvent.Type.WindowStateChange and kind not in CAPTION_UPDATE_EVENTS:
            return False
        if not isinstance(window, QWidget) or not window.isWindow():
            return False
        caption = vars(window).get("_integrated_caption")
        if caption is None:
            return False
        if kind in CAPTION_UPDATE_EVENTS:
            caption.resize(window.width(), CAPTION_SIZE)
            caption.sync()
        elif kind == QEvent.Type.WindowStateChange:
            self._refresh(window, caption)
        return False

    def _show_caption(self, window):
        caption = getattr(window, "_integrated_caption", None)
        topmost_hint = bool(window.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
        if caption is None:
            if isinstance(window, QFileDialog):
                _prepare_file_picker(window)
            if not isinstance(window, QMessageBox) and window.minimumSize() != window.maximumSize():
                key = _storage_key(window)
                if key:
                    bind_window_size_state(window, key)
            caption = WindowCaption(window)
            window._integrated_caption = caption
            window.window_pin_button = caption.pin
            caption.base_margins = window.contentsMargins()
            with QSignalBlocker(caption.pin):
                caption.pin.setChecked(topmost_hint)
        elif self.native is not None and (caption.pin.isChecked() or topmost_hint):
            set_window_pinned(window, caption.pin.isChecked())
        self._refresh(window, caption)

    def _refresh(self, window, caption):
        if not _eligible(window):
            caption.hide()
            return
        fullscreen = window.isFullScreen()
        margins = caption.base_margins
        top = margins.top() + (0 if fullscreen else CAPTION_SIZE)
        window.setContentsMargins(margins.left(), top, margins.right(), margins.bottom())
        if not fullscreen and self.native is not None:
            self.native.refresh(window)
        caption.resize(window.width(), CAPTION_SIZE)
        caption.sync()
        caption.setVisible(not fullscreen and not window.isMinimized())
        caption.raise_()


def install_window_captions(app):
    """Install the window policy before any primary or secondary Qt window opens."""
    if not isinstance(app, QApplication) or hasattr(app, "_window_caption_service"):
        return
    if app.platformName() not in {"windows", "offscreen", "minimal"}:
        return
    # Operating-system file pickers cannot host application-owned actions.
    app.setAttribute(Qt.ApplicationAttribute.AA_DontUseNativeDialogs)
    app._window_caption_service = _WindowCaptionService(app)
