"""Replace lazy pages without briefly activating another mode."""
from types import SimpleNamespace

import pytest
from PySide6.QtTest import QSignalSpy
from PySide6.QtWidgets import QStackedWidget, QWidget

from ui_components.main_window_layout import MainWindowLayoutMixin
from ui_components import native_workbench


@pytest.mark.parametrize("fallback", [False, True])
@pytest.mark.parametrize("selected", [0, 1])
def test_lazy_page_replacement_preserves_current_index(qt_application, monkeypatch, selected, fallback):
    if fallback:
        monkeypatch.setattr(native_workbench, "_native_workbench", lambda: None)
    stack = QStackedWidget()
    original = [QWidget() for _ in range(3)]
    for widget in original:
        stack.addWidget(widget)
    stack.setCurrentIndex(selected)
    stack.show()
    qt_application.processEvents()
    changes = QSignalSpy(stack.currentChanged)
    replacement = QWidget(stack)
    host = SimpleNamespace(stacked_widget=stack, _created_mode_pages=set())
    MainWindowLayoutMixin._install_mode_page(host, "Gradient", 1, replacement, select=False)
    assert stack.currentIndex() == selected
    assert stack.currentWidget() is (replacement if selected == 1 else original[selected])
    assert changes.count() == 0
    assert stack.count() == 3
    assert host._created_mode_pages == {"Gradient"}
    qt_application.processEvents()
    assert [i for i in range(stack.count()) if stack.widget(i).isVisible()] == [selected]
    stack.setCurrentIndex(1)
    assert replacement.isVisible()
    assert not original[0].isVisible()
    stack.close()
    stack.deleteLater()
