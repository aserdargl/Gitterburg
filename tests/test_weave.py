import json
import os

import numpy as np
import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from source_behavior_fixtures import behavior_window, select_mode  # noqa: F401
from core.weave import network, spline


@pytest.mark.parametrize("shape,count", [("Sphere", 26), ("Cylinder", 42), ("Box", 138), ("Cube", 138)])
def test_surface(shape, count):
    args = shape, (50, 60, 80), (8, 4, 3)
    nodes, edges, _ = network(*args, "Grid")
    assert len(nodes) == len(np.unique(nodes, axis=0)) == count
    assert set(range(count)) == {i for edge in edges for i in edge}
    assert all(i < j for i, j in edges)
    assert network(*args, "Cross")[1] > edges
    assert not network(*args, "Nodes")[1]


@pytest.mark.parametrize("shape", ["Sphere", "Cylinder", "Cube", "Box"])
def test_woven_crossings(shape):
    nodes, edges, spans = network(shape, (50, 60, 80), (8, 4, 3), "Woven")
    assert spans and spans.keys() <= edges
    for (i, j), curve in spans.items():
        np.testing.assert_allclose(curve[[0, -1]], nodes[[i, j]])
    curves = list(spans.values())
    for a, b in zip(curves[::2], curves[1::2]):
        assert np.linalg.norm(a[6] - b[6]) > .01


def test_spline():
    points = np.array([[1, 0, 0], [-1, 0, 0], [0, 0, 1]])
    curve = spline(points, 2)
    assert np.isfinite(curve).all()
    np.testing.assert_allclose(curve[::32], points)
    assert np.linalg.norm(curve[16]) == pytest.approx(2)


def test_weave_workspace(window):
    select_mode(window, "weave", "Weave")
    QTest.qWait(180)
    editor = window.weave_editor
    assert window.right_preview_stack.currentWidget() is editor.view
    editor.workbench.choose("network")
    QTest.qWait(100)
    xyz = editor.view.project(editor.nodes)
    assert editor.woven
    for key, curve in editor.view.projected_paths.items():
        if key not in editor.woven:
            continue
        pos = QPoint(*curve[3, :2].round().astype(int))
        if np.linalg.norm(xyz[:, :2] - [pos.x(), pos.y()], axis=1).min() > 10:
            break
    QTest.mouseClick(editor.view, Qt.LeftButton, pos=pos)
    target = editor.active_path
    assert target in editor.edges
    QTest.keyClick(editor.view, Qt.Key_Delete)
    assert target not in editor.edges
    editor.undo.click()
    assert target in editor.edges
    for index in np.argsort(-xyz[:, 2])[:3]:
        QTest.mouseClick(editor.view, Qt.LeftButton, pos=QPoint(*xyz[index, :2].round().astype(int)))
    assert len(editor.selected) == 3
    window.current_language = "TR"
    window.apply_language()
    QTest.qWait(120)
    assert editor.add.text() == "Ekle" and editor.add.toolTip() == "Spline ekle"
    if os.getenv("WEAVE_IMAGE"):
        window.grab().scaledToWidth(1150).save(os.environ["WEAVE_IMAGE"])
    editor.add.click()
    assert len(editor.curves) == 1
    editor.fields[5].setValue(16)
    assert not editor.curves
    editor.fields[5].setValue(12)
    assert len(editor.curves) == 1
    i, j = next(iter(editor.edges))
    editor.pick(i)
    editor.pick(j)
    editor.remove.click()
    assert (i, j) not in editor.edges
    state = json.loads(json.dumps(window.collect_project_state()))
    editor.undo.click()
    assert (i, j) in editor.edges
    select_mode(window, "lattice", "Normal")
    assert window.right_preview_stack.currentWidget() is window.geometry_preview_panel
    window.apply_project_state(state)
    assert (i, j) not in editor.edges and len(editor.curves) == 1
    assert window.right_preview_stack.currentWidget() is editor.view


@pytest.mark.parametrize("method", ["Linear", "PCHIP", "Cubic spline", "B-spline"])
def test_variable_sections(method):
    from core.weave_shape import default_profile, deform
    data = default_profile()
    data["method"] = method
    data["sections"].insert(1, [50, 50, 150, 90])
    points = [[30, 0, -40], [30, 0, 0], [0, 30, 0], [30, 0, 40]]
    np.testing.assert_allclose(deform(points, 80, data),
                               [[30, 0, -40], [0, 15, 0], [-45, 0, 0], [30, 0, 40]], atol=1e-9)


@pytest.mark.parametrize("kind", ["Bend", "Twist", "Taper", "Bulge", "Pinch", "Wave"])
def test_local_effect(kind):
    from core.weave_shape import default_profile, deform
    data = default_profile()
    data["stack"].append([kind, 20, 25, 75, True])
    points = np.array([[10., 0, -40], [10, 0, -10]])
    result = deform(points, 80, data)
    np.testing.assert_allclose(result[0], points[0])
    assert not np.allclose(result[1], points[1])
    data["stack"][0][-1] = False
    np.testing.assert_allclose(deform(points, 80, data), points)


def test_profile_editing(window):
    select_mode(window, "weave", "Weave")
    e = window.weave_editor
    e.restore(None, [])
    e.fields[0].setCurrentIndex(1)
    e.pick(0)
    e.pick(5)
    e.add.click()
    edge = next(iter(e.edges))
    e.select_path(edge)
    e.remove.click()
    p = e.panel
    e.grid.setChecked(False)
    e.edit.setChecked(False)
    p.profile.setChecked(True)
    p.add.click()
    p.x.setValue(30)
    assert p.y.value() == 30
    assert np.max(e.nodes[e.nodes[:, 2] == 0, 0]) == pytest.approx(15)
    QTest.qWait(150)
    assert p.plot.isVisible()
    QTest.mousePress(p.plot, Qt.LeftButton, pos=p.plot.point(50, 50).toPoint())
    QTest.mouseMove(p.plot, p.plot.point(45, 65).toPoint())
    QTest.mouseRelease(p.plot, Qt.LeftButton, pos=p.plot.point(45, 65).toPoint())
    assert p.height.value() == pytest.approx(45, abs=1)
    p.link.setChecked(False)
    p.y.setValue(32)
    assert p.x.value() != p.y.value()
    p.angle.setValue(20)
    p.mods.setChecked(True)
    p.append_button.click()
    p.kind.setCurrentText("Bend")
    p.append_button.click()
    first, second = p.modifiers
    before = e.nodes.copy()
    second.up.click()
    assert p.modifiers == [second, first]
    assert not np.allclose(before, e.nodes)
    second.down.click()
    np.testing.assert_allclose(before, e.nodes)
    second.enabled.setChecked(False)
    assert not np.allclose(before, e.nodes)
    second.enabled.setChecked(True)
    second.start.setValue(20)
    second.end.setValue(90)
    second.amount.setValue(18)
    assert first.item == ["Twist", 45, 0, 100, True]
    assert second.item == ["Bend", 18, 20, 90, True]
    QTest.qWait(150)
    if os.getenv("WEAVE_PROFILE"):
        window.grab().scaledToWidth(1250, Qt.SmoothTransformation).save(os.environ["WEAVE_PROFILE"])
    state = json.loads(json.dumps(e.snapshot()))
    result = e.nodes.copy()
    second.delete.click()
    assert p.modifiers == [first]
    p.remove.click()
    warnings = []
    e.restore(state, warnings)
    assert not warnings
    np.testing.assert_allclose(result, e.nodes)
    assert edge not in e.edges
    np.testing.assert_allclose(e.curves[(0, 5)][[0, -1]], e.nodes[[0, 5]])
    for shape in (0, 2, 3, 1):
        e.fields[0].setCurrentIndex(shape)
        assert np.isfinite(e.nodes).all()
    np.testing.assert_allclose(result, e.nodes)


def test_section_planes_between_rings():
    from core.weave_shape import default_profile, deform_strands
    profile = default_profile()
    profile["sections"][1:1] = [[31, 100, 100, 0], [32, 50, 50, 0], [33, 100, 100, 0]]
    line = [[10, 0, -50], [10, 0, 50]]
    forward, reverse = deform_strands(np.array([line, line[::-1]], float), 100, profile)
    np.testing.assert_allclose(forward, reverse[::-1], atol=1e-10)
    np.testing.assert_allclose(forward[2], [5, 0, -18])


def test_profile_four_shapes_and_legacy(window):
    select_mode(window, "weave", "Weave")
    editor = window.weave_editor
    editor.restore(None, [])
    panel = editor.panel
    for shape in range(4):
        editor.fields[0].setCurrentIndex(shape)
        assert panel.x.caption.text() == ("X (%)" if shape == 0 else "X (mm)")
        panel.add.click()
        original = editor.nodes.copy()
        panel.x.setValue(panel.x.value()/2)
        assert not np.allclose(original, editor.nodes)
        for (i, j), curve in editor.woven.items():
            np.testing.assert_allclose(curve[[0, -1]], editor.nodes[[i, j]], atol=1e-8)
    legacy = editor.snapshot()
    legacy.pop("profiles")
    warnings = []
    editor.restore(legacy, warnings)
    assert not warnings and len(editor.profile["sections"]) == 2


@pytest.mark.parametrize("shape", ["Sphere", "Cylinder", "Cube", "Box"])
def test_local_density_keeps_topology(shape):
    from core.weave_density import default_density
    args = shape, (60, 40, 80), (12, 12, 12), "Woven"
    points, edges, woven = network(*args)
    d = default_density()
    d["bands"].append([25, 55, 4, 4, 0, 120, True])
    dense, new_edges, spans = network(*args, density=d)
    assert new_edges == edges and spans.keys() == woven.keys()
    np.testing.assert_allclose(dense[points[:, 0] < 0], points[points[:, 0] < 0], atol=1e-10)
    assert not np.allclose(dense, points)
    if shape == "Sphere":
        np.testing.assert_allclose(np.linalg.norm(dense, axis=1), 30)
    for (i, j), line in spans.items():
        np.testing.assert_allclose(line[[0, -1]], dense[[i, j]])
    d["bands"][0][-1] = False
    np.testing.assert_array_equal(network(*args, density=d)[0], points)


def test_density_spacing_and_gradient():
    from core.weave_density import default_density, checked_density
    from core.weave_shape import default_profile
    args = "Cylinder", (60, 40, 100), (12, 20, 4), "Grid"
    d = default_density()
    profile = default_profile()

    def column():
        points = network(*args, density=d, profile=profile)[0]
        return np.sort(points[points[:, 0] > 29, 2])

    d["bands"] = [[25, 75, 4, 4, 0, 360, True]]
    z = column()
    assert len(z) == 21 and (np.abs(z) <= 25).sum() > 12
    d["bands"][0][2:4] = [.25, .25]
    assert (np.abs(column()) <= 25).sum() < 8
    d["bands"] = [[0, 100, 1, 5, 0, 360, True]]
    assert np.all(np.diff(np.diff(column())) < 0)
    d["bands"].clear()
    profile["sections"].insert(1, [30, 30, 30, 0])
    d["mode"] = "Arc length"
    arc = column()
    assert not np.allclose(arc, np.linspace(-50, 50, 21))
    d["mode"] = "Adaptive"
    assert not np.allclose(arc, column())
    d["bands"].append([90, 10, 1, 1, 0, 360, True])
    with pytest.raises(ValueError):
        checked_density(d)


def test_density_controls(window):
    select_mode(window, "weave", "Weave")
    e = window.weave_editor
    e.restore(None, [])
    e.fields[0].setCurrentIndex(1)
    e.fields[6].setValue(14)
    e.grid.setChecked(False)
    e.edit.setChecked(False)
    e.panel.profile.setChecked(False)
    e.panel.mods.setChecked(False)
    e.pick(0)
    e.pick(6)
    e.add.click()
    edge = next(iter(e.edges))
    e.select_path(edge)
    e.remove.click()
    p = e.density_panel
    p.group.setChecked(True)
    original = e.nodes.copy()
    p.add.click()
    p.low.setValue(4)
    p.high.setValue(3)
    QTest.qWait(120)
    assert p.graph.isVisible()
    QTest.mousePress(p.graph, Qt.LeftButton, pos=QPoint(int(p.graph.x(30)), 86))
    QTest.mouseMove(p.graph, QPoint(int(p.graph.x(36)), 86))
    QTest.mouseRelease(p.graph, Qt.LeftButton, pos=QPoint(int(p.graph.x(36)), 86))
    assert p.start.value() == pytest.approx(36, abs=1)
    assert not np.allclose(e.nodes, original)
    p.enabled.setChecked(False)
    np.testing.assert_allclose(e.nodes, original)
    p.enabled.setChecked(True)
    if os.getenv("WEAVE_DENSITY"):
        QTest.qWait(120)
        window.grab().scaledToWidth(1250, Qt.SmoothTransformation).save(os.environ["WEAVE_DENSITY"])
    p.add.click()
    p.width.setValue(120)
    p.angle.setValue(90)
    p.mode.setCurrentIndex(2)
    before = e.nodes.copy()
    state = json.loads(json.dumps(e.snapshot()))
    p.delete.click()
    assert len(e.density["bands"]) == 1
    warnings = []
    e.restore(state, warnings)
    assert not warnings and len(e.density["bands"]) == 2
    assert edge not in e.edges
    np.testing.assert_allclose(e.nodes, before)
    np.testing.assert_allclose(e.curves[(0, 6)][[0, -1]], before[[0, 6]])
    state.pop("density")
    e.restore(state, warnings)
    np.testing.assert_allclose(e.nodes, original)


@pytest.mark.parametrize("shape", ["Sphere", "Cylinder", "Cube", "Box"])
def test_axis_sweep(shape):
    from core.weave_shape import default_profile, shape_network, deform, checked_profile
    profile = default_profile()
    profile["axis"] = [[0, 0, 0], [30, 10, -3], [65, -7, 6], [100, 0, 0]]
    args = network(shape, (60, 40, 80), (8, 8, 4), "Woven")
    height = 60 if shape in ("Sphere", "Cube") else 80
    points, curves = shape_network(*args, height, checked_profile(profile))
    assert not np.allclose(points, args[0])
    for (i, j), line in curves.items():
        np.testing.assert_allclose(line[[0, -1]], points[[i, j]], atol=1e-9)
    z = -.2*height
    center, a, b, left, right = deform([[0, 0, z], [5, 0, z], [0, 5, z],
                                        [0, 0, z-.001], [0, 0, z+.001]], height, profile)
    np.testing.assert_allclose(center, [10, -3, z])
    assert np.linalg.norm(a-center) == pytest.approx(5)
    for vector in (b-center, right-left):
        assert abs((a-center) @ vector) < 1e-7
    profile["axis"][2][0] = 30
    with pytest.raises(ValueError):
        checked_profile(profile)


def test_weave_camera_and_centerline(window):
    from ui_components.render_camera_constants import CAMERA_VIEW_AXIS_NAMES, CAMERA_AXIS_DIRECTIONS
    from ui_components.camera_view_orientation import camera_vectors
    select_mode(window, "weave", "Weave")
    e = window.weave_editor
    e.restore(None, [])
    e.fields[0].setCurrentIndex(1)
    e.fields[2].setValue(24)
    e.fields[6].setValue(12)
    e.fields[4].setValue(120)
    e.grid.setChecked(False)
    e.edit.setChecked(False)
    e.density_panel.group.setChecked(False)
    p = e.axis_panel
    p.group.setChecked(True)
    QTest.qWait(140)
    assert window.view_cube.isEnabled() and window.view_group.isEnabled()
    for name, button in window.view_buttons.items():
        QTest.mouseClick(button, Qt.LeftButton)
        if name in CAMERA_VIEW_AXIS_NAMES:
            direction = next(k for k, v in CAMERA_AXIS_DIRECTIONS.items() if v == CAMERA_VIEW_AXIS_NAMES[name])
        else:
            direction = camera_vectors(name)[0]
        np.testing.assert_allclose(e.view.direction, direction / np.linalg.norm(direction))
        assert button.isChecked()
    window.view_cube.orientation_selected.emit((0, 0, 1))
    np.testing.assert_allclose(e.view.direction, [0, 0, 1])
    window.view_rotate_minus_btn.click()
    np.testing.assert_allclose(e.view.up, [1, 0, 0], atol=1e-10)
    window.view_cube.orbit_requested.emit((0, 1, 0), (0, 0, 1))
    np.testing.assert_allclose(e.view.direction, [0, 1, 0])
    start = QPoint(*p.handles()[1, :2].round().astype(int))
    target = start + QPoint(50, 0)
    QTest.mousePress(e.view, Qt.LeftButton, pos=start)
    QTest.mouseMove(e.view, target)
    QTest.mouseRelease(e.view, Qt.LeftButton, pos=target)
    assert p.x.value() < 0 and p.y.value() == 0
    p.height.setValue(30)
    p.x.setValue(-14)
    p.add.click()
    p.height.setValue(70)
    p.x.setValue(14)
    p.y.setValue(4)
    window.view_buttons["Front"].click()
    QTest.qWait(120)
    if os.getenv("WEAVE_AXIS"):
        window.grab().scaledToWidth(1250, Qt.SmoothTransformation).save(os.environ["WEAVE_AXIS"])
    e.pick(1)
    e.pick(8)
    e.add.click()
    state = json.loads(json.dumps(e.snapshot()))
    expected = e.nodes.copy()
    p.remove.click()
    p.reset.click()
    np.testing.assert_allclose(e.nodes, e.original)
    warnings = []
    e.restore(state, warnings)
    assert not warnings
    np.testing.assert_allclose(e.nodes, expected)
    np.testing.assert_allclose(e.curves[(1, 8)][[0, -1]], expected[[1, 8]], atol=1e-9)
    select_mode(window, "lattice", "Normal")
    assert window.right_preview_stack.currentWidget() is window.geometry_preview_panel
    select_mode(window, "weave", "Weave")
    assert window.view_group.isEnabled()
    state["profiles"]["Cylinder"].pop("axis")
    e.restore(state, warnings)
    assert not warnings
    np.testing.assert_allclose(e.nodes, e.original)


def test_ffd_affine_interpolation_and_resize():
    from core.weave_ffd import blank, checked_lattice, lattice_points, resize_lattice, warp
    bounds = np.array([-5., -2, 0]), np.array([10., 15, 80])
    reference = lattice_points((4, 4, 6), bounds)
    offsets = reference*.2 + [1, -3, 5]
    points = np.random.default_rng(8).uniform(*bounds, (9000, 3))
    np.testing.assert_array_equal(warp(points, bounds, blank()), points)
    np.testing.assert_allclose(warp(points, bounds, offsets), points*1.2+[1, -3, 5], atol=1e-10)
    resized = resize_lattice(offsets, (2, 5, 3))
    np.testing.assert_allclose(warp(points, bounds, resized), points*1.2+[1, -3, 5], atol=1e-10)
    with pytest.raises(ValueError):
        checked_lattice([[[[0, 1, 2]]]])


def test_ffd_soft_mirror():
    from core.weave_ffd import blank, moved
    initial = blank((5, 4, 4))
    delta = moved(initial, [(0, 1, 1)], [8, 2, 1], 0, 2)
    np.testing.assert_allclose(delta[0, 1, 1], [8, 2, 1])
    np.testing.assert_allclose(delta[4, 1, 1], [-8, 2, 1])
    np.testing.assert_allclose(delta[1, 1, 1], [4, 1, .5])
    assert not delta[2].any() and not initial.any()


@pytest.mark.parametrize("shape", ["Sphere", "Cylinder", "Cube", "Box"])
def test_ffd_interpolates_handles(shape):
    from core.weave_ffd import blank, lattice_points, warp
    xyz = network(shape, (60, 40, 80), (12, 6, 4), "Woven")[0]
    bounds = xyz.min(axis=0), xyz.max(axis=0)
    offset = blank()
    offset[0, 1, 3] = [10, 0, 5]
    points = lattice_points(offset.shape[:3], bounds).reshape(-1, 3)
    np.testing.assert_allclose(warp(points, bounds, offset), points+offset.reshape(-1, 3), atol=1e-9)
    assert not np.allclose(warp(xyz, bounds, offset), xyz)


def test_weave_ffd_drag_and_restore(window):
    select_mode(window, "weave", "Weave")
    e = window.weave_editor
    e.restore(None, [])
    e.fields[0].setCurrentIndex(1)
    e.fields[6].setValue(10)
    e.grid.setChecked(False)
    e.edit.setChecked(False)
    e.axis_panel.group.setChecked(True)
    e.pick(1)
    e.pick(8)
    e.add.click()
    edge = next(iter(e.edges))
    e.select_path(edge)
    e.remove.click()
    f = e.ffd
    f.group.setChecked(True)
    assert not e.axis_panel.group.isChecked()
    window.view_buttons["Front"].click()
    QTest.qWait(120)
    original = e.nodes.copy()
    def point(index):
        return QPoint(*f.projected()[index][:2].round().astype(int))

    i, j = (3, 3, 3), (3, 3, 2)
    QTest.mouseClick(e.view, Qt.LeftButton, pos=point(i))
    QTest.mouseClick(e.view, Qt.LeftButton, Qt.ControlModifier, pos=point(j))
    assert f.selection == [i, j]
    f.lock.setCurrentIndex(1)
    f.mirror.setCurrentIndex(1)
    f.radius.setValue(2)
    start = point(i)
    target = start+QPoint(-60, 25)
    QTest.mousePress(e.view, Qt.LeftButton, pos=start)
    QTest.mouseMove(e.view, target)
    QTest.mouseRelease(e.view, Qt.LeftButton, pos=target)
    assert f.offsets[i][0] > 0 and not f.offsets[..., 1:].any()
    np.testing.assert_allclose(f.offsets[j], f.offsets[i])
    assert not np.allclose(original, e.nodes)
    QTest.keyClick(e.view, Qt.Key_Z, Qt.ControlModifier)
    np.testing.assert_allclose(e.nodes, original)
    f.lock.setCurrentIndex(0)
    f.mirror.setCurrentIndex(0)
    start = point(i)
    QTest.mousePress(e.view, Qt.LeftButton, pos=start)
    QTest.mouseMove(e.view, start+QPoint(17, 39))
    assert f.offsets[i][0] < 0 and f.offsets[i][2] < 0
    QTest.keyClick(e.view, Qt.Key_Escape)
    QTest.mouseRelease(e.view, Qt.LeftButton, pos=start+QPoint(17, 39))
    np.testing.assert_allclose(e.nodes, original)
    f.lock.setCurrentIndex(1)
    f.mirror.setCurrentIndex(1)
    f.fields[0].setValue(18)
    assert f.offsets[j][0] == 18
    window.view_buttons["Ortho"].click()
    QTest.qWait(130)
    if os.getenv("WEAVE_FFD"):
        window.grab().scaledToWidth(1250, Qt.SmoothTransformation).save(os.environ["WEAVE_FFD"])
    before = e.nodes.copy()
    f.counts[0].setValue(5)
    assert f.offsets.shape == (5, 4, 6, 3)
    f.undo.click()
    np.testing.assert_allclose(e.nodes, before)
    state = json.loads(json.dumps(e.snapshot()))
    f.reset.click()
    np.testing.assert_allclose(e.nodes, original)
    warnings = []
    e.restore(state, warnings)
    f.group.setChecked(False)
    assert not warnings and edge not in e.edges
    np.testing.assert_allclose(e.nodes, before)
    np.testing.assert_allclose(e.curves[(1, 8)][[0, -1]], before[[1, 8]], atol=1e-9)
    for (a, b), line in e.woven.items():
        np.testing.assert_allclose(line[[0, -1]], before[[a, b]], atol=1e-9)
    state.pop("ffd")
    e.restore(state, warnings)
    assert not warnings
    np.testing.assert_allclose(e.nodes, original)


def test_spline_selection_and_apply(window):
    select_mode(window, "weave", "Weave")
    editor = window.weave_editor
    editor.restore(None, [])
    work = editor.workbench
    work.choose("spline")
    view = editor.view
    QTest.qWait(120)
    xyz = view.project(editor.nodes)
    points = [QPoint(*xyz[i, :2].round().astype(int)) for i in np.argsort(-xyz[:, 2])[:3]]
    for point in points:
        QTest.mouseClick(view, Qt.LeftButton, pos=point)
    ids = editor.selected.copy()
    assert len(ids) == 3
    QTest.mouseClick(view, Qt.LeftButton, pos=points[1])
    QTest.mouseClick(view, Qt.LeftButton, pos=QPoint(5, 5))
    assert editor.selected == ids and editor.preview
    QTest.mouseClick(view, Qt.RightButton, pos=points[1])
    assert editor.selected == [ids[0], ids[2]] and editor.preview
    QTest.keyClick(view, Qt.Key_Escape)
    assert not editor.selected and not editor.preview and not editor.history
    for point in points:
        QTest.mouseClick(view, Qt.LeftButton, pos=point)
    work.apply.click()
    assert not editor.preview and not editor.selected
    assert editor.history == [(tuple(ids), editor.fields[-1].value())]
    assert work.before == editor.snapshot()
    QTest.keyClick(view, Qt.Key_Escape)
    assert len(editor.curves) == 1
    editor.restore(json.loads(json.dumps(editor.snapshot())), [])
    assert len(editor.curves) == 1
