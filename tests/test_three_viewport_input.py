"""Verify the first left drag reaches the native interactor from the WebGL overlay."""

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton, QWidget

from ui_components.three_viewport import _ViewportPointerSurface


def test_first_left_drag_reaches_interactor_while_toggle_has_focus():
    app = QApplication.instance() or QApplication([])
    gestures = []
    updates = []

    class Interactor(QWidget):
        def mousePressEvent(self, event):
            gestures.append(("press", event.button(), event.position().toPoint()))

        def mouseMoveEvent(self, event):
            if event.buttons():
                gestures.append(("move", event.buttons(), event.position().toPoint()))

        def mouseReleaseEvent(self, event):
            gestures.append(("release", event.button(), event.position().toPoint()))

    window = QWidget()
    window.resize(320, 200)
    interactor = Interactor(window)
    interactor.setGeometry(0, 40, 320, 160)
    interactor.setFocusPolicy(Qt.FocusPolicy.WheelFocus)
    toggle = QPushButton("Three.js", window)
    web_surface = QWidget(window)
    web_surface.setGeometry(interactor.geometry())
    pointer = _ViewportPointerSurface(interactor, web_surface, lambda: updates.append(True))
    toggle.clicked.connect(pointer.show)
    window.show()
    try:
        QTest.mouseClick(toggle, Qt.MouseButton.LeftButton)
        app.processEvents()
        assert toggle.hasFocus()
        start = QPoint(75, 65)
        stop = start + QPoint(50, 20)
        handle = window.windowHandle()
        QTest.mousePress(handle, Qt.MouseButton.LeftButton, pos=pointer.mapTo(window, start))
        QTest.mouseMove(handle, pointer.mapTo(window, stop))
        QTest.mouseRelease(handle, Qt.MouseButton.LeftButton, pos=pointer.mapTo(window, stop))

        assert interactor.hasFocus()
        assert gestures == [
            ("press", Qt.MouseButton.LeftButton, start),
            ("move", Qt.MouseButton.LeftButton, stop),
            ("release", Qt.MouseButton.LeftButton, stop),
        ]
        assert updates
    finally:
        window.close()
