"""Solid cylinder, face picking and volume generation in the desktop editor."""

import json
import os
from pathlib import Path

import numpy as np
import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from source_behavior_fixtures import behavior_window, select_mode  # noqa: F401

from core.weave import network


@pytest.mark.parametrize("pattern", ["Grid", "Woven", "Twill", "Cross"])
def test_cylinder_volume(pattern):
    nodes, edges, curves = network("Cylinder", (60, 40, 80), (12, 6, 4), pattern, volume=True)
    assert len(nodes) == (12 * 4 + 1) * 7
    assert len(np.unique(nodes, axis=0)) == len(nodes)
    radius = np.linalg.norm(nodes[:, :2], axis=1)
    np.testing.assert_equal(np.unique(radius.round(4)), [0, 7.5, 15, 22.5, 30])
    assert sum(abs(radius[i] - radius[j]) > 1 for i, j in edges) == 12 * 4 * 7
    if pattern in ("Twill", "Woven"):
        assert len(curves) == 12 * 6 * 4 * 2
        for (i, j), samples in curves.items():
            assert abs(np.linalg.norm(samples[6, :2]) - radius[i]) < 1
            np.testing.assert_allclose(samples[[0, -1]], nodes[[i, j]])


def test_connected_volume_solid():
    import trimesh
    from services.weave_solid import SolidSettings, build_weave_solid

    nodes, edges, curves = network("Cylinder", (20, 20, 24), (8, 4, 2), "Woven", volume=True)
    paths = [curves.get(edge, nodes[list(edge)]) for edge in sorted(edges)]
    solid = build_weave_solid(paths, SolidSettings())
    mesh = trimesh.Trimesh(solid.vertices, solid.faces, process=False)
    assert mesh.is_volume and mesh.is_watertight and mesh.body_count == 1


def test_solid_to_weave(window):
    select_mode(window, "weave", "Weave")
    e = window.weave_editor
    w = e.workbench
    b = e.body

    def capture(name):
        QTest.qWait(80)
        assert not w.scroll.horizontalScrollBar().maximum()
        if os.getenv("WEAVE_OUT"):
            window.grab().save(str(Path(os.environ["WEAVE_OUT"]) / (name + ".png")))

    for lang, size in (("EN", (1360, 880)), ("TR", (1120, 700))):
        window.current_language = lang
        window.apply_language()
        window.resize(*size)
        e.restore(None, [])
        w.buttons["body"].click()
        assert e.shape == "Sphere"
        b.shape.setCurrentIndex(1)
        b.diameter.setValue(48)
        b.height.setValue(64)
        assert b.mesh.is_volume
        np.testing.assert_allclose(b.mesh.extents, [48, 48, 64])
        assert b.showing()
        capture("body" + lang)
        b.start.click()
        assert not b.showing() and w.current == "network" and e.edges
        np.testing.assert_allclose(np.ptp(e.nodes, axis=0), [48, 48, 64])
        capture("woven" + lang)
        b.pick.click()
        assert b.showing()
        capture("faces" + lang)
        QTest.mouseClick(e.view, Qt.LeftButton, pos=e.view.rect().center())
        assert not e.wall
        QTest.qWait(50)
        y, x = np.argwhere(b.patch_map == 1).mean(axis=0)
        from PySide6.QtCore import QPointF
        bottom = (b.image_rect.topLeft() + QPointF(x, y) * (b.image_rect.width() / 480)).toPoint()
        QTest.mouseClick(e.view, Qt.LeftButton, pos=bottom)
        assert not b.faces[1].isChecked()
        w.apply.click()
        assert not b.showing() and e.edges and np.all(e.nodes[:, 2] == 32)
        assert len(np.unique(np.linalg.norm(e.nodes[:, :2], axis=1).round(5))) == 5
        e.select_path(next(iter(e.edges)))
        e.remove.click()
        warnings = []
        saved = e.edges.copy()
        e.restore(json.loads(json.dumps(e.snapshot())), warnings)
        assert not warnings and saved == e.edges
        e.undo.click()
        capture("top" + lang)
        b.mode.setCurrentIndex(1)
        e.fields[7].setValue(3)
        w.apply.click()
        assert e.volume and np.any(np.linalg.norm(e.nodes, axis=1) < 1e-6)
        capture("volume" + lang)
        e.select_path(next(iter(e.edges)))
        e.remove.click()
        state = json.loads(json.dumps(e.snapshot()))
        saved = e.edges.copy()
        warnings = []
        e.restore(state, warnings)
        assert not warnings and e.edges == saved and e.volume
        b.mode.setCurrentIndex(0)
        assert not e.wall and np.all(e.nodes[:, 2] == 32)
        w.cancel.click()
        assert e.volume


def test_edit_body_from_solid_and_tree(window):
    from PySide6.QtCore import QPoint
    from core.weave_surfaces import SHAPES

    select_mode(window, "weave", "Weave")
    window.current_language = "TR"
    window.apply_language()
    e = window.weave_editor
    w, b = e.workbench, e.body
    e.restore(None, [])
    e.fields[0].setCurrentIndex(SHAPES.index("Box"))
    w.choose("solid")
    e.solid.geometry.click()
    assert w.current == "body" and e.shape == "Box"
    for name in SHAPES:
        b.shape.setCurrentIndex(SHAPES.index(name))
        assert e.shape == name and b.mesh.is_volume
        assert not w.items["body"].isHidden()
    b.shape.setCurrentIndex(SHAPES.index("Box"))
    for control, value in zip(b.dimensions, (52, 36, 64)):
        control.setValue(value)
    np.testing.assert_allclose(b.mesh.extents, [52, 36, 64])
    w.apply.click()
    w.choose("network")
    w.tree.setCurrentItem(w.items["body"])
    assert b.showing() and e.shape == "Box"
    QTest.qWait(100)
    e.view.repaint()
    assert len(b.handles) == 3
    point = b.handles[0][0].toPoint()
    QTest.mousePress(e.view, Qt.LeftButton, pos=point)
    QTest.mouseMove(e.view, point + QPoint(35, 0))
    QTest.mouseRelease(e.view, Qt.LeftButton, pos=point + QPoint(35, 0))
    assert e.size[0] > 52 and e.size[1:] == (36, 64)
    assert b.mesh.extents[0] == pytest.approx(e.size[0])
    w.cancel.click()
    assert e.shape == "Box" and e.size == (52, 36, 64)
    b.width.setValue(44)
    w.apply.click()
    state = json.loads(json.dumps(e.snapshot()))
    warnings = []
    e.restore(state, warnings)
    assert not warnings and e.shape == "Box" and e.size == (52, 44, 64)
    w.choose("body")
    QTest.qWait(180)
    if os.getenv("WEAVE_OUT"):
        window.grab().save(str(Path(os.environ["WEAVE_OUT"]) / "editable.png"))
    b.shape.setCurrentIndex(SHAPES.index("Hyperboloid"))
    b.waist.setValue(35)
    assert e.options["waist"] == 35
    b.shape.setCurrentIndex(SHAPES.index("Superellipsoid"))
    b.exponent.setValue(0.8)
    assert e.options["exponent"] == 0.8
    assert not b.width.parentWidget().isHidden()


def test_shape_solid_before_weaving(window):
    select_mode(window, "weave", "Weave")
    e = window.weave_editor
    e.restore(None, [])
    w, b = e.workbench, e.body
    for lang, names in (("TR", ["D\u00fczenle", "G\u00f6ster", "Olu\u015ftur"]),
                        ("EN", ["Edit", "Show", "Generate"])):
        window.current_language = lang
        window.apply_language()
        w.choose("solid")
        buttons = [e.solid.geometry, e.solid.show, e.solid.generate]
        w.scroll.ensureWidgetVisible(buttons[-1])
        QTest.qWait(120)
        assert [btn.text() for btn in buttons] == names
        assert len({(btn.y(), btn.width(), btn.height()) for btn in buttons}) == 1
        assert buttons[0].x() == 0 and buttons[1].x() < buttons[2].x()
        assert not w.scroll.horizontalScrollBar().maximum()
        if os.getenv("WEAVE_OUT"):
            window.grab().save(str(Path(os.environ["WEAVE_OUT"]) / ("actions" + lang + ".png")))
    e.solid.geometry.click()
    b.shape.setCurrentIndex(1)
    b.diameter.setValue(40)
    w.choose("modifiers")
    e.panel.kind.setCurrentText("Taper")
    e.panel.append_button.click()
    taper = e.panel.modifiers[0]
    taper.amount.setValue(-50)
    e.panel.append_button.click()
    extra = e.panel.modifiers[1]
    extra.amount.setValue(25)
    QTest.qWait(100)
    assert extra.group.y() >= taper.group.y() + taper.group.height()
    assert taper.amount.value() == -50
    assert not w.scroll.horizontalScrollBar().maximum()
    if os.getenv("WEAVE_OUT"):
        window.grab().save(str(Path(os.environ["WEAVE_OUT"]) / "stack.png"))
    header = QPoint(55, 12)
    group = extra.group
    QTest.mouseClick(group, Qt.LeftButton, pos=header)
    assert not group.isChecked()
    QTest.qWait(60)
    for cancel in (True, False):
        dest = group.mapFromGlobal(taper.group.mapToGlobal(header))
        QTest.mousePress(group, Qt.LeftButton, pos=header)
        QTest.mouseMove(group, dest)
        assert e.panel.drop_line.isVisible()
        if os.getenv("WEAVE_OUT"):
            window.grab().save(str(Path(os.environ["WEAVE_OUT"]) / "drag.png"))
        if cancel:
            QTest.keyClick(group, Qt.Key_Escape)
        QTest.mouseRelease(group, Qt.LeftButton, pos=dest)
        assert not e.panel.drop_line.isVisible()
        assert e.panel.modifiers[0] is (taper if cancel else extra)
    assert not group.isChecked()
    assert [item[1] for item in e.profile["stack"]] == [25, -50]
    QTest.qWait(60)
    dest = group.mapFromGlobal(taper.group.mapToGlobal(header))
    QTest.mousePress(group, Qt.LeftButton, pos=header)
    QTest.mouseMove(group, dest)
    QTest.mouseRelease(group, Qt.LeftButton, pos=dest)
    assert e.panel.modifiers == [taper, extra]
    assert [item[1] for item in e.profile["stack"]] == [-50, 25]
    for _ in range(4):
        e.panel.append_button.click()
    for _ in range(30):
        QTest.qWait(40)
        if w.scroll.verticalScrollBar().maximum() > 0:
            break
    assert w.scroll.verticalScrollBar().maximum() > 0
    viewport = w.scroll.viewport()
    bar = w.scroll.verticalScrollBar()
    bar.setValue(0)
    # Cross the drag threshold even when the header is already at the bottom edge.
    edge = group.mapFromGlobal(viewport.mapToGlobal(QPoint(120, viewport.height() - 5)))
    QTest.mousePress(group, Qt.LeftButton, pos=header)
    QTest.mouseMove(group, edge)
    # Allow translated labels to vary the scroll distance.
    for _ in range(40):
        QTest.qWait(40)
        target = e.panel.modifiers[2].group
        if bar.value() and target.mapTo(viewport, QPoint(0, 0)).y() <= viewport.height() - 5:
            break
    assert bar.value() > 0
    QTest.mouseRelease(group, Qt.LeftButton, pos=group.mapFromGlobal(
        viewport.mapToGlobal(QPoint(120, viewport.height() - 5))))
    assert e.panel.modifiers.index(extra) > 1
    assert not group.timer.isActive()
    for row in e.panel.modifiers[1:]:
        row.delete.click()
    for tool in ("profile", "axis", "ffd", "modifiers"):
        w.choose(tool)
        QTest.qWait(80)
        assert w.shaping and b._image_key
        if os.getenv("WEAVE_OUT"):
            window.grab().save(str(Path(os.environ["WEAVE_OUT"]) / (tool + ".png")))
    points = b.mesh.vertices
    def top_radius(points):
        top = points[np.isclose(points[:, 2], points[:, 2].max())]
        return np.linalg.norm(top[:, :2], axis=1).max()
    radius = top_radius(points)
    assert radius < 20
    w.choose("network")
    assert not w.shaping
    assert top_radius(e.nodes) == pytest.approx(20)
    b.pick.setChecked(True)
    QTest.qWait(120)
    assert 0 in b.patch_map and 1 in b.patch_map
    w.apply.click()
    assert not b.showing() and e.edges
    assert top_radius(e.nodes) == pytest.approx(radius)
    w.choose("body")
    w.choose("ffd")
    e.ffd.selection = [(3, 3, 5)]
    e.ffd.sync()
    e.ffd.fields[0].setValue(6)
    shaped = b.mesh.vertices.copy()
    assert not np.allclose(shaped, points)
    w.choose("network")
    e.fields[5].setValue(13)
    assert top_radius(e.nodes) == pytest.approx(20)
    w.commit()
    np.testing.assert_allclose(b.mesh.vertices, shaped)
    warnings = []
    e.restore(json.loads(json.dumps(e.snapshot())), warnings)
    assert not warnings
    np.testing.assert_allclose(b.mesh.vertices, shaped)
