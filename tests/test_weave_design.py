"""Parametric Weave feature, export and solid regressions."""

import json
import os
from pathlib import Path

import numpy as np
import pytest
import trimesh
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from source_behavior_fixtures import behavior_window, select_mode  # noqa: F401

from core.weave import network
from core.weave_density import checked_curve, default_density
from core.weave_design import defaults, topology, validate_topology, plate_frames, preset, PRESETS, checked_design
from services.weave_solid import SolidSettings, build_weave_solid
from services.weave_report import clearance, export_graph


def test_presets_limits():
    for index in range(len(PRESETS)):
        checked_curve("Z", preset(index))
    with pytest.raises(ValueError):
        checked_design({"limits": [2.0, 1.0]})


def test_poles_sides_and_adaptive():
    d = defaults()
    d.update(adaptive=True, polar=[15, 30])
    density = dict(default_density(), curves={"Z": preset(3)})
    div, extra = topology("Sphere", (12, 6, 3), d, density, False, True, [])
    assert div[1] > 6 and len(set(extra["rings"])) > 1
    pts, edges, _ = network("Sphere", (60, 40, 80), div, "Woven", density=density, **extra)
    assert {i for pair in edges for i in pair} == set(range(len(pts)))
    assert pts[:, 2].max() == pytest.approx(30 * np.cos(np.pi / 6))
    assert pts[:, 2].min() == pytest.approx(-30 * np.cos(np.pi / 12))
    pts, edges, _ = network(
        "Box", (60, 40, 80), div, "Grid", sides=["Open", "Open", "Open", "Cross"], caps=["Open", "Open"]
    )
    assert np.all(pts[:, 1] == 20)


@pytest.mark.parametrize("shape", ["Box", "Cube"])
def test_adaptive_box_walls_share_both_cap_rims(shape):
    curve = dict(method="Linear", rows=[[0, .3], [100, 3]], enabled=True)
    density = dict(default_density(), curves={"Z": curve})
    div, extra = topology(shape, (6, 4, 10), dict(defaults(), adaptive=True), density, False, True, [])
    u, v, w = div
    assert v != w and len(extra["rings"]) == w + 1
    validate_topology(extra, shape, div)
    with pytest.raises(ValueError):
        validate_topology({"rings": [u] * (v + 1)}, shape, div)

    size = (10, 20, 30) if shape == "Box" else (10, 10, 10)
    walls, _, _ = network(shape, size, div, "Grid", caps=["Open", "Open"], **extra)
    np.testing.assert_allclose(np.unique(walls[:, 2]), np.linspace(-size[2]/2, size[2]/2, w + 1))
    closed, _, _ = network(shape, size, div, "Grid", **extra)
    for z in (-size[2]/2, size[2]/2):
        rim = walls[walls[:, 2] == z]
        cap = closed[closed[:, 2] == z]
        assert len(rim) == 2 * (u + v)
        assert len(cap) == (u + 1) * (v + 1)
        assert set(map(tuple, rim)) <= set(map(tuple, cap))


def test_variable_plate_union():
    d = defaults()
    d["thickness"]["curves"]["Z"] = preset(1)
    d["plates"] = [[2, 4], [2, 0]]
    plates = plate_frames("Cylinder", (20, 20, 20), d, lambda p: p)
    meshes = []
    for chunked in (False, True):
        model = build_weave_solid(
            [[[9.0, 0.0, -10.0], [9.0, 0.0, 10.0]]], SolidSettings(), design=d, plates=plates, chunked=chunked
        )
        mesh = trimesh.Trimesh(model.vertices, model.faces, process=False)
        assert mesh.body_count == 1 and mesh.is_volume
        assert len(model.profile["section_density"]) == len(model.profile["section_z"])
        assert 0 < model.stats.relative_density < 1
        assert mesh.section([0, 0, 1], [0, 0, 6]).length > mesh.section([0, 0, 1], [0, 0, -6]).length * 1.4
        assert len(mesh.section([0, 0, 1], [0, 0, -10]).discrete) == 2
        meshes.append(mesh)
    assert meshes[0].volume == pytest.approx(meshes[1].volume, rel=1e-5)


def test_graph_export_and_violations(tmp_path):
    pts = np.array([[0.0, 0, 0], [10, 0, 0], [5, -2, 0.5], [5, 2, 0.5]])
    pairs = [(0, 1), (2, 3)]
    paths = [pts[list(key)] for key in pairs]
    assert clearance(paths, 1.0, 0.0) == (1, 1)
    assert clearance(paths, 0.2, 0.4) == (0, 1)
    dst = tmp_path / "network.json"
    export_graph(dst, pts, pairs, paths, SolidSettings(), defaults())
    data = json.loads(dst.read_text())
    assert data["elements"] == [[1, 2], [3, 4]] and data["units"] == "mm"
    graph = export_graph(dst, pts, [(0, 1, 2), (1, 3)], [pts[:3], pts[[1, 3]]], SolidSettings(), defaults())
    assert graph["elements"] == [[1, 2], [2, 3], [2, 4]]


def test_design_controls(window, tmp_path, monkeypatch):
    select_mode(window, "weave", "Weave")
    e = window.weave_editor
    e.restore(None, [])
    window.current_language = "TR"
    window.apply_language()
    a = e.advanced
    e.fields[0].setCurrentIndex(3)
    e.workbench.choose("profile")
    a.axis.setCurrentText("X")
    a.units.setCurrentIndex(2)
    a.apply_curve(e.panel, preset(5))
    assert e.panel.plot.axis == "X"
    assert e.panel.x.caption.text() == "Y (%)"
    assert e.nodes.shape == e.original.shape and not np.allclose(e.nodes, e.original)
    a.overlay.click()
    a.color.setCurrentIndex(2)
    QTest.qWait(90)
    e.view.repaint()
    assert e.view.overlay.handles
    start = QPoint(*e.view.overlay.handles[6][0].round().astype(int))
    old = e.nodes.copy()
    QTest.mousePress(e.view, Qt.LeftButton, pos=start)
    QTest.mouseMove(e.view, start + QPoint(10, 15))
    QTest.mouseRelease(e.view, Qt.LeftButton, pos=start + QPoint(10, 15))
    assert not np.allclose(old, e.nodes)

    def capture(label):
        QTest.qWait(120)
        if os.getenv("WEAVE_ADV"):
            window.grab().scaledToWidth(1180, Qt.SmoothTransformation).save(
                str(Path(os.environ["WEAVE_ADV"]) / (label + ".png"))
            )

    capture("profile")
    from ui_components import weave_design_panel as design_ui

    filename = str(tmp_path / "xy.json")
    monkeypatch.setattr(design_ui, "get_save_file_name", lambda *a: filename)
    monkeypatch.setattr(design_ui, "get_open_file_name", lambda *a: filename)
    e.panel.data["sections"][2][2:] = [73.0, 37.0]
    a.file(e.panel, True)
    a.apply_curve(e.panel, preset(0))
    a.file(e.panel, False)
    assert e.panel.data["sections"][2][2:] == [73.0, 37.0]
    a.file(a.thick, False)
    assert a.thick.curve["rows"][2][1] == e.panel.data["sections"][2][1] / 100
    e.workbench.choose("solid")
    a.apply_curve(a.thick, preset(7))
    a.plates_ui[0][0].setValue(2)
    assert len(a.plates()) == 1
    assert e.design["thickness"]["curves"]["Z"]["method"] == "PCHIP"
    capture("thickness")
    a.apply_curve(a.thick, {"rows": [[0, 1.0], [50, 1.0], [100, 1.0]], "method": "PCHIP", "enabled": True})
    e.cap_settings["Box"] = ("Open", "Open")
    for face in a.faces:
        face.setCurrentIndex(1)
    assert not len(e.nodes)
    a.faces[0].setCurrentIndex(2)
    assert len(e.nodes)
    e.fields[0].setCurrentIndex(0)
    a.polar[0].setValue(25)
    a.polar[1].setValue(20)
    e.workbench.choose("density")
    a.adaptive.click()
    a.apply_curve(e.density_panel.spline, preset(3))
    assert "rings" in e.topology
    e.pick(0)
    e.pick(1)
    e.add.click()
    state = json.loads(json.dumps(e.snapshot()))
    warnings = []
    e.restore(state, warnings)
    assert not warnings and e.curves
    assert e.design["polar"] == [25, 20]
    assert e.design_options["Box"]["axis"] == "X"
    capture("adaptive")
    a.overlay.click()
    e.view.repaint()
    assert e.view.overlay.handles
    editor = e.density_panel.spline
    editor.axis.setCurrentIndex(editor.axis.findData("theta"))
    e.view.repaint()
    assert e.view.overlay.handles
    capture("angular")
    size = window.size()
    window.resize(window.minimumSize())
    capture("min")
    window.resize(size)


@pytest.mark.parametrize("edit_body", [False, True])
def test_design_product(window, tmp_path, monkeypatch, edit_body):
    from time import monotonic, sleep
    from PySide6.QtWidgets import QApplication
    from ui_components import weave_design_panel as design_ui

    select_mode(window, "weave", "Weave")
    window.current_language = "TR"
    window.apply_language()
    e = window.weave_editor
    e.restore(None, [])
    e.fields[0].setCurrentIndex(1)
    e.fields[1].setCurrentIndex(0)
    e.fields[2].setValue(18)
    e.fields[4].setValue(24)
    e.fields[5].setValue(8)
    e.fields[6].setValue(4)
    e.workbench.choose("solid")
    a = e.advanced
    a.plates_ui[0][0].setValue(2)
    a.plates_ui[0][1].setValue(4)
    a.apply_curve(a.thick, preset(1))
    e.solid.generate.click()
    end = monotonic() + 45
    while e.solid.pending and monotonic() < end:
        QApplication.processEvents()
        sleep(0.01)
    assert e.solid.current(), e.solid.info.text()
    model = window.current_model
    assert a.graph.values and not a.graph.isHidden()
    assert model.profile["reference_shape"] == "Cylinder"
    assert model.profile["reference_volume"] == pytest.approx(np.pi * 9**2 * 24)
    assert model.stats.relative_density == pytest.approx(model.stats.solid_volume / (np.pi * 9**2 * 24))
    a.material.setValue(2.0)
    assert f"{model.stats.solid_volume * 2 / 1000:.3f} g" in a.results.text()
    assert e.solid.current()
    QTest.qWait(120)
    e.workbench.scroll.ensureWidgetVisible(a.results, 0, 150)
    QTest.qWait(120)
    if os.getenv("WEAVE_ADV"):
        window.grab().scaledToWidth(1180, Qt.SmoothTransformation).save(
            str(Path(os.environ["WEAVE_ADV"]) / "solid.png")
        )
    for kind in ("json", "stl"):
        dest = tmp_path / ("design." + kind)
        monkeypatch.setattr(design_ui, "get_save_file_name", lambda *args: str(dest))
        a.output(kind)
        assert dest.stat().st_size > 84
    data = json.loads((tmp_path / "design.json").read_text())
    assert len(data["elements"]) == len(e.edges)
    assert trimesh.load_mesh(tmp_path / "design.stl").is_volume
    if os.getenv("WEAVE_TEST_SOLVER"):
        a.fem[0].setValue(0.6)
        result = tmp_path / "fem.json"
        monkeypatch.setattr(design_ui, "get_save_file_name", lambda *args: str(result))
        a.fem_buttons[1].click()
        deadline = monotonic() + 70
        while not a.fem_buttons[1].isEnabled() and monotonic() < deadline:
            QApplication.processEvents()
            sleep(0.01)
        assert result.exists(), a.fem_status.text()
        assert json.loads(result.read_text())["reaction_n"] > 0
        QTest.qWait(100)
        bar = e.workbench.scroll.verticalScrollBar()
        bar.setValue(bar.maximum())
        QTest.qWait(150)
        if os.getenv("WEAVE_ADV"):
            window.grab().scaledToWidth(1180, Qt.SmoothTransformation).save(
                str(Path(os.environ["WEAVE_ADV"]) / "solver.png")
            )
    if edit_body:
        e.solid.geometry.click()
        assert e.shape == "Cylinder" and e.solid.current()
        e.body.height.setValue(28)
    else:
        a.plates_ui[0][1].setValue(6)
    assert not e.solid.current() and a.graph.isHidden()
    assert not e.solid.show.isEnabled()
