"""Weave construction guides and dense project round trips."""
import json
import os
import numpy as np
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from source_behavior_fixtures import behavior_window, select_mode  # noqa: F401

from core.weave_caps import checked_spacing
from core.weave_design import defaults, topology, validate_topology
from core.weave_density import default_density
from core.weave_sketch import checked_sketch, guide, transform, transform_path
from core.weave_volume import body_mesh, reference


def test_dense_layout():
    d = defaults()
    d["adaptive"] = True
    counts, _ = topology("Cylinder", (72, 48, 3), d, default_density(), False, True, ())
    assert counts == (72, 48, 3)
    validate_topology({"rings": [72] + [80]*47 + [72]}, "Cylinder", counts)
    checked_spacing("Cylinder", {"linked": True, "rows": [[False, 40, 32, 0]]*2})


def test_align_on_line():
    spec, issue = guide(checked_sketch(dict(plane="YZ", mode="align", points=[[3,1], [5,1]])), (4,4,8))
    assert not issue
    src = np.array([[0,0,0], [0,0,4], [0,1,0]])
    np.testing.assert_allclose(transform(src, spec), [[0,3,1], [0,7,1], [0,3,0]])


def test_follow_sparse_edge():
    data = checked_sketch(dict(mode="follow", points=[[2,-4], [4,1], [0,6]]))
    spec, issue = guide(data, (4,4,8))
    assert not issue
    path = np.array([[1,2,-4], [1,2,4]])
    np.testing.assert_allclose(transform_path(path, spec), [[3,2,-4], [5,2,1], [1,2,6]])
    np.testing.assert_allclose(transform_path(path[::-1], spec), transform_path(path, spec)[::-1])
    data["points"].append([1,1])
    assert guide(data, (4,4,8))[0] is None


@pytest.mark.parametrize("mode,sign", [("top", 1), ("bottom", -1)])
def test_extend_body(mode, sign):
    size = (4,4,8)
    spec, issue = guide(checked_sketch(dict(mode=mode, points=[[-2,6*sign],[2,8*sign]])), size)
    assert not issue
    src = np.array([[-2,0,4*sign], [2,0,4*sign], [0,0,-4*sign]])
    np.testing.assert_allclose(transform(src, spec)[:,2], [6*sign,8*sign,-4*sign])
    assert body_mesh("Box", size, sketch=spec).volume == pytest.approx(176)
    assert reference("Box", size, [], sketch=spec)[0] == pytest.approx(176)


def test_sketch_disabled(window):
    select_mode(window, "weave", "Weave")
    e = window.weave_editor
    e.restore(None, [])
    w = e.workbench
    assert not w.buttons["sketch"].isEnabled()
    assert all(a.text() != w.buttons["sketch"].text() for a in w.menu.actions())
    w.choose("sketch")
    assert not e.features and w.current is None
    state = e.snapshot()
    state["workbench"].update(features=["sketch"], current="sketch")
    warnings = []
    e.restore(state, warnings)
    assert not warnings and e.features == ["sketch"]
    assert w.current is None and w.properties_panel.isHidden()
    e.restore(None, [])


@pytest.fixture
def enabled_sketch(monkeypatch):
    monkeypatch.setattr("constants.SKETCH_UI_ENABLED", True)


def test_sketch_controls(window, enabled_sketch):
    select_mode(window, "weave", "Weave")
    e = window.weave_editor
    e.restore(None, [])
    w = e.workbench
    w.choose("network")
    e.fields[0].setCurrentIndex(1)
    e.fields[1].setCurrentIndex(0)
    e.fields[5].setValue(36)
    e.fields[6].setValue(28)
    assert e.network_args[2][:2] == (36, 28)
    assert not e.fits_memory("Cylinder", (2**31-1, 100000, 3))
    assert e.fits_memory("Cylinder", (128, 80, 3))
    e.pick(0)
    e.pick(1)
    e.commit()
    original = e.nodes.copy()
    w.buttons["sketch"].click()
    QTest.qWait(80)
    panel = e.sketch
    assert not hasattr(panel, "pad")
    from PySide6.QtCore import QPoint
    for x, z in [(0,-40), (18,0), (0,40)]:
        u, v, _ = e.view.project(np.array([[x,0,z]]))[0]
        QTest.mouseClick(e.view, Qt.LeftButton, pos=QPoint(round(u), round(v)))
    assert len(panel.data["points"]) == 3
    np.testing.assert_allclose(e.nodes, original)
    panel.mode.setCurrentIndex(4)
    changed = e.nodes.copy()
    assert np.max(changed[:,0]-original[:,0]) == pytest.approx(18, abs=.35)
    if os.getenv("WEAVE_SKETCH_IMAGE"):
        original_size = window.size()
        for width, height in [(1360,880), (1120,700)]:
            window.resize(width, height)
            QTest.qWait(150)
            window.grab().save(os.environ["WEAVE_SKETCH_IMAGE"]+str(width)+".png")
        window.resize(original_size)
    w.commit()
    state = json.loads(json.dumps(e.snapshot()))
    warnings = []
    e.restore(state, warnings)
    assert not warnings and e.history and w.current == "sketch"
    np.testing.assert_allclose(e.nodes, changed)
    panel.remove()
    w.revert()
    np.testing.assert_allclose(e.nodes, changed)
    w.items["sketch"].setCheckState(0, Qt.Unchecked)
    np.testing.assert_allclose(e.nodes, original)
    w.items["sketch"].setCheckState(0, Qt.Checked)
    np.testing.assert_allclose(e.nodes, changed)
    w.choose("spline")
    np.testing.assert_allclose(e.nodes, original)
    w.commit()
    np.testing.assert_allclose(e.nodes, changed)
    w.choose("sketch")
    w.drop()
    np.testing.assert_allclose(e.nodes, original)


def test_draw_first_in_viewport(window, enabled_sketch):
    from PySide6.QtCore import QPoint
    select_mode(window, "weave", "Weave")
    e = window.weave_editor
    e.restore(None, [])
    w, view = e.workbench, e.view
    w.buttons["sketch"].click()
    QTest.qWait(100)
    assert e.features == ["sketch"] and view.canvas.active()
    assert not view.projected_paths
    center = view.rect().center()
    start, end = center + QPoint(0, 110), center + QPoint(0, -110)
    mid = center + QPoint(50, 0)
    QTest.mousePress(view, Qt.LeftButton, pos=start)
    QTest.mouseMove(view, mid)
    QTest.mouseRelease(view, Qt.LeftButton, pos=mid)
    QTest.mouseClick(view, Qt.LeftButton, pos=end)
    assert len(e.sketch.line) == 3
    QTest.mousePress(view, Qt.LeftButton, pos=mid)
    mid += QPoint(28, 0)
    QTest.mouseMove(view, mid)
    QTest.mouseRelease(view, Qt.LeftButton, pos=mid)
    np.testing.assert_allclose(view.project(e.sketch.line)[:,:2],
                               [[p.x(), p.y()] for p in [start,mid,end]], atol=.02)
    if os.getenv("WEAVE_SKETCH_IMAGE"):
        window.grab().save(os.environ["WEAVE_SKETCH_IMAGE"]+"first.png")
    QTest.mouseClick(view, Qt.RightButton, pos=end)
    assert len(e.sketch.line) == 2
    QTest.mouseClick(view, Qt.LeftButton, pos=end)
    e.sketch.mode.setCurrentIndex(4)
    QTest.keyClick(view, Qt.Key_Return)
    assert not view.canvas.active()
    state = json.loads(json.dumps(e.snapshot()))
    warnings = []
    e.restore(state, warnings)
    assert not warnings and e.features == ["sketch"]
    w.choose("body")
    assert e.features == ["sketch", "body"] and e.sketch.spec[0] == "follow"
    e.body.shape.setCurrentIndex(1)
    w.choose("network")
    assert e.features == ["sketch", "body", "network"]
    assert w.root.child(0) is w.items["sketch"]
    assert e.sketch.spec and len(e.edges)
    np.testing.assert_allclose(np.ptp(e.nodes[:,2]), np.ptp(e.sketch.line[:,2]))
    w.choose("sketch")
    assert e.sketch_only
    w.commit()
    assert not e.sketch_only and e.sketch.spec
    e.restore(state, warnings)
    w.drop()
    assert not e.features and w.current is None


@pytest.mark.parametrize("plane", ["XZ", "YZ", "XY"])
def test_project_sketch_on_network(window, plane, enabled_sketch):
    from PySide6.QtCore import QPoint, QPointF
    select_mode(window, "weave", "Weave")
    e = window.weave_editor
    e.restore(None, [])
    w, view = e.workbench, e.view
    w.choose("network")
    w.choose("sketch")
    e.sketch.plane.setCurrentText(plane)
    view.orbit_by(20, 12)
    view.zoom = 1.5
    view.offset = QPointF(21, 8)
    p = view.rect().center() + QPoint(47, -52)
    QTest.mouseClick(view, Qt.LeftButton, pos=p)
    assert not e.selected and len(e.sketch.line) == 1
    np.testing.assert_allclose(view.project(e.sketch.line)[0,:2], [p.x(),p.y()], atol=.02)
    QTest.keyClick(view, Qt.Key_Z, Qt.ControlModifier)
    assert not len(e.sketch.line)
    w.commit()
    assert not view.canvas.active()


def test_sampled_profiles():
    from core.weave_sketch import outline
    circle = outline("Circle", [[1,2],[4,6]])
    np.testing.assert_allclose(np.linalg.norm(circle-[1,2], axis=1), 5)
    np.testing.assert_allclose(np.ptp(outline("Ellipse", [[0,0],[6,3]]), axis=0), [12,6])
    np.testing.assert_allclose(np.ptp(outline("Square", [[0,0],[-6,3]]), axis=0), [6,6])
    np.testing.assert_allclose(np.ptp(outline("Rectangle", [[0,0],[-6,3]]), axis=0), [6,3])
    pts = [[0,-4], [2,0], [0,4]]
    data = checked_sketch(dict(kind="Spline", points=pts, mode="follow"))
    curve = outline("Spline", pts)
    np.testing.assert_allclose(curve[::16], pts)
    spec, issue = guide(data, (4,4,8))
    assert not issue
    path = transform_path(np.array([[0.,0.,-4.], [0.,0.,4.]]), spec)
    np.testing.assert_allclose(path[:,[0,2]], curve)
    for kind in ("Circle", "Square", "Ellipse", "Rectangle"):
        spec, issue = guide(checked_sketch(dict(kind=kind, points=[[-3,5],[4,8]], mode="top")), (4,4,8))
        assert not issue and spec


def test_viewport_shapes(window, enabled_sketch):
    from PySide6.QtCore import QPoint
    from core.weave_sketch import KINDS
    select_mode(window, "weave", "Weave")
    e = window.weave_editor
    e.restore(None, [])
    e.workbench.choose("sketch")
    panel = e.sketch
    v = e.view
    QTest.qWait(100)
    center = v.rect().center()
    for kind, a, b in [("Circle",(-185,-108),(-128,-108)), ("Ellipse",(0,-108),(83,-64)),
                       ("Square",(130,-164),(234,-73)), ("Rectangle",(-250,60),(-125,136))]:
        panel.tool.setCurrentIndex(KINDS.index(kind))
        QTest.mousePress(v, Qt.LeftButton, pos=center+QPoint(*a))
        QTest.mouseMove(v, center+QPoint(*b))
        QTest.mouseRelease(v, Qt.LeftButton, pos=center+QPoint(*b))
        assert panel.data["kind"] == kind
        assert len(panel.data["points"]) == 2
        np.testing.assert_allclose(panel.line[0], panel.line[-1])
    for kind, pts in [("Polygon", [(-50,130),(0,45),(60,130)]),
                      ("Spline", [(110,146),(215,110),(125,65),(236,16)])]:
        panel.tool.setCurrentIndex(KINDS.index(kind))
        for point in pts:
            QTest.mouseClick(v, Qt.LeftButton, pos=center+QPoint(*point))
    assert len(panel.line) == 49 and len(panel.other_lines) == 5
    if os.getenv("WEAVE_SKETCH_IMAGE"):
        window.grab().save(os.environ["WEAVE_SKETCH_IMAGE"]+"shapes.png")
    state = json.loads(json.dumps(e.snapshot()))
    warnings = []
    e.restore(state, warnings)
    assert not warnings and panel.selection.count() == 6
    panel.selection.setCurrentIndex(0)
    assert panel.data["kind"] == "Circle" and len(panel.line) == 129
    panel.selection.setCurrentIndex(5)
    assert panel.data["kind"] == "Spline" and len(panel.line) == 49
    panel.mode.setCurrentIndex(4)
    e.workbench.choose("network")
    assert panel.spec and panel.spec[0] == "follow"
