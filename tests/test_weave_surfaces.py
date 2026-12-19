"""Surface seams, interlacing, custom repeats and project compatibility."""
import json
import os
from pathlib import Path

import numpy as np
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from source_behavior_fixtures import behavior_window, select_mode  # noqa: F401

from core.weave import network
from core.weave_density import default_density
from core.weave_shape import default_profile, shape_network
from core.weave_surfaces import SHAPES, SURFACES, PATTERNS, DEFAULT_TILE, surface_height


@pytest.mark.parametrize("shape", SHAPES)
@pytest.mark.parametrize("pattern", PATTERNS)
def test_all_weaves(shape, pattern):
    points, edges, spans = network(shape, (60, 40, 80), (12, 8, 4), pattern)
    assert len(np.unique(points.round(8), axis=0)) == len(points)
    assert np.isfinite(points).all()
    if pattern == "Nodes":
        assert not edges and not spans
        return
    assert {i for edge in edges for i in edge} == set(range(len(points)))
    assert all(i < j for i, j in edges)
    for (a, b), curve in spans.items():
        assert (a, b) in edges and np.isfinite(curve).all()
        np.testing.assert_allclose(curve[[0, -1]], points[[a, b]], atol=1e-10)


@pytest.mark.parametrize("shape", SURFACES)
def test_curved_surface_density_and_axis(shape):
    size = 60, 40, 80
    args = shape, size, (12, 8, 4), "Basket"
    original, edges, _ = network(*args)
    d = default_density()
    d.update(mode="Adaptive", bands=[[25, 60, 2, 5, 0, 225, True]])
    profile = default_profile()
    profile["axis"][1][1] = 10
    points, changed, spans = network(*args, density=d, profile=profile)
    assert edges == changed
    assert not np.allclose(points, original)
    nodes, paths = shape_network(points, edges, spans, surface_height(shape, size), profile)
    assert np.isfinite(nodes).all()
    assert np.isfinite(np.concatenate(list(paths.values()))).all()


def test_seam_and_dimensions():
    def points(shape):
        return network(shape, (60, 40, 80), (12, 8, 4), "Grid")[0]
    torus, edges, _ = network("Torus", (60, 40, 80), (12, 8, 4), "Grid")
    assert len(torus) == 96 and len(edges) == 192
    np.testing.assert_allclose((np.linalg.norm(torus[:, :2], axis=1)-50)**2 + torus[:, 2]**2, 400)
    assert len(points("Cone")) == 98
    assert np.ptp(points("Capsule")[:, 2]) == pytest.approx(140)
    np.testing.assert_allclose(np.ptp(points("Superellipsoid"), axis=0), [60, 40, 80])
    hourglass = points("Hyperboloid")
    assert np.ptp(hourglass[hourglass[:, 2] == 0, 0]) == pytest.approx(33)


def test_custom_repeat_flips_only_matching_cells():
    args = "Cylinder", (60, 40, 80), (12, 8, 4)
    points, edges, before = network(*args, "Twill")
    tile = DEFAULT_TILE.copy()
    tile[0] ^= 1
    _, changed, after = network(*args, "Custom", tile=tile)
    assert changed == edges
    assert sum(not np.allclose(line, after[k]) for k, line in before.items()) == 12
    assert network(*args, "Spiral R")[1] != network(*args, "Spiral L")[1]


def test_pattern_editor(window):
    select_mode(window, "weave", "Weave")
    e = window.weave_editor
    window.current_language = "TR"
    window.apply_language()
    e.restore(None, [])
    e.workbench.buttons["network"].click()
    assert e.workbench.current == "network"
    e.edit.setChecked(False)
    e.fields[5].setValue(20)
    e.fields[6].setValue(12)
    e.fields[1].setCurrentIndex(PATTERNS.index("Custom"))
    controls = e.pattern_controls
    e.fields[0].setCurrentIndex(SHAPES.index("Torus"))
    e.fields[3].setValue(26)
    controls.cells[0].click()
    controls.lift.setValue(17)
    assert e.options["tile"][0] != DEFAULT_TILE[0]
    edge = next(iter(e.edges))
    e.select_path(edge)
    e.remove.click()
    e.pick(0)
    e.pick(1)
    e.add.click()
    state = json.loads(json.dumps(e.snapshot()))
    for name in SURFACES:
        e.fields[0].setCurrentIndex(SHAPES.index(name))
        QTest.qWait(90)
        assert controls.tile.isVisible()
        if os.getenv("WEAVE_SURFACES"):
            window.grab().scaledToWidth(1100, Qt.SmoothTransformation).save(
                str(Path(os.environ["WEAVE_SURFACES"])/f"weave_{name}.png"))
    warnings = []
    e.restore(state, warnings)
    assert not warnings and e.shape == "Torus"
    assert edge not in e.edges and len(e.curves) == 1
    assert controls.lift.value() == 17 and not controls.cells[0].isChecked()
    e.restore({"fields": [0, 3, 60, 40, 80, 12, 6, 4, 3]}, warnings)
    assert not warnings and e.shape == "Sphere"
    assert e.network_args[-1] == "Woven"


def test_coarse_torus_crossing_midpoints_on_tube():
    _, _, spans = network("Torus", (60, 26, 80), (8, 4, 4), "Custom")
    curves = list(spans.values())
    for a, b in zip(curves[::2], curves[1::2]):
        center = (a[6]+b[6])/2
        assert np.hypot(np.linalg.norm(center[:2])-43, center[2]) == pytest.approx(13)
        assert np.linalg.norm(a[6]-b[6]) > 0


@pytest.mark.parametrize("pattern,first", [("Woven", -1), ("Reverse Woven", 1)])
def test_alternating_cylinder_crossings(pattern, first):
    pairs = []
    points, _, spans = network("Cylinder", (40, 40, 60), (8, 6, 2), pattern,
                               caps=("Open", "Open"), intersections=pairs)
    assert len(pairs) == 48
    for forward, backward in pairs:
        row = round((points[list(forward), 2].min() + 30) / 10)
        sign = first * (-1)**row
        assert sign * (np.linalg.norm(spans[forward][6, :2]) - 20) > 0
        assert sign * (np.linalg.norm(spans[backward][6, :2]) - 20) < 0


@pytest.mark.parametrize("phase", ["Woven", "Reverse Woven"])
def test_single_over_under_menu_preserves_project_phase(window, phase):
    select_mode(window, "weave", "Weave")
    e = window.weave_editor
    e.restore(None, [])
    e.workbench.choose("network")
    e.fields[0].setCurrentIndex(SHAPES.index("Box"))
    state = e.snapshot()
    state["fields"][1] = PATTERNS.index(phase)
    state["caps"]["Box"] = [phase, phase]
    state["advanced"]["Box"]["sides"] = [phase]*4
    warnings = []
    e.restore(state, warnings)
    assert not warnings
    window.current_language = "EN"
    window.apply_language()
    for combo in (e.fields[1], e.cap_panel.top, e.cap_panel.bottom, *e.advanced.faces):
        names = [combo.itemText(i) for i in range(combo.count())]
        assert names.count("Over/under") == 1 and "Under/over" not in names
        assert combo.currentData() == phase
    assert e.snapshot()["fields"][1] == PATTERNS.index(phase)
    assert e.network_args[-1] == phase
    if os.getenv("WEAVE_MENU_IMAGE"):
        e.fields[1].showPopup()
        QTest.qWait(100)
        e.fields[1].view().grab().save(os.environ["WEAVE_MENU_IMAGE"])
        e.fields[1].hidePopup()
