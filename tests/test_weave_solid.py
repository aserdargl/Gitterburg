import json
import os
from pathlib import Path
from time import monotonic, sleep
from PySide6.QtWidgets import QApplication

import numpy as np
import pytest
import trimesh
from PySide6.QtCore import Qt

from services.mesh_exporter import export_model_mesh
from services.task_cancellation import TaskCancelledError
from services.weave_solid import SolidSettings, build_weave_solid
from source_behavior_fixtures import behavior_window, select_mode  # noqa: F401


def mesh(model):
    solid = trimesh.Trimesh(model.vertices, model.faces, process=False)
    assert solid.is_volume and solid.is_watertight and solid.is_winding_consistent
    assert solid.volume == pytest.approx(model.stats.solid_volume)
    return solid


@pytest.mark.parametrize("name,area", [("Circle", np.pi), ("Square", 4),
                                       ("Ellipse", np.pi*.75), ("Rectangle", 3)])
def test_section(name, area):
    spec = SolidSettings(name, 2, 1.5, 100, 0, 8)
    tube = mesh(build_weave_solid([[[0, 0, 0], [0, 0, 40]]], spec))
    cut = tube.section([0, 0, 1], [0, 0, 20])
    loop = cut.discrete[0][:, :2]
    assert abs(np.sum(loop[1:, 0]*loop[:-1, 1]-loop[:-1, 0]*loop[1:, 1]))/2 == pytest.approx(area, rel=.06)


def test_union_clearance_and_joint():
    lines = [[[-6, 0, 0], [6, 0, 0]], [[0, -6, 0], [0, 6, 0]]]
    joined = mesh(build_weave_solid(lines, SolidSettings()))
    assert joined.body_count == 1
    separated = mesh(build_weave_solid([lines[0], np.array(lines[1])+[0, 0, 3]], SolidSettings()))
    assert separated.body_count == 2
    assert separated.volume > joined.volume
    assert mesh(build_weave_solid(lines, SolidSettings(joint=4))).volume > joined.volume


def test_variable_thickness_and_chunks():
    paths = [[[0, 0, 0], [0, 0, 40]]]
    spec = SolidSettings(top=200)
    solid = mesh(build_weave_solid(paths, spec))
    other = mesh(build_weave_solid(paths, spec, chunked=True))
    assert solid.volume == pytest.approx(other.volume, rel=1e-5)
    assert solid.section([0, 0, 1], [0, 0, 35]).length > 1.5*solid.section([0, 0, 1], [0, 0, 5]).length


@pytest.mark.parametrize("fmt", ["STL", "3MF"])
def test_roundtrip(fmt, tmp_path):
    model = build_weave_solid([[[1, 0, 0], [4, 2, 1], [7, 2, 3]]], SolidSettings("Rectangle", 2, 1))
    path = tmp_path/("weave."+fmt.lower())
    export_model_mesh(str(path), model, fmt)
    if fmt == "3MF":
        from zipfile import ZipFile
        import xml.etree.ElementTree as ET
        from services.three_mf_package_constants import THREE_MF_MODEL_PATH
        with ZipFile(path) as package:
            root = ET.fromstring(package.read(THREE_MF_MODEL_PATH))
        xyz = [[float(v.attrib[k]) for k in "xyz"] for v in root.iterfind(".//{*}vertex")]
        faces = [[int(f.attrib[k]) for k in ("v1", "v2", "v3")] for f in root.iterfind(".//{*}triangle")]
        imported = trimesh.Trimesh(xyz, faces, process=False)
    else:
        imported = trimesh.load_mesh(path)
    assert imported.is_volume and imported.volume == pytest.approx(model.stats.solid_volume, rel=1e-4)


def test_empty_and_budget():
    with pytest.raises(ValueError):
        build_weave_solid([], SolidSettings())
    with pytest.raises(ValueError):
        build_weave_solid([[[0, 0, 0], [10000, 10000, 10000]]], SolidSettings())
    with pytest.raises(TaskCancelledError):
        build_weave_solid([[[0, 0, 0], [1, 0, 0]]], SolidSettings(), cancel=lambda: True)


@pytest.mark.parametrize("joint,hollow", [(3.4, False), (0., False), (0., True)])
def test_generate_weave(window, joint, hollow):
    select_mode(window, "weave", "Weave")
    window.current_language = "TR"
    window.apply_language()
    e = window.weave_editor
    e.restore(None, [])
    e.grid.setChecked(False)
    e.edit.setChecked(False)
    e.fields[0].setCurrentIndex(9)
    e.fields[5].setValue(16)
    e.fields[6].setValue(10)
    e.cap_panel.group.setChecked(False)
    panel = e.solid
    e.workbench.choose("solid")
    panel.fill.setCurrentIndex(int(hollow))
    panel.width.setValue(2.8)
    panel.joint.setValue(joint)
    panel.top.setValue(85)
    e.select_path(next(iter(e.edges)))
    e.remove.click()
    e.pick(1)
    e.pick(4)
    e.add.click()
    calls = []
    assert not window.ensure_product_for_action(lambda: calls.append(1))
    panel.generate.click()
    deadline = monotonic()+45
    while panel.pending and monotonic() < deadline:
        QApplication.processEvents()
        sleep(.01)
    assert panel.current(), panel.info.text()
    model = window.current_model
    assert model.profile["weave"]["hollow"] is hollow
    assert model.profile["strand_count"] == len(e.edges)+1
    assert window.current_mesh is not None
    assert window.right_preview_stack.currentWidget() is panel.image_view
    assert not panel.image_view.image.isNull()
    mesh(model)
    assert window.ensure_product_for_action(lambda: calls.append(1)) and calls == [1]
    if os.getenv("WEAVE_SOLID"):
        folder = Path(os.environ["WEAVE_SOLID"])
        name = "weave_solid.png" if joint else "weave_flat.png"
        window.grab().scaledToWidth(1100, Qt.SmoothTransformation).save(str(folder/name))
        window._export_current_mesh_files(str(folder/"weave_example.stl"), model, window.current_mesh, "STL")
        window._export_current_mesh_files(str(folder/"weave_example.3mf"), model, window.current_mesh, "3MF")
    panel.geometry.click()
    assert e.workbench.current == "body" and panel.current()
    e.workbench.buttons["spline"].click()
    assert not e.workbench.shaping
    assert window.right_preview_stack.currentWidget() is e.view
    state = json.loads(json.dumps(e.snapshot()))
    e.pick(1)
    e.pick(4)
    assert e.remove.isEnabled()
    e.remove.click()
    assert not panel.current()
    panel.width.setValue(3)
    assert not window.ensure_product_for_action(lambda: calls.append(2))
    assert calls == [1]
    warnings = []
    e.restore(state, warnings)
    assert not warnings and panel.width.value() == 2.8
    state.pop("solid")
    e.restore(state, warnings)
    assert not warnings and panel.settings() == SolidSettings()


@pytest.mark.parametrize("section", ["Circle", "Ellipse", "Square", "Rectangle"])
def test_zero_joint_flat_ends_and_continuous_wire(section):
    paths = [[[0, 0, 0], [0, 0, .1], [0, 0, 10]], [[0, 0, 10], [0, 0, 19.9], [0, 0, 20]]]
    solid = mesh(build_weave_solid(paths, SolidSettings(section, joint=0, mesh_mm=.2)))
    assert solid.body_count == 1
    np.testing.assert_allclose(solid.bounds[:, 2], [0., 20.], atol=.01)


def test_weave_mesh_bar(window):
    select_mode(window, "weave", "Weave")
    editor = window.weave_editor
    editor.restore(None, [])
    editor.workbench.choose("solid")
    panel = editor.solid
    combo = window.sticky_mesh_quality_combo
    combo.setCurrentIndex(combo.findData("moderate"))
    window.sticky_mesh_unit_combo.setCurrentText("mm")
    assert panel.resolution.caption.toolTip() == panel.resolution.toolTip()
    assert "mm" in panel.resolution.toolTip()
    assert window.sticky_mesh_auto_btn.isVisible() and combo.isVisible()
    assert panel.settings().pitch == pytest.approx(.4)
    combo.setCurrentIndex(combo.findData("fine"))
    assert panel.settings().pitch == pytest.approx(.3)
    combo.setCurrentIndex(combo.findData("moderate"))
    panel.resolution.setValue(8)
    assert window.sticky_mesh_input.value() == pytest.approx(.25)
    window.sticky_mesh_auto_btn.click()
    assert window.sticky_mesh_input.isVisible() and window.sticky_mesh_input.isEnabled()
    assert not panel.resolution.isEnabled()
    window.sticky_mesh_input.setValue(.2)
    state = editor.snapshot()
    editor.restore(state, [])
    assert panel.settings().mesh_mm == pytest.approx(.2)
    result = build_weave_solid([[[0, 0, 0], [0, 0, 8]]], panel.settings())
    assert result.profile["mesh_pitch"] == pytest.approx(.2)
    window.sticky_mesh_auto_btn.click()
    assert panel.resolution.isEnabled() and panel.settings().pitch == pytest.approx(.25)


@pytest.mark.parametrize("section", ["Circle", "Ellipse", "Square", "Rectangle"])
def test_open_hollow_strand(section):
    paths = [[[0, 0, 0], [0, 0, 12]]]
    spec = SolidSettings(section, hollow=True, wall=.4, mesh_mm=.1)
    tube = mesh(build_weave_solid(paths, spec))
    assert tube.euler_number == 0
    assert len(tube.section([0, 0, 1], [0, 0, 6]).discrete) == 2
    area = np.prod(spec.axes) - np.prod(spec.axes-spec.wall)
    area *= np.pi if section in ("Circle", "Ellipse") else 4
    assert tube.volume == pytest.approx(12*area, rel=.04)
    assert mesh(build_weave_solid(paths, spec, chunked=True)).volume == pytest.approx(tube.volume, rel=1e-5)


def test_hollow_crossing_and_limits():
    lines = [[[-5, 0, 0], [5, 0, 0]], [[0, -5, 0], [0, 5, 0]]]
    tube = mesh(build_weave_solid(lines, SolidSettings(hollow=True, wall=.4)))
    assert tube.body_count == 1 and tube.euler_number == -4
    with pytest.raises(ValueError, match="Wall"):
        build_weave_solid(lines, SolidSettings(hollow=True, wall=1))
    with pytest.raises(ValueError, match="spacing"):
        build_weave_solid(lines, SolidSettings(hollow=True, mesh_mm=.4))


def test_solid_tool_and_hollow_restore(window):
    from PySide6.QtTest import QTest
    select_mode(window, "weave", "Weave")
    e = window.weave_editor
    e.restore(None, [])
    QTest.qWait(150)
    e.workbench.buttons["network"].click()
    paths = list(e.solid.paths())
    e.workbench.buttons["solid"].click()
    panel = e.solid
    QTest.qWait(100)
    assert panel.group.isVisible() and panel.group.isChecked()
    assert not panel.settings().hollow and not panel.wall.isVisible()
    panel.fill.setCurrentIndex(1)
    panel.wall.setValue(.35)
    state = json.loads(json.dumps(e.snapshot()))
    panel.fill.setCurrentIndex(0)
    warnings = []
    e.restore(state, warnings)
    assert not warnings and e.workbench.current == "solid"
    assert panel.wall.isVisible() and panel.settings().wall == .35 and panel.settings().hollow
    assert len(paths) == len(list(panel.paths()))
    for a, b in zip(paths, panel.paths()):
        np.testing.assert_allclose(a, b)
    QApplication.processEvents()
    if os.getenv("WEAVE_HOLLOW_IMAGE"):
        window.grab().scaledToWidth(1100, Qt.SmoothTransformation).save(os.environ["WEAVE_HOLLOW_IMAGE"])


@pytest.mark.parametrize("accept", [False, True])
def test_grid_warning_consent(window, monkeypatch, accept):
    from PySide6.QtWidgets import QMessageBox
    from ui_components import weave_solid_panel
    select_mode(window, "weave", "Weave")
    editor = window.weave_editor
    editor.restore(None, [])
    editor.workbench.choose("solid")
    panel = editor.solid
    panel.set_mesh(None)
    panel.width.setValue(2)
    panel.resolution.setValue(8)
    chunk = window.chunked_generation.button
    old_chunk = chunk.isChecked()
    chunk.setChecked(False)
    monkeypatch.setattr(window, "_auto_mesh_quality", lambda: "moderate")
    monkeypatch.setattr(panel, "paths", lambda: iter([np.array([[0., 0., 0.], [160., 160., 160.]])]))
    original = panel.parameters()
    calls = []

    real_question = weave_solid_panel.show_question_box

    def ask(parent, title, message, **kwargs):
        from PySide6.QtCore import QTimer
        calls.append((message, kwargs, panel.arrows.fields, panel.parameters()))
        if os.getenv("WEAVE_WARNING_IMAGE"):
            window.grab().save(os.environ["WEAVE_WARNING_IMAGE"])
        def respond():
            box = next(w for w in QApplication.topLevelWidgets() if isinstance(w, QMessageBox) and w.isVisible())
            box.button(QMessageBox.Yes if accept else QMessageBox.No).click()

        QTimer.singleShot(100, respond)
        return real_question(parent, title, message, **kwargs)

    monkeypatch.setattr(weave_solid_panel, "show_question_box", ask)
    try:
        panel.start()
        deadline = monotonic()+15
        while panel.pending and monotonic() < deadline:
            QApplication.processEvents()
            sleep(.01)
        assert len(calls) == 1, panel.info.text()
        message, kwargs, fields, before = calls[0]
        assert message.startswith(("Grid too large", "Izgara")) and before == original
        assert kwargs["default_button"] == QMessageBox.No
        assert panel.resolution in fields and chunk in fields and not chunk.isChecked()
        assert panel.resolution.value() == (5 if accept else 8)
        assert panel.width.value() == 2
        assert panel.arrows.timer.isActive() != accept
    finally:
        panel.arrows.stop()
        chunk.setChecked(old_chunk)
        editor.restore(None, [])


@pytest.mark.parametrize("spec, field", [
    (SolidSettings(resolution=4, width=.5), "width"),
    (SolidSettings(mesh_mm=.1), "mesh_mm"),
    (SolidSettings(hollow=True, wall=1.2), "wall"),
    (SolidSettings(hollow=True, mesh_mm=.4), "mesh_mm"),
])
def test_weave_setting_proposals(spec, field):
    from services.weave_corrections import propose_settings
    from services.weave_solid import prepare_grid, SolidSettingError
    size = 10 if spec.hollow else 120
    paths = [[[0., 0., 0.], [size, size, size]]]
    options = dict(chunked=False, cancel=None, welds=None, design=None, plates=())
    with pytest.raises(SolidSettingError) as failure:
        prepare_grid(paths, spec, **options)
    proposed = propose_settings(paths, spec, failure.value, 1., .001, **options)
    assert getattr(proposed, field) != getattr(spec, field)
    prepare_grid(paths, proposed, **options)


@pytest.mark.parametrize("hollow", [False, True])
def test_micron_crossing_scales_like_millimetres(hollow):
    paths = np.array([[[-10., 0, 0], [10., 0, 0]], [[0, -10., 0], [0, 10., 0]]])
    normal = mesh(build_weave_solid(paths, SolidSettings(width=4, wall=1, hollow=hollow)))
    micro = mesh(build_weave_solid(paths*.0001, SolidSettings(width=.0004, wall=.0001, hollow=hollow)))
    assert micro.volume == pytest.approx(normal.volume*1e-12, rel=1e-5, abs=0)
    assert micro.area == pytest.approx(normal.area*1e-8, rel=1e-5, abs=0)


def test_micron_weave_generation_and_restore(window, monkeypatch):
    from PySide6.QtTest import QTest

    select_mode(window, "weave", "Weave")
    e = window.weave_editor
    e.restore(None, [])
    w, s = e.workbench, e.solid
    w.buttons["body"].click()
    e.body.shape.setCurrentIndex(1)
    e.body.diameter.setValue(.04)
    e.body.height.setValue(.06)
    w.buttons["network"].click()
    e.fields[1].setCurrentIndex(0)
    e.fields[5].setValue(8)
    e.fields[6].setValue(4)
    w.buttons["solid"].click()
    s.width.setValue(.00425)
    s.wall.setValue(.00075)
    s.fill.setCurrentIndex(1)
    s.resolution.setValue(6)
    QTest.qWait(100)
    assert "4.25" in s.microns.text() and s.microns.isVisible(), (s.width.value(), s.microns.text(), w.current, w.isVisible())
    assert s.parameters().pitch == pytest.approx(.000375)
    window.sticky_mesh_auto_btn.click()
    window.sticky_mesh_input.setValue(.00035)
    assert s.manual_mm == pytest.approx(.00035)
    for unit in ("um", "mm"):
        window.sticky_mesh_unit_combo.setCurrentText(unit)
        assert s.manual_mm == pytest.approx(.00035)
    w.buttons["thickness"].click()
    e.advanced.minimum.setValue(.00125)
    s.top.setValue(90)
    saved = json.loads(json.dumps(e.snapshot()))
    e.restore(None, [])
    warnings = []
    e.restore(saved, warnings)
    assert not warnings and w.current == "thickness"
    assert s.width.value() == .00425 and s.wall.value() == .00075
    assert e.advanced.minimum.value() == .00125 and s.top.value() == 90
    assert s.manual_mm == pytest.approx(.00035)
    assert e.size[0] == .04 and e.size[2] == .06
    w.buttons["solid"].click()
    QTest.qWait(80)
    if os.getenv("WEAVE_WORKBENCH_IMAGE"):
        w.grab().save(os.environ["WEAVE_WORKBENCH_IMAGE"] + ".micro.png")
    monkeypatch.setattr("ui_components.weave_solid_panel.show_question_box", lambda *a, **kw: None)
    s.generate.click()
    end = monotonic() + 45
    while s.pending and monotonic() < end:
        QApplication.processEvents()
        sleep(.01)
    assert s.current(), s.info.text()
    result = mesh(window.current_model)
    assert .04 < result.extents[0] < .05
    assert window.current_model.profile["mesh_pitch"] == pytest.approx(.00035)
    assert "0.00 mm\u00b3" not in s.info.text()
    e.restore(None, [])
