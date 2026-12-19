"""Surface fidelity, seam closure, crossings and editor round trips."""
import json
import os

import numpy as np
import pytest
from PySide6.QtTest import QTest

from core.weave import network
from core.weave_shape import default_profile, shape_network
from core.weave_surfaces import HELICAL, PATTERNS
from services.weave_solid import SolidSettings, build_weave_solid
from source_behavior_fixtures import behavior_window, select_mode  # noqa: F401


def test_coarse_cylinder_helix_follows_radius_and_alternates():
    args = ("Cylinder", (60, 60, 80), (5, 4, 2))
    pairs = []
    points, edges, paths = network(*args, HELICAL, caps=("Open", "Open"), intersections=pairs)
    old, original, _ = network(*args, "Reverse Woven", caps=("Open", "Open"))
    np.testing.assert_array_equal(points, old)
    assert edges == original == paths.keys() and len(pairs) == 20
    for i, (a, b) in enumerate(pairs):
        first, second = paths[a], paths[b]
        assert len(first) == len(second) > 13
        m = len(first)//2
        center = (first[m]+second[m])/2
        assert np.linalg.norm(center[:2]) == pytest.approx(30)
        assert (np.linalg.norm(first[m, :2]) > 30) == (i % 2 == 0)
        for path in (first, second):
            theta = np.unwrap(np.arctan2(path[:, 1], path[:, 0]))
            assert abs(theta[-1]-theta[0]) == pytest.approx(2*np.pi/5)


def test_helical_scan_turns_faster_on_narrow_end():
    scan = np.broadcast_to(np.linspace(10., 40., 65)[:, None], (65, 128))
    pairs = []
    points, edges, paths = network("Wrap", (50, 50, 60), (8, 3, 1), HELICAL,
        lift=0, wrap=dict(scan_on=True, scan=scan.tolist(), sweep=360, upper=360), intersections=pairs)
    for path in paths.values():
        np.testing.assert_allclose(np.linalg.norm(path[:, :2], axis=1), 25+.5*path[:, 2], atol=1e-9)
    curve = paths[pairs[0][0]]
    delta = np.diff(np.unwrap(np.arctan2(curve[:, 1], curve[:, 0])))
    assert delta[0] > delta[len(delta)//2-1] > 0
    profile = default_profile()
    profile["sections"][1][1] = 75.
    nodes, changed = shape_network(points, edges, paths, 60, profile)
    for (a, b), curve in changed.items():
        np.testing.assert_allclose(curve[[0,-1]], nodes[[a,b]], atol=1e-8)


def test_helical_solid():
    nodes, edges, paths = network("Cylinder", (12, 12, 12), (6, 3, 2), HELICAL, caps=("Open", "Open"))
    model = build_weave_solid(list(paths.values()), SolidSettings(width=1.2))
    assert model.profile["mesh_topology"]["watertight"] and model.stats.solid_volume > 0


def test_helix_project(window):
    select_mode(window, "weave", "Weave")
    e = window.weave_editor
    e.restore(None, [])
    e.workbench.choose("network")
    box = e.fields[1]
    assert box.findData("Reverse Woven") >= 0
    box.setCurrentIndex(box.findData(HELICAL))
    assert e.network_args[-1] == HELICAL
    state = json.loads(json.dumps(e.snapshot()))
    assert state["fields"][1] == PATTERNS.index(HELICAL)
    warnings = []
    e.restore(state, warnings)
    assert not warnings and e.network_args[-1] == HELICAL
    for lang, name in (("TR", "Uyarlamal\u0131 Sarmal"), ("EN", HELICAL)):
        window.current_language = lang
        window.apply_language()
        QTest.qWait(80)
        assert box.currentText() == name and e.woven
        assert not e.workbench.scroll.horizontalScrollBar().maximum()
        if os.getenv("HELICAL_CAPTURE"):
            window.grab().save(os.environ["HELICAL_CAPTURE"]+lang+".png")
            box.showPopup()
            QTest.qWait(80)
            box.view().grab().save(os.environ["HELICAL_CAPTURE"]+lang+"menu.png")
            box.hidePopup()
    box.setCurrentIndex(box.findData("Reverse Woven"))
    assert e.network_args[-1] == "Reverse Woven"
    e.restore(None, [])


def test_sphere_reference_error_without_crossing_offset():
    # Set lift to zero only for this metric to isolate surface approximation.
    def error(pattern):
        nodes, edges, paths = network("Sphere", (60, 60, 60), (8, 6, 2), pattern, lift=0)
        curves = [paths.get(edge, nodes[list(edge)]) for edge in edges]
        midpoints = np.concatenate([(p[1:]+p[:-1])/2 for p in curves])
        return np.abs(np.linalg.norm(midpoints, axis=1)-30).max()

    assert error(HELICAL) < .03
    assert error(HELICAL) < error("Reverse Woven")/20


@pytest.mark.parametrize("shape", ["Sphere", "Cylinder", "Capsule", "Torus", "Superellipsoid", "Wrap"])
def test_helix_contact_preserves_diameter(shape):
    from core.weave_links import crossings

    pairs = []
    nodes, edges, paths = network(shape, (60, 40, 80), (8, 6, 2), HELICAL, intersections=pairs)
    spec = SolidSettings(width=2.)
    _, _, lines, _, _ = crossings(nodes, edges, paths, pairs, "Contact", set(), spec, adaptive=True)
    assert pairs
    for a, b in pairs:
        delta = lines[a][len(lines[a])//2] - lines[b][len(lines[b])//2]
        assert np.linalg.norm(delta) == pytest.approx(spec.width)
