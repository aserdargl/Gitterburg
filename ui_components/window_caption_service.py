"""Install one integrated caption on each regular application window."""

import ctypes
import sys
from ctypes import wintypes
from functools import cache

from shiboken6 import createdByPython, isValid

from PySide6.QtCore import QAbstractNativeEventFilter, QEvent, QObject, QPoint, Qt, QSignalBlocker, QTimer
from PySide6.QtWidgets import QApplication, QDialogButtonBox, QFileDialog, QMessageBox, QSplitter, QStyle, QWidget

from services.window_size_state import bind_window_size_state
from services.file_dialog_history import FilePickerNavigation
from ui_components.datenburg_theme import file_picker_stylesheet
from ui_components.file_picker_locations import add_file_picker_locations
from ui_components.window_icon import set_square_window_icon
from ui_components.window_pin import WindowCaption, set_window_pinned

WS_CAPTION = 0x00C00000
WS_THICKFRAME = 0x00040000
WS_EX_WINDOWEDGE = 0x00000100
WS_EX_FRAME_EDGES = 0x00020201 | WS_EX_WINDOWEDGE  # Modal, client, static and window edges.
GWL_STYLE = -16
GWL_EXSTYLE = -20
SWP_FRAMECHANGED = 0x0237  # Keep size, position, activation and both z-orders.
RESIZE_GRIP = 4

WM_STYLECHANGING = 0x007C
WM_NCDESTROY = 0x0082
WM_GETMINMAXINFO = 0x0024
WM_NCCALCSIZE = 0x0083
WM_NCHITTEST = 0x0084
WM_NCPAINT = 0x0085
WM_NCACTIVATE = 0x0086
WM_NCLBUTTONDBLCLK = 0x00A3
WM_NCRBUTTONUP = 0x00A5
HTCLIENT = 1
HTCAPTION = 2
HTSYSMENU = 3
RESIZE_EDGES = {
    (-1, -1): 13, (0, -1): 12, (1, -1): 14,
    (-1, 0): 10, (1, 0): 11,
    (-1, 1): 16, (0, 1): 15, (1, 1): 17,
}
RESIZE_CORNERS = {13, 14, 16, 17}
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


class _DwmMargins(ctypes.Structure):
    _fields_ = [(name, ctypes.c_int) for name in ("left", "right", "top", "bottom")]


def _integrated_style(index, style):
    if index == GWL_STYLE:
        return style & ~WS_CAPTION
    if index == GWL_EXSTYLE:
        return style & ~WS_EX_FRAME_EDGES
    return style


@cache
def _frame_subclass():
    """Keep Qt style writes and native repaints from restoring Windows chrome."""
    api = ctypes.WinDLL("comctl32")
    args = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
    callback_type = ctypes.WINFUNCTYPE(wintypes.LPARAM, *args, ctypes.c_size_t, ctypes.c_size_t)
    subclass_args = (wintypes.HWND, callback_type, ctypes.c_size_t)
    api.SetWindowSubclass.argtypes = (*subclass_args, ctypes.c_size_t)
    api.RemoveWindowSubclass.argtypes = subclass_args
    api.SetWindowSubclass.restype = api.RemoveWindowSubclass.restype = wintypes.BOOL
    api.DefSubclassProc.argtypes = args
    api.DefSubclassProc.restype = wintypes.LPARAM

    @callback_type
    def procedure(hwnd, message, wparam, lparam, subclass_id, _data):
        if message == WM_NCPAINT:
            return 0
        if message == WM_NCACTIVATE:
            lparam = -1  # Retain activation without repainting the frame.
        elif message == WM_STYLECHANGING and lparam:
            change = _StyleChange.from_address(lparam)
            change.new = _integrated_style(ctypes.c_int(wparam).value, change.new)
        elif message == WM_NCDESTROY:
            api.RemoveWindowSubclass(hwnd, procedure, subclass_id)
        return api.DefSubclassProc(hwnd, message, wparam, lparam)

    return api.SetWindowSubclass, procedure


class _WindowsCaptionFrame(QAbstractNativeEventFilter):
    """Let Qt paint the full HWND while Windows handles frame gestures."""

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
        self.is_zoomed = api.IsZoomed
        self.is_zoomed.argtypes = [wintypes.HWND]
        self.is_zoomed.restype = wintypes.BOOL
        self.get_dpi = api.GetDpiForWindow
        self.get_dpi.argtypes = [wintypes.HWND]
        self.get_dpi.restype = wintypes.UINT
        self.get_window_rect = api.GetWindowRect
        self.get_window_rect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        self.get_window_rect.restype = wintypes.BOOL
        self.monitor_from_window = api.MonitorFromWindow
        self.monitor_from_window.argtypes = [wintypes.HWND, wintypes.DWORD]
        self.monitor_from_window.restype = wintypes.HMONITOR
        self.monitor_from_rect = api.MonitorFromRect
        self.monitor_from_rect.argtypes = [ctypes.POINTER(wintypes.RECT), wintypes.DWORD]
        self.monitor_from_rect.restype = wintypes.HMONITOR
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

        dwm = ctypes.WinDLL("dwmapi")
        self.set_dwm_attribute = dwm.DwmSetWindowAttribute
        self.set_dwm_attribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
        self.set_dwm_attribute.restype = ctypes.c_long
        self.extend_dwm_frame = dwm.DwmExtendFrameIntoClientArea
        self.extend_dwm_frame.argtypes = [wintypes.HWND, ctypes.POINTER(_DwmMargins)]
        self.extend_dwm_frame.restype = ctypes.c_long
        self.rounded = sys.getwindowsversion().build >= 22000

    def refresh(self, window):
        handle = int(window.winId())
        if getattr(window, "_caption_hwnd", None) == handle:
            return
        window._caption_hwnd = handle
        install, procedure = _frame_subclass()
        install(handle, procedure, 1, 0)
        for index in (GWL_STYLE, GWL_EXSTYLE):
            style = self.get_style(handle, index)
            integrated = _integrated_style(index, style)
            if integrated != style:
                self.set_style(handle, index, integrated)
        self.set_pos(handle, None, 0, 0, 0, 0, SWP_FRAMECHANGED)
        # The compositor paints the shadow. Qt paints the outline.
        for attribute, value in ((34, 0xFFFFFFFE), (2, 2)):  # Border color: none; NC rendering: enabled.
            setting = wintypes.DWORD(value)
            self.set_dwm_attribute(handle, attribute, ctypes.byref(setting), ctypes.sizeof(setting))
        self.extend_dwm_frame(handle, ctypes.byref(_DwmMargins(0, 0, 0, 1)))

    @staticmethod
    def _point(position):
        return ctypes.c_short(position).value, ctypes.c_short(position >> 16).value

    def _monitor_info(self, monitor):
        monitor_info = _MonitorInfo()
        monitor_info.size = ctypes.sizeof(monitor_info)
        if self.get_monitor_info(monitor, ctypes.byref(monitor_info)):
            return monitor_info
        return None

    def _maximize_bounds(self, window, msg):
        monitor_info = self._monitor_info(self.monitor_from_window(msg.hWnd, 2))
        if monitor_info is None:
            return False
        work, screen = monitor_info.work, monitor_info.monitor
        bounds = _MinMaxInfo.from_address(msg.lParam)
        bounds.max_position = wintypes.POINT(work.left - screen.left, work.top - screen.top)
        bounds.max_size = wintypes.POINT(work.right - work.left, work.bottom - work.top)
        scale = window.devicePixelRatioF()
        bounds.min_track.x = max(bounds.min_track.x, round(window.minimumWidth() * scale))
        bounds.min_track.y = max(bounds.min_track.y, round(window.minimumHeight() * scale))
        bounds.max_track.x = min(bounds.max_track.x, round(window.maximumWidth() * scale))
        bounds.max_track.y = min(bounds.max_track.y, round(window.maximumHeight() * scale))
        return True

    def _resize_edge(self, handle, x, y):
        if self.is_zoomed(handle) or not self.get_style(handle, GWL_STYLE) & WS_THICKFRAME:
            return None
        frame = wintypes.RECT()
        if (not self.get_window_rect(handle, ctypes.byref(frame))
                or not (frame.left <= x < frame.right and frame.top <= y < frame.bottom)):
            return None
        grip = max(1, round(RESIZE_GRIP * self.get_dpi(handle) / 96))
        horizontal = int(x >= frame.right - grip) - int(x < frame.left + grip)
        vertical = int(y >= frame.bottom - grip) - int(y < frame.top + grip)
        return RESIZE_EDGES.get((horizontal, vertical))

    def _hit_test(self, window, caption, msg):
        origin = wintypes.POINT()
        if not self.client_origin(msg.hWnd, ctypes.byref(origin)):
            return HTCLIENT
        x, y = self._point(msg.lParam)
        scale = window.devicePixelRatioF()
        point = QPoint(int((x - origin.x) // scale), int((y - origin.y) // scale))
        on_title = caption.rect().contains(point)
        over_control = on_title and caption.childAt(point) is not None
        edge = self._resize_edge(msg.hWnd, x, y) if window.minimumSize() != window.maximumSize() else None
        if edge is not None and (edge in RESIZE_CORNERS or not over_control):
            return edge
        if not on_title or over_control:
            return HTCLIENT
        if not window.windowIcon().isNull() and caption.icon_rect().contains(point):
            return HTSYSMENU
        return HTCAPTION

    def nativeEventFilter(self, event_type, message):
        if event_type != b"windows_generic_MSG":
            return False, 0
        msg = wintypes.MSG.from_address(int(message))
        if msg.message not in {WM_GETMINMAXINFO, WM_NCCALCSIZE,
                               WM_NCHITTEST, WM_NCLBUTTONDBLCLK, WM_NCRBUTTONUP}:
            return False, 0
        window = QWidget.find(int(msg.hWnd or 0))
        caption = getattr(window, "_integrated_caption", None)
        if caption is None or not isValid(caption) or window.isFullScreen() or not _eligible(window):
            return False, 0
        if msg.message == WM_NCCALCSIZE and msg.lParam:
            if self.is_iconic(msg.hWnd):
                return True, self.default_proc(msg.hWnd, msg.message, msg.wParam, msg.lParam)
            if self.is_zoomed(msg.hWnd):
                proposed = wintypes.RECT.from_address(msg.lParam)
                monitor = self._monitor_info(self.monitor_from_rect(ctypes.byref(proposed), 2))
                if monitor is not None:
                    work = monitor.work
                    proposed.left = max(proposed.left, work.left)
                    proposed.top = max(proposed.top, work.top)
                    proposed.right = min(proposed.right, work.right)
                    proposed.bottom = min(proposed.bottom, work.bottom)
            return True, 0
        elif msg.message == WM_GETMINMAXINFO and msg.lParam:
            return self._maximize_bounds(window, msg), 0
        elif msg.message == WM_NCHITTEST and caption.isVisible() and not window.isMinimized():
            return True, self._hit_test(window, caption, msg)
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
    add_file_picker_locations(dialog)
    # Complete picker preparation for PySide and older Qt Widgets libraries.
    sidebar = dialog.findChild(QWidget, "sidebar")
    if sidebar is not None:
        if not sidebar.isHidden():
            sidebar.hide()
        splitter = sidebar.parentWidget()
        if isinstance(splitter, QSplitter) and splitter.handleWidth() != 0:
            splitter.setHandleWidth(0)
    buttons = dialog.findChild(QDialogButtonBox)
    if buttons is not None:
        for button in buttons.buttons():
            primary = buttons.buttonRole(button) == QDialogButtonBox.ButtonRole.AcceptRole
            if button.property("primary") is not primary:
                button.setProperty("primary", primary)
    dialog.setStyleSheet(dialog.styleSheet() + file_picker_stylesheet())
    dialog._file_picker_navigation = FilePickerNavigation(dialog)


class _WindowCaptionService(QObject):
    def __init__(self, app):
        super().__init__(app)
        self._qt_owned_windows = {}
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
        if kind not in {QEvent.Type.WindowStateChange, QEvent.Type.WinIdChange} and kind not in CAPTION_UPDATE_EVENTS:
            return False
        if not isinstance(window, QWidget) or not window.isWindow():
            return False
        caption = vars(window).get("_integrated_caption")
        # Qt may send deactivation after it has destroyed the child caption.
        if caption is None or not isValid(caption):
            return False
        if kind == QEvent.Type.WinIdChange:
            QTimer.singleShot(0, caption, lambda: self._refresh_visible(window, caption))
            return False
        if kind in CAPTION_UPDATE_EVENTS:
            if kind == QEvent.Type.WindowIconChange:
                set_square_window_icon(window)
            self._sync_widgets(window, caption)
        elif kind == QEvent.Type.WindowStateChange:
            self._refresh(window, caption)
        return False

    def _refresh_visible(self, window, caption):
        if isValid(window) and window.isVisible():
            self._refresh(window, caption)
            if self.native is not None and _eligible(window) and caption.pin.isChecked():
                set_window_pinned(window, True)

    def _show_caption(self, window):
        caption = getattr(window, "_integrated_caption", None)
        icon = window.windowIcon()
        if icon.isNull():
            icon = window.style().standardIcon(QStyle.StandardPixmap.SP_FileIcon)
        set_square_window_icon(window, icon)
        topmost_hint = bool(window.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
        if caption is None:
            if not createdByPython(window):
                # Static Qt pickers own the C++ window but not its Python wrapper.
                key = id(window)
                self._qt_owned_windows[key] = window
                window.destroyed.connect(lambda: self._qt_owned_windows.pop(key, None))
            if isinstance(window, QFileDialog):
                _prepare_file_picker(window)
            if not isinstance(window, QMessageBox) and window.minimumSize() != window.maximumSize():
                key = _storage_key(window)
                if key:
                    bind_window_size_state(window, key)
            caption = WindowCaption(window, rounded=self.native is not None and self.native.rounded)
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
            caption.outline.hide()
            return
        fullscreen = window.isFullScreen()
        margins = caption.base_margins
        top = margins.top() + (0 if fullscreen else caption.height())
        window.setContentsMargins(margins.left(), top, margins.right(), margins.bottom())
        if self.native is not None:
            if fullscreen:
                window._caption_hwnd = None
            else:
                self.native.refresh(window)
        self._sync_widgets(window, caption)

    @staticmethod
    def _sync_widgets(window, caption):
        visible = _eligible(window) and not (window.isFullScreen() or window.isMinimized())
        caption.resize(window.width(), caption.height())
        caption.sync()
        caption.setVisible(visible)
        caption.raise_()
        caption.outline.setGeometry(window.rect())
        caption.outline.setVisible(visible and not window.isMaximized())
        caption.outline.raise_()


def install_window_captions(app):
    """Install the window policy before any primary or secondary Qt window opens."""
    if not isinstance(app, QApplication) or hasattr(app, "_window_caption_service"):
        return
    if app.platformName() not in {"windows", "offscreen", "minimal"}:
        return
    # Operating-system file pickers cannot host application-owned actions.
    app.setAttribute(Qt.ApplicationAttribute.AA_DontUseNativeDialogs)
    app._window_caption_service = _WindowCaptionService(app)
