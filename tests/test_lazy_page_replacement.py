"""Replace lazy pages without briefly activating another mode."""
from types import SimpleNamespace

import pytest
from PySide6.QtTest import QSignalSpy
from PySide6.QtWidgets import QStackedWidget, QWidget

from ui_components.main_window_layout import MainWindowLayoutMixin


@pytest.mark.parametrize("selected", [0, 1])
def test_lazy_page_replacement_preserves_current_index(qt_application, selected):
    stack = QStackedWidget()
    original = [QWidget() for _ in range(3)]
    for widget in original:
        stack.addWidget(widget)
    stack.setCurrentIndex(selected)
    changes = QSignalSpy(stack.currentChanged)
    replacement = QWidget(stack)
    host = SimpleNamespace(stacked_widget=stack, _created_mode_pages=set())
    MainWindowLayoutMixin._install_mode_page(host, "Gradient", 1, replacement, select=False)
    assert stack.currentIndex() == selected
    assert stack.currentWidget() is (replacement if selected == 1 else original[selected])
    assert changes.count() == 0
    assert stack.count() == 3
    assert host._created_mode_pages == {"Gradient"}
    stack.deleteLater()
