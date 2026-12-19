import json
import os
from pathlib import Path

import numpy as np
import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from source_behavior_fixtures import behavior_window, select_mode  # noqa: F401

from core.weave_ffd import pull_surface, checked_pulls


def test_local_pull():
    pts = np.array([[0., 0, 0], [1, 0, 0], [2, 0, 0]])
    pulls = checked_pulls([[0, 0, 0, 2, 15000, 0, 0], [15000, 0, 0, 2, 0, 1, 0]])
    np.testing.assert_allclose(pull_surface(pts, pulls), [[15000, 1, 0], [7501, 0, 0], [2, 0, 0]])
    with pytest.raises(ValueError):
        checked_pulls([[0]*7])


def test_surface_pull(window):
    select_mode(window, "weave", "Weave")
    e = window.weave_editor
    for lang, size in (("EN", (1360, 880)), ("TR", (1120, 700))):
        window.current_language = lang
        window.apply_language()
        window.resize(*size)
        e.restore(None, [])
        e.workbench.choose("network")
        e.solid.group.setChecked(True)
        e.solid.pull.click()
        assert e.workbench.current == "body"
        brush = e.body.brush
        assert brush.enabled.isChecked()
        QTest.qWait(100)
        v = e.view
        center = e.body.image_rect.center().toPoint()
        initial = e.nodes.copy()
        original = e.solid.fingerprint()
        orientation = v.view_orientation()
        for modifier in (Qt.NoModifier, Qt.ShiftModifier):
            QTest.mousePress(v, Qt.LeftButton, modifier, center)
            assert brush.origin is None
            QTest.mouseMove(v, center + QPoint(32, 20))
            QTest.mouseRelease(v, Qt.LeftButton, modifier, center + QPoint(32, 20))
            assert not brush.rows and v.view_orientation() != orientation
            v.request_camera(*map(np.array, orientation))
            QTest.qWait(60)
        assert brush.density.value() == 3 and not brush.show_mesh.isChecked()
        base_faces = len(e.body.mesh.faces)
        for shift in (False, True):
            mod = Qt.ControlModifier | (Qt.ShiftModifier if shift else Qt.NoModifier)
            QTest.mousePress(v, Qt.LeftButton, mod, center)
            assert brush.origin @ v.direction > 29
            end = center + QPoint(42, -34)
            QTest.mouseMove(v, end)
            QTest.mouseRelease(v, Qt.LeftButton, mod, end)
            QTest.qWait(50)
            assert len(brush.rows) == 1
            assert len(e.body.mesh.faces) >= base_faces
            assert e.body.mesh.is_watertight and e.body.mesh.is_winding_consistent
            assert (np.dot(brush.rows[0][4:], v.direction) > .1) == shift
            assert not np.allclose(e.nodes, initial)
            assert original != e.solid.fingerprint()
            assert not e.workbench.scroll.horizontalScrollBar().maximum()
            if shift:
                pulled = e.nodes.copy()
                original_mesh = e.body.mesh
                brush.density.setValue(1)
                coarse = e.body.mesh
                brush.density.setValue(4)
                fine = e.body.mesh
                assert len(coarse.faces) < len(original_mesh.faces) < len(fine.faces)
                assert fine.is_watertight
                QTest.qWait(100)
                shaded = e.body._image.copy()
                brush.show_mesh.click()
                QTest.qWait(100)
                assert e.body._image != shaded and e.body.mesh is fine
                brush.show_mesh.click()
                QTest.qWait(100)
                assert e.body._image == shaded
                brush.show_mesh.click()
                QTest.qWait(100)
                np.testing.assert_array_equal(pulled, e.nodes)
                assert len(brush.rows) == 1
            if os.getenv("WEAVE_OUT"):
                window.grab().save(str(Path(os.environ["WEAVE_OUT"]) / ("pull" + lang + ".png")))
            saved = json.loads(json.dumps(e.snapshot()))
            edited = e.nodes.copy()
            QTest.keyClick(v, Qt.Key_Z, Qt.ControlModifier)
            QTest.qWait(50)
            np.testing.assert_allclose(initial, e.nodes)
        QTest.mousePress(v, Qt.LeftButton, Qt.ControlModifier, center)
        assert brush.origin is not None
        QTest.mouseMove(v, end)
        QTest.keyClick(v, Qt.Key_Escape)
        QTest.mouseRelease(v, Qt.LeftButton, pos=end)
        assert not brush.rows
        warnings = []
        e.restore(None, warnings)
        e.restore(saved, warnings)
        assert brush.density.value() == 4 and brush.show_mesh.isChecked()
        assert not warnings
        np.testing.assert_allclose(edited, e.nodes)


def test_refined_pulls_preserve_seams_and_history():
    from core.weave_volume import body_mesh
    from core.weave_ffd import blank

    size = (60, 60, 60)
    base = body_mesh("Cube", size)
    pulls = np.array([[30, 1, 29, 8, 2, 0, 0], [32, 1, 29, 6, 0, 0, 1]])
    mesh = body_mesh("Cube", size, cage=(None, blank(), pulls))
    assert mesh.is_watertight and mesh.is_winding_consistent
    assert len(mesh.faces) > len(base.faces)
    assert len(mesh.face_attributes["patch"]) == len(mesh.faces)
    np.testing.assert_allclose(mesh.vertices[:len(base.vertices)], pull_surface(base.vertices, pulls))
    assert np.max(mesh.vertices[:, 0]) > 31
    for patch in np.unique(base.face_attributes["patch"]):
        assert np.count_nonzero(mesh.face_attributes["patch"] == patch) >= np.count_nonzero(
            base.face_attributes["patch"] == patch)
    from core.weave_refinement import pull_mesh
    live = pull_mesh(pull_mesh(base, pulls[0]), pulls[1])
    np.testing.assert_array_equal(mesh.faces, live.faces)
    np.testing.assert_array_equal(mesh.vertices, live.vertices)
    np.testing.assert_array_equal(mesh.face_attributes["patch"], live.face_attributes["patch"])


def test_wireframe_hides_occluded_edges():
    from types import SimpleNamespace
    from services.weave_preview import solid_preview

    vertices = np.array([[-4., -4, 1], [4, -4, 1], [0, 4, 1],
                         [-1, -1, 0], [1, -1, 0], [0, 1, 0]])
    model = SimpleNamespace(vertices=vertices, faces=np.array([[0, 1, 2], [3, 4, 5]]))
    image = solid_preview(model, np.eye(3), size=96, wireframe=True)
    model.faces = model.faces[:1]
    np.testing.assert_array_equal(image, solid_preview(model, np.eye(3), size=96, wireframe=True))
    assert np.any(image != solid_preview(model, np.eye(3), size=96))


def test_shift_mark_ctrl_drag_one_node(window):
    select_mode(window, "weave", "Weave")
    e = window.weave_editor
    e.restore(None, [])
    e.workbench.choose("body")
    brush, view = e.body.brush, e.view
    brush.show_mesh.setChecked(True)
    QTest.qWait(100)
    center = e.body.image_rect.center().toPoint()
    index, point = next(brush.visible_nodes(center))
    start = point.toPoint()
    QTest.mouseClick(view, Qt.LeftButton, Qt.ShiftModifier, start)
    QTest.qWait(80)
    assert brush.marks[brush.mark_key] == {index}
    other, pt = next(brush.visible_nodes(center + QPoint(42, 0)))
    QTest.mouseClick(view, Qt.LeftButton, Qt.ShiftModifier, pt.toPoint())
    assert brush.marks[brush.mark_key] == {index, other}
    before = e.body.mesh.vertices.copy()
    faces = e.body.mesh.faces.copy()
    end = start + QPoint(5, -2)
    for cancel in (True, False):
        QTest.mousePress(view, Qt.LeftButton, Qt.ControlModifier, start)
        assert brush.node == index
        QTest.mouseMove(view, end)
        if cancel:
            QTest.keyClick(view, Qt.Key_Escape)
        QTest.mouseRelease(view, Qt.LeftButton, Qt.ControlModifier, end)
        QTest.qWait(80)
        np.testing.assert_array_equal(faces, e.body.mesh.faces)
        moved = np.flatnonzero(np.any(before != e.body.mesh.vertices, axis=1))
        assert moved.tolist() == ([] if cancel else [index])
    edited = e.body.mesh.vertices.copy()
    if os.getenv("WEAVE_OUT"):
        window.grab().save(str(Path(os.environ["WEAVE_OUT"]) / "marks.png"))
    saved = json.loads(json.dumps(e.snapshot()))
    QTest.keyClick(view, Qt.Key_Z, Qt.ControlModifier)
    np.testing.assert_array_equal(before, e.body.mesh.vertices)
    QTest.mouseClick(view, Qt.LeftButton, Qt.ShiftModifier, start)
    assert brush.marks[brush.mark_key] == {other}
    warnings = []
    e.restore(saved, warnings)
    assert not warnings
    assert brush.marks[brush.mark_key] == {index, other}
    np.testing.assert_array_equal(edited, e.body.mesh.vertices)


@pytest.mark.parametrize("resolution", [24, 36, 48, 64, 80])
def test_body_density_survives_resize_profile_and_pull(resolution):
    from core.weave_ffd import blank
    from core.weave_shape import default_profile
    from core.weave_volume import body_mesh

    profile = default_profile()
    profile["stack"].append(["Twist", 45, 0, 100, True])
    base = body_mesh("Cylinder", (60, 60, 60), n=resolution)
    pulls = np.array([[35, 0, 0, 10, 7, 2, 1]])
    changed = body_mesh("Cylinder", (70, 70, 90), profile=profile,
                        cage=(None, blank(), pulls), n=resolution)
    assert len(changed.vertices) >= len(base.vertices)
    assert len(changed.faces) >= len(base.faces)
    assert changed.metadata["base_count"] == len(base.vertices)
    assert changed.is_winding_consistent
    assert len(changed.face_attributes["patch"]) == len(changed.faces)
    assert changed.is_watertight


@pytest.mark.parametrize("shape", ["Sphere", "Cube", "Cylinder"])
def test_pull_limits_local_stretch(shape):
    from core.weave_volume import body_mesh
    from core.weave_refinement import pull_mesh

    base = body_mesh(shape, (60, 60, 60))
    stroke = [30, 0, 0, 15, 15, 0, 0]
    mesh = pull_mesh(base, stroke)
    assert len(mesh.faces) > len(base.faces)
    assert mesh.is_watertight and mesh.is_winding_consistent
    limits = mesh.face_attributes["pull_size"]
    assert np.all(mesh.area_faces * 2 <= 1.4 * limits[:, 1])
    edges = mesh.vertices[mesh.edges]
    lengths = np.linalg.norm(edges[:, 0] - edges[:, 1], axis=1)
    assert np.all(lengths.reshape(-1, 3).max(axis=1) <= 1.25 * np.sqrt(limits[:, 0]))
    # Original nodes retain their indices and the opposite side stays untouched.
    np.testing.assert_allclose(mesh.vertices[:len(base.vertices)], pull_surface(base.vertices, [stroke]))
    def opposite(m):
        return m.faces[(m.triangles[:, :, 0] < 0).all(axis=1)]
    np.testing.assert_array_equal(opposite(mesh), opposite(base))


def test_small_brush_samples_between_nodes():
    from core.weave_volume import body_mesh
    from core.weave_refinement import pull_mesh

    mesh = body_mesh("Cube", (60, 60, 60), n=24)
    center = mesh.triangles_center[np.linalg.norm(mesh.triangles_center - [30, 0, 0], axis=1).argmin()]
    stroke = [*center, 2, 4, 0, 0]
    np.testing.assert_array_equal(pull_surface(mesh.vertices, [stroke]), mesh.vertices)
    changed = pull_mesh(mesh, stroke)
    assert changed.is_watertight and changed.is_winding_consistent
    assert changed.vertices[:, 0].max() > 32
