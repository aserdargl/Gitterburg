"""Qt Widgets operations with a compatible PySide fallback."""

from __future__ import annotations

import ctypes
from functools import cache
import logging
from pathlib import Path
import sys
import sysconfig

from PySide6.QtCore import qVersion
from PySide6.QtWidgets import QFileDialog, QMainWindow, QSizePolicy, QStackedWidget, QTabBar, QVBoxLayout, QWidget
from shiboken6 import getCppPointer, wrapInstance


_LIBRARY_NAME = "gitterburg_qt_widgets.dll"
_WORKBENCH_ABI = 1
_LOG = logging.getLogger(__name__)


def native_workbench_library_path() -> Path:
    return Path(getattr(sys, "_MEIPASS", sysconfig.get_path("platlib"))) / _LIBRARY_NAME


@cache
def _native_workbench() -> ctypes.PyDLL | None:
    if sys.platform != "win32":
        return None
    return load_native_workbench(native_workbench_library_path())


def load_native_workbench(library_path: Path) -> ctypes.PyDLL | None:
    """Load the DLL only when its ABI and Qt version match the running PySide."""
    if not library_path.is_file():
        return None
    try:
        library = ctypes.PyDLL(str(library_path))
        library.gitterburg_widgets_abi.argtypes = []
        library.gitterburg_widgets_abi.restype = ctypes.c_int
        library.gitterburg_widgets_qt_version.argtypes = []
        library.gitterburg_widgets_qt_version.restype = ctypes.c_char_p
        if (
            library.gitterburg_widgets_abi() != _WORKBENCH_ABI
            or library.gitterburg_widgets_qt_version() != qVersion().encode("ascii")
        ):
            _LOG.warning("Native Qt Widgets library does not match this application's Qt version.")
            return None

        pointer, integer, boolean = ctypes.c_void_p, ctypes.c_int, ctypes.c_bool
        strings = ctypes.POINTER(ctypes.c_wchar_p)
        library.gitterburg_build_workbench.argtypes = [pointer, integer, integer]
        library.gitterburg_build_workbench.restype = boolean
        library.gitterburg_create_mode_stack.argtypes = [pointer, integer]
        library.gitterburg_create_mode_stack.restype = pointer
        library.gitterburg_install_mode_page.argtypes = [pointer, pointer, integer, boolean]
        library.gitterburg_install_mode_page.restype = boolean
        library.gitterburg_set_tabs.argtypes = [pointer, strings, strings, integer, ctypes.c_wchar_p]
        library.gitterburg_set_tabs.restype = None
        add_locations = getattr(library, "gitterburg_add_file_picker_locations", None)
        if add_locations is not None:
            add_locations.argtypes = [pointer, ctypes.c_wchar_p, strings, strings, integer]
            add_locations.restype = boolean
        apply_form_size = getattr(library, "gitterburg_apply_default_form_size", None)
        if apply_form_size is not None:
            apply_form_size.argtypes = [pointer, integer, integer]
            apply_form_size.restype = None
        return library
    except (AttributeError, OSError) as error:
        _LOG.warning("Could not load the native Qt Widgets library: %s", error)
        return None


def add_native_file_picker_locations(
    dialog: QFileDialog, title: str, locations: list[tuple[str, str]],
) -> bool:
    add_locations = getattr(_native_workbench(), "gitterburg_add_file_picker_locations", None)
    if add_locations is None:
        return False
    string_array = ctypes.c_wchar_p * len(locations)
    labels = string_array(*(label for label, _ in locations))
    urls = string_array(*(url for _, url in locations))
    return add_locations(getCppPointer(dialog)[0], title, labels, urls, len(locations))


def apply_native_form_size(widget: QWidget, width: int, height: int) -> bool:
    apply_form_size = getattr(_native_workbench(), "gitterburg_apply_default_form_size", None)
    if apply_form_size is None:
        return False
    apply_form_size(getCppPointer(widget)[0], width, height)
    return True


def build_main_layout(window: QMainWindow, margin: int, spacing: int) -> QVBoxLayout:
    native = _native_workbench()
    if native is not None and native.gitterburg_build_workbench(getCppPointer(window)[0], margin, spacing):
        return window.centralWidget().layout()

    central = QWidget()
    window.setCentralWidget(central)
    layout = QVBoxLayout(central)
    layout.setContentsMargins(margin, margin, margin, margin)
    layout.setSpacing(spacing)
    return layout


def create_mode_stack(parent: QWidget, page_count: int) -> QStackedWidget:
    native = _native_workbench()
    if native is not None:
        stack_pointer = native.gitterburg_create_mode_stack(getCppPointer(parent)[0], page_count)
        if stack_pointer:
            stack = wrapInstance(stack_pointer, QStackedWidget)
            if page_count == 0 and stack.sizePolicy().horizontalPolicy() == QSizePolicy.Policy.Ignored:
                # Older libraries applied the lazy-mode policy to empty stacks too.
                stack.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
            return stack

    stack = QStackedWidget(parent)
    if page_count > 0:
        stack.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
    for _ in range(page_count):
        stack.addWidget(QWidget())
    return stack


def install_mode_page(stack: QStackedWidget, index: int, page: QWidget, select: bool) -> None:
    # replaceWidget can queue a show even when the user has already left this tab.
    # An explicit hide lets the stack show the page on its next selection.
    if not select and stack.currentIndex() != index:
        page.hide()
    native = _native_workbench()
    if native is not None:
        # Transfer ownership through PySide before C++ inserts the page into the layout.
        if page.parentWidget() is not stack:
            page.setParent(stack)
        if native.gitterburg_install_mode_page(getCppPointer(stack)[0], getCppPointer(page)[0], index, select):
            return

    placeholder = stack.widget(index)
    replaced = stack.layout().replaceWidget(placeholder, page)
    assert replaced is not None
    placeholder.hide()
    placeholder.deleteLater()
    if select:
        stack.setCurrentIndex(index)
    page.setGeometry(stack.contentsRect())
    page.updateGeometry()
    stack.updateGeometry()


def set_tab_entries(bar: QTabBar, entries: list[tuple[str, str]], selected: str | None = None) -> None:
    native = _native_workbench()
    if native is not None:
        string_array = ctypes.c_wchar_p * len(entries)
        ids = string_array(*(tab_id for tab_id, _ in entries))
        labels = string_array(*(label for _, label in entries))
        native.gitterburg_set_tabs(getCppPointer(bar)[0], ids, labels, len(entries), selected)
        return

    blocked = bar.blockSignals(True)
    try:
        while bar.count():
            bar.removeTab(0)
        for tab_id, label in entries:
            bar.setTabData(bar.addTab(label), tab_id)
        if selected is not None:
            index = next((index for index, (tab_id, _) in enumerate(entries) if tab_id == selected), -1)
            bar.setCurrentIndex(index)
    finally:
        bar.blockSignals(blocked)
