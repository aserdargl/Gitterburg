import os

import numpy as np
import pytest
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt

from services import anatomy_atlas as atlas
from services.anatomy_motion import BONES, INDEX, JOINTS, assembly, bindings, matrices
from source_behavior_fixtures import behavior_window, select_mode  # noqa: F401


def test_all_joint_limits_and_assemblies():
    for key, joint in JOINTS.items():
        assert INDEX[joint.child] in assembly(key)
        for angle in joint.limits:
            frames = matrices({key: angle})
            np.testing.assert_allclose(frames[joint.parent], np.eye(4))
            rigid = frames[joint.child][:3, :3]
            assert np.isclose(np.linalg.det(rigid), 1)
            assert np.allclose(rigid, np.eye(3)) == (angle == 0)
        for value in (joint.limits[0]-1, joint.limits[1]+1, float("nan")):
            with pytest.raises(ValueError):
                matrices({key: value})


def test_tissues_and_chain():
    for index, (kind, name, _) in enumerate(atlas.PARTS):
        if kind == "3":
            influence = bindings(index)
            assert all(b in BONES for b, _ in influence)
            np.testing.assert_allclose(sum(w for _, w in influence), 1, atol=1e-6)
    frames = matrices({"Knee.l": 90})
    np.testing.assert_allclose(frames["Femur.l"], np.eye(4))
    np.testing.assert_allclose(frames["Tibia.r"], np.eye(4))
    np.testing.assert_allclose(frames["Tibia.l"], frames["Talus.l"])
    assert not np.allclose(frames["Patella.l"], frames["Tibia.l"])
    both = matrices({"Hip.l": 35, "Knee.l": 90})
    np.testing.assert_allclose(both["Talus.l"], both["Femur.l"] @ frames["Talus.l"])
    for prefix in ("Anterior", "Posterior"):
        i = INDEX[prefix+" cruciate ligament.l"]
        rest, faces = atlas.surface(i, atlas.DEFAULT)
        moved, after = atlas.surface(i, atlas.DEFAULT, frames)
        assert np.array_equal(faces, after)
        top, bottom = np.argmax(rest[:, 2]), np.argmin(rest[:, 2])
        np.testing.assert_allclose(moved[top], rest[top])
        np.testing.assert_allclose(moved[bottom], frames["Tibia.l"][:3] @ np.r_[rest[bottom], 1])
        assert np.linalg.norm(moved[bottom]-rest[bottom]) > 10


def test_motion_ui(window, tmp_path, monkeypatch):
    monkeypatch.setattr(atlas, "app_data_dir", lambda **kwargs: tmp_path)
    select_mode(window, "regions", "Region Studio")
    monkeypatch.setattr(window, "apply_render_settings", lambda **kw: None)
    window.current_language = "TR"
    window.apply_language()
    motion = window.anatomy_panel.motion
    motion.group.setChecked(True)
    panel = window.anatomy_panel
    panel.pick.click()
    canvas = panel.picker.canvas
    for width, height in ((1120, 700), (1360, 880)):
        window.resize(width, height)
        QTest.qWait(120)
        if path := os.getenv("ANATOMY_IMAGE"):
            window.grab().save(f"{path}-body{width}.png")
    knee = next(point for key, point, _ in canvas.markers() if key == "Knee.l")
    assert canvas.hit(knee) == "Knee.l"
    QTest.mouseClick(canvas, Qt.LeftButton, pos=knee.toPoint())
    regions = window.region_studio_project.regions
    assert len(regions) == 22
    motion.add.click()
    assert len(regions) == 22
    motion.slider.setValue(900)
    QTest.qWait(250)
    assert motion.angle.value() == 90 and motion.apply.isEnabled()
    assert len(list(tmp_path.rglob("*.stl"))) == 22
    motion.apply.click()
    assert all(atlas.state(r.input)[2] == {"Knee.l": 90} for r in regions)
    motion.joint.setCurrentIndex(motion.joint.findData("Knee.r"))
    assert not motion.angle.isEnabled()
    motion.joint.setCurrentIndex(0)
    assert motion.angle.value() == 90
    if path := os.getenv("ANATOMY_IMAGE"):
        for width, height in ((1120, 700), (1360, 880)):
            window.resize(width, height)
            QTest.qWait(200)
            window.grab().save(f"{path}-motion{width}.png")
    motion.reset.click()
    motion.apply.click()
    assert all(not atlas.state(r.input)[2] for r in regions)
    panel.pick.click()
    QTest.qWait(120)
    from PySide6.QtCore import QPointF
    rect = canvas.bounds(0)
    point = rect.topLeft() + QPointF(800-2*92, 3500-2*650)*(rect.width()/1600)
    assert canvas.hit(point) == INDEX["Femur.r"]
    assert INDEX["Femur.r"] in canvas.layers(point)
    QTest.mouseClick(canvas, Qt.LeftButton, pos=point.toPoint())
    assert regions[-1].name == "Femur.r"
    panel.pick.click()
    QTest.qWait(100)
    picker = panel.picker
    picker.skin.setChecked(True)
    rect = canvas.bounds(0)
    point = rect.topLeft() + QPointF(800-2*92, 3500-2*650)*(rect.width()/1600)
    knee = next(pos for key, pos, _ in canvas.markers() if key == "Knee.l")
    for pos in (knee, point, knee, knee):
        QTest.mouseClick(canvas, Qt.LeftButton, Qt.ControlModifier, pos.toPoint())
    assert set(picker.chosen) == {"Knee.l", INDEX["Femur.r"]}
    picker.oblique.click()
    picker.oblique.click()
    assert len(picker.chosen) == 2 and len(regions) == 23
    if path := os.getenv("ANATOMY_IMAGE"):
        for width, height in ((1120, 700), (1360, 880)):
            window.resize(width, height)
            QTest.qWait(150)
            window.grab().save(f"{path}-multi{width}.png")
    picker.add.click()
    assert not picker.chosen and len(regions) == 25
    assert {r.name for r in regions[-2:]} == {"Skin Leg.l", "Skin Leg.r"}
    assert all(atlas.state(r.input) for r in regions)
    panel.target.setCurrentIndex(panel.target.count()-1)
    assert panel.kind.currentIndex() == 2
    panel.pick.click()
    picker.choose("Elbow.r", True)
    picker.choose(INDEX["Humerus.r"], True)
    picker.choose("Knee.l", True)
    QTest.qWait(150)
    if path := os.getenv("ANATOMY_IMAGE"):
        window.grab().save(f"{path}-tissue.png")
    picker.clear.click()
    assert not picker.chosen and not picker.add.isEnabled()
    picker.choose("Hip.l", True)
    picker.back.click()
    assert not picker.chosen and len(regions) == 25
