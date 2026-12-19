import os

import numpy as np
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from services.anatomy_motion import INDEX
from source_behavior_fixtures import behavior_window, select_mode  # noqa: F401
from ui_components.anatomy_picker import intersects_box


def test_triangle_overlap_without_inside_vertices():
    faces = np.array([[0, 1, 2]])
    x = np.array([-3., 3., 0.])
    assert intersects_box(x, np.array([.5, .5, 3.]), faces, 1, 1)
    assert intersects_box(x, np.array([-2., -2., 3.]), faces, 0, 0)
    assert not intersects_box(np.array([0., 3., 3.]), np.array([3., 0., 3.]), faces, 1, 1)


def test_drag_selection_zoom_and_cancel(window):
    select_mode(window, "regions", "Region Studio")
    window.current_language = "TR"
    window.apply_language()
    panel = window.anatomy_panel
    panel.pick.click()
    picker = panel.picker
    canvas = picker.canvas

    def scroll(point, delta):
        event = QWheelEvent(point, canvas.mapToGlobal(point), QPoint(), QPoint(0, delta),
                            Qt.NoButton, Qt.NoModifier, Qt.ScrollUpdate, False)
        QApplication.sendEvent(canvas, event)
        assert event.isAccepted()

    for width, height in ((1120, 700), (1360, 880)):
        window.resize(width, height)
        QTest.qWait(100)
        picker.clear.click()
        canvas.fit()
        knee = next(pos for k, pos, _ in canvas.markers() if k == "Knee.l")
        scroll(knee, 360)
        assert canvas.zoom > 2
        same = next(pos for k, pos, _ in canvas.markers() if k == "Knee.l")
        assert (same-knee).manhattanLength() < .001
        before = QPointF(canvas.offset)
        a, b = knee.toPoint()+QPoint(24, 32), knee.toPoint()-QPoint(24, 32)
        QTest.mouseClick(canvas, Qt.LeftButton, Qt.ControlModifier, knee.toPoint())
        assert set(picker.chosen) == {"Knee.l"}
        QTest.mousePress(canvas, Qt.LeftButton, Qt.ControlModifier, a)
        QTest.mouseMove(canvas, b)
        assert canvas.box.contains(knee)
        if path := os.getenv("ANATOMY_IMAGE"):
            QTest.qWait(80)
            window.grab().save(f"{path}-box{width}.png")
        QTest.mouseRelease(canvas, Qt.LeftButton, Qt.NoModifier, b)
        assert canvas.offset == before and canvas.box is None
        assert {"Knee.l", INDEX["Tibia.l"], INDEX["Femur.l"], INDEX["Patella.l"]} <= picker.chosen.keys()
        assert "Knee.r" not in picker.chosen
        saved = set(picker.chosen)
        QTest.mousePress(canvas, Qt.LeftButton, Qt.ControlModifier, b)
        QTest.mouseMove(canvas, a)
        QTest.keyClick(canvas, Qt.Key_Escape)
        QTest.mouseRelease(canvas, Qt.LeftButton, Qt.NoModifier, a)
        assert set(picker.chosen) == saved and canvas.isVisible()
        scroll(knee, -480)
        assert canvas.zoom == 1 and canvas.offset == QPointF()
    picker.clear.click()
    picker.oblique.click()
    picker.dots.click()
    canvas.select_area(canvas.bounds(0))
    assert INDEX["Femur.l"] in picker.chosen and all(isinstance(k, int) for k in picker.chosen)
    assert not window.region_studio_project.regions
    picker.back.click()
