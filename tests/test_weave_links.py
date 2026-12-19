"""Pattern-aware connections in the live Weave editor and generated solids."""
import json
import os

import numpy as np
import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from source_behavior_fixtures import behavior_window, select_mode  # noqa: F401

from core.weave import network
from core.weave_links import MODES, crossings, merge, inspect_graph
from services.weave_solid import SolidSettings, build_weave_solid


@pytest.mark.parametrize("shape", ["Sphere", "Cube", "Cylinder", "Torus", "Capsule"])
@pytest.mark.parametrize("pattern", ["Woven", "Cross", "Basket"])
def test_real_crossing_nodes(shape, pattern):
    pairs = []
    p, edges, spans = network(shape, (60, 40, 80), (12, 6, 4), pattern, intersections=pairs)
    assert pairs
    nodes, links, paths, markers, parents = crossings(p, edges, spans, pairs, "Joined", set(), SolidSettings())
    assert len(nodes) == len(p)+len(pairs)
    assert len(links) == len(edges)+2*len(pairs)
    assert len(parents) == 4*len(pairs)
    assert all(flag for point, flag in markers.values())
    for key in parents:
        np.testing.assert_allclose(paths[key][[0, -1]], nodes[list(key)], atol=1e-9)
    assert all(sum(i in k for k in links) == 4 for i in range(len(p), len(nodes)))
    if shape == "Sphere":
        assert len(nodes) == 110
    contact, independent, lines, _, _ = crossings(p, edges, spans, pairs, "Contact", set(), SolidSettings())
    assert independent == edges and len(contact) == len(p)
    for a, b in pairs:
        assert np.linalg.norm(lines[a][6]-lines[b][6]) == pytest.approx(SolidSettings().width)


def test_merged_strand_deletion_is_json_serializable():
    nodes = np.array([[0., 0, 0], [0, 0, .0001], [1, 0, 0]])
    spans = {(1, 2): nodes[[1, 2]]}
    _, edges, lines, _ = merge(nodes, {(0, 1), (1, 2)}, spans, .01)
    assert edges == lines.keys() == {(0, 2)}
    assert json.loads(json.dumps([[sorted(edges)[0], None]])) == [[[0, 2], None]]
    assert all(type(i) is int for keys in (edges, lines) for edge in keys for i in edge)


def test_proximity_and_diagnostics():
    p = np.array([[0.,0,0], [1,0,0], [1.01,0,0], [2,0,0], [0,0,2]])
    edges = {(0,1),(2,3)}
    assert inspect_graph(np.arange(5), edges, {})[-1] == 2
    nodes, links, paths, ids = merge(p, edges, {}, .02)
    assert links == {(0,1),(1,3)}
    alone, tips, detached, count = inspect_graph(ids, links, {})
    assert count == 1 and not detached
    assert alone.tolist() == [4] and tips.tolist() == [0,3]
    assert np.array_equal(nodes[2], nodes[1])
    assert inspect_graph(ids, set(), {})[-1] == 0


def test_local_weld():
    paths = [[[0., 0., 0.], p] for p in ([6,0,0],[-6,0,0],[0,6,0],[0,-6,0])]
    base = build_weave_solid(paths, SolidSettings())
    welds = (np.zeros((1,3)), 4.)
    disabled = build_weave_solid(paths, SolidSettings(joint=0), welds=welds)
    np.testing.assert_array_equal(disabled.vertices, base.vertices)
    base = build_weave_solid(paths, SolidSettings(joint=2))
    welded = build_weave_solid(paths, SolidSettings(joint=2), welds=welds)
    assert welded.stats.solid_volume > base.stats.solid_volume
    assert welded.vertices[:,0].max() == pytest.approx(base.vertices[:,0].max(), abs=.2)


def test_link_controls(window):
    select_mode(window, "weave", "Weave")
    e = window.weave_editor
    window.current_language = "TR"
    window.apply_language()
    e.restore(None, [])
    e.workbench.buttons["links"].click()
    panel = e.links
    assert len(e.nodes) == 62 and len(panel.markers) == 48
    panel.mode.setCurrentIndex(MODES.index("Joined"))
    assert len(e.nodes) == 110 and len(e.edges) == 240
    e.select_path(next(iter(panel.parents)))
    e.remove.click()
    assert len(e.nodes) == 109
    e.undo.click()
    assert len(e.nodes) == 110
    panel.mode.setCurrentIndex(MODES.index("Selective"))
    QTest.qWait(100)
    i, point = panel.projected()[-1]
    QTest.mouseClick(e.view, Qt.LeftButton, pos=QPoint(*point[:2].round().astype(int)))
    assert len(e.nodes) == 63 and panel.markers[i][1]
    state = json.loads(json.dumps(e.snapshot()))
    panel.all.click()
    assert len(e.nodes) == 110
    panel.none.click()
    assert len(e.nodes) == 62
    warnings = []
    e.restore(state, warnings)
    assert not warnings and len(e.nodes) == 63
    e.workbench.set_active("links", False)
    assert len(e.nodes) == 62
    e.workbench.set_active("links", True)
    assert len(e.nodes) == 63
    e.workbench.choose("links")
    QTest.qWait(100)
    if os.getenv("WEAVE_LINK_IMAGE"):
        window.grab().scaledToWidth(1180, Qt.SmoothTransformation).save(os.environ["WEAVE_LINK_IMAGE"])
        size = window.size()
        window.resize(window.minimumSize())
        QTest.qWait(120)
        panel.group.grab().save(os.environ["WEAVE_LINK_IMAGE"]+".min.png")
        window.resize(size)
    panel.mode.setCurrentIndex(MODES.index("Contact"))
    e.solid.width.setValue(2.5)
    a,b = e.pairs[0]
    assert np.linalg.norm(e.woven[a][6]-e.woven[b][6]) == pytest.approx(2.5)
    panel.mode.setCurrentIndex(MODES.index("Welded"))
    assert len(panel.welds) == 48
    old = e.solid.fingerprint()
    panel.diameter.setValue(4)
    assert e.solid.fingerprint() != old
    panel.tolerance.setValue(100)
    assert not e.edges
    panel.tolerance.setValue(0)
    assert len(e.edges) == 240
