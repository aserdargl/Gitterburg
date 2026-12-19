"""Profile canvas gestures, mirrored sections and history in the real inspector."""
import json
import os

import numpy as np
import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from source_behavior_fixtures import behavior_window, select_mode  # noqa: F401

from core.weave_shape import checked_profile, interpolate_rows
from ui_components.weave_spline_editor import SplineEditor


def test_axis_mapping(qt_application):
    for axis in ("X", "Y", "Z"):
        plot = SplineEditor(axis, colors=("#1764ad",))
        plot.resize(300, 225)
        rows = [[0, 50], [100, 100]]
        plot.bind(rows, 0, lambda h: interpolate_rows(rows, "PCHIP", h), 150)
        p = plot.point(40, 80)
        assert plot.values(p) == (40, 80)
        if axis == "X":
            assert plot.point(100, 80).x() > p.x()
        else:
            assert plot.point(100, 80).y() < p.y()
        plot.snap = True
        assert plot.values(plot.point(41, 79)) == (40, 80)
        plot.deleteLater()


def test_profile_canvas(window):
    select_mode(window, "weave", "Weave")
    window.current_language = "TR"
    window.apply_language()
    e = window.weave_editor
    e.restore(None, [])
    e.fields[0].setCurrentIndex(1)
    e.workbench.choose("profile")
    p = e.panel
    plot = p.plot
    QTest.qWait(120)
    rows = lambda: p.data["sections"]
    p.flags["snap"].click()
    QTest.mouseDClick(plot, Qt.LeftButton, pos=plot.point(26, 66).toPoint())
    assert rows()[1][:3] == [25, 65, 65]
    p.flags["symmetric"].click()
    assert [r[0] for r in rows()] == [0, 25, 75, 100]
    QTest.mousePress(plot, Qt.LeftButton, pos=plot.point(25, 65).toPoint())
    for h in (30, 35, 40):
        QTest.mouseMove(plot, plot.point(h, 75).toPoint())
    QTest.mouseRelease(plot, Qt.LeftButton, pos=plot.point(40, 75).toPoint())
    assert rows()[1][:3] == [40, 75, 75]
    assert rows()[2][:3] == [60, 75, 75]
    p.undo.click()
    assert rows()[1][:3] == [25, 65, 65]
    p.redo.click()
    assert rows()[1][:3] == [40, 75, 75]
    p.link.setChecked(False)
    p.y.setValue(54)
    assert rows()[2][2] == 90
    p.angle.setValue(20)
    assert rows()[2][3] == 20
    p.flags["start"].click()
    p.select(0)
    assert not p.x.isEnabled()
    p.select(3)
    assert not p.x.isEnabled()
    p.select(1)
    p.method.setCurrentText("Cubic spline")
    checked_profile(p.data)
    state = json.loads(json.dumps(e.snapshot()))
    p.reset()
    assert len(rows()) == 2
    p.undo.click()
    assert len(rows()) == 4
    warnings = []
    e.restore(state, warnings)
    assert not warnings and p.symmetric and plot.snap and not p.link.isChecked()
    assert p.flags["start"].isChecked() and not p.undo.isEnabled()
    pos = plot.point(40, 75)
    event = QWheelEvent(pos, pos, QPoint(), QPoint(0, 120), Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
    QApplication.sendEvent(plot, event)
    assert plot.zoom == 2
    assert plot.values(pos) == (40, 75)
    p.fit.click()
    assert plot.zoom == 1
    p.select(1)
    QTest.qWait(120)
    if os.getenv("WEAVE_SPLINE_IMAGE"):
        image = os.environ["WEAVE_SPLINE_IMAGE"]
        window.grab().scaledToWidth(1150, Qt.SmoothTransformation).save(image)
        size = window.size()
        window.resize(window.minimumSize())
        QTest.qWait(120)
        p.profile.grab().save(image+".min.png")
        window.resize(size)
    p.remove.click()
    assert len(rows()) == 2
    p.flags["symmetric"].click()
    p.insert_at(1, 20, 60)
    p.reverse_button.click()
    assert rows()[1][0] == pytest.approx(80)
    p.undo.click()
    assert rows()[1][0] == pytest.approx(20)
    p.redo.click()
    assert rows()[1][0] == pytest.approx(80)
    QTest.keyClick(plot, Qt.Key_Delete)
    assert len(rows()) == 2
    assert np.isfinite(e.nodes).all()
