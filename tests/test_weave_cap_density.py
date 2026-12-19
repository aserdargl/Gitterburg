"""Independent Weave end densities, transition strips and project round trips."""
import json
import os

import numpy as np
import pytest
from PySide6.QtTest import QTest
from source_behavior_fixtures import behavior_window, select_mode  # noqa: F401

from core.weave import network
from core.weave_surfaces import CAP_COUNT, SHAPES, cap_modes
from core.weave_caps import checked_spacing

ARGS = (60, 40, 80), (12, 6, 4), "Woven"


@pytest.mark.parametrize("shape", CAP_COUNT)
@pytest.mark.parametrize("counts", [(5, 3), (12, 4), (17, 9)])
def test_density_rim(shape, counts):
    count = CAP_COUNT[shape]
    box = shape in ("Cube", "Box")
    opened = ["Open"] * count
    body, sides, _ = network(shape, *ARGS, caps=opened)
    for side in range(count):
        level = body[:, 2].max() if side else body[:, 2].min()
        rim = set(np.flatnonzero(body[:, 2] == level))
        layout = [None] * count
        layout[side] = (*counts, 0 if box else 10)
        for mode in cap_modes(shape):
            if mode in ("Auto", "Open"):
                continue
            caps = opened.copy()
            caps[side] = mode
            points, edges, spans = network(shape, *ARGS, caps=caps, cap_layout=layout)
            np.testing.assert_array_equal(body, points[:len(body)])
            assert len(np.unique(points.round(8), axis=0)) == len(points)
            new = points[len(body):]
            assert np.all(new[:, 2] == level)
            if box:
                assert len(new) == (counts[0]+1)*(counts[1]+1)
            else:
                radius = np.linalg.norm(new[:, :2], axis=1)
                assert radius.min() == pytest.approx(5)
                assert np.isclose(radius, 5).sum() == counts[0]
            linked = {i for pair in edges-sides for i in pair}
            assert linked == rim | set(range(len(body), len(points)))
            assert sides <= edges and spans.keys() <= edges
            for pair in spans.keys()-sides:
                np.testing.assert_allclose(spans[pair][[0, -1]], points[list(pair)], atol=1e-9)


@pytest.mark.parametrize("row", [(2, 2, 0), (5, 1, 0), (8, 4, -1), (5, 4, 60), (6, 3, float("nan"))])
def test_spacing_limits(row):
    with pytest.raises(ValueError):
        network("Cylinder", *ARGS, cap_layout=[row, None])
    with pytest.raises(ValueError):
        checked_spacing("Cylinder", {"linked": True, "rows": [[False, *row], [True, 6, 3, 0]]})


def test_surface_spacing_editor(window):
    select_mode(window, "weave", "Weave")
    e = window.weave_editor
    window.current_language = "TR"
    window.apply_language()
    e.restore(None, [])
    e.fields[0].setCurrentIndex(SHAPES.index("Cylinder"))
    panel = e.cap_panel
    panel.group.setChecked(True)
    e.edit.setChecked(False)
    assert panel.body.isChecked() and not panel.a.isEnabled()
    panel.side.setCurrentIndex(1)
    panel.body.click()
    panel.a.setValue(16)
    panel.b.setValue(4)
    panel.hole.setValue(15)
    assert e.cap_layout == [None, (16, 4, 15)]
    panel.link.click()
    assert e.cap_layout == [(16, 4, 15)]*2
    panel.side.setCurrentIndex(0)
    panel.a.setValue(8)
    assert e.cap_layout == [(8, 4, 15)]*2
    panel.link.click()
    panel.body.click()
    panel.hole.setValue(0)
    assert e.cap_layout == [None, (8, 4, 15)]
    panel.side.setCurrentIndex(1)
    e.pick(0)
    e.pick(len(e.nodes)-1)
    e.add.click()
    state = json.loads(json.dumps(e.snapshot()))
    panel.a.setValue(9)
    assert not e.curves
    warnings = []
    e.restore(state, warnings)
    assert not warnings and e.curves and e.cap_layout == [None, (8, 4, 15)]
    panel.hole.setValue(20)
    assert e.curves
    QTest.qWait(120)
    if os.getenv("WEAVE_CAP_IMAGE"):
        path = os.environ["WEAVE_CAP_IMAGE"]
        window.grab().scaledToWidth(1100).save(path + ".spacing.png")
        previous = window.size()
        window.resize(window.minimumSize())
        QTest.qWait(120)
        panel.group.grab().save(path + ".spacing.min.png")
        window.resize(previous)
    e.fields[0].setCurrentIndex(SHAPES.index("Box"))
    assert panel.hole.parentWidget().isHidden()
    panel.side.setCurrentIndex(0)
    panel.body.click()
    panel.a.setValue(9)
    assert e.cap_layout == [(9, 6, 0), None]
    e.fields[0].setCurrentIndex(SHAPES.index("Cone"))
    assert panel.link.isHidden() and panel.side.parentWidget().isHidden()
    panel.bottom.setCurrentIndex(panel.bottom.findData("Open"))
    assert panel.body.isHidden()


def test_different_end_counts_form_one_solid():
    import trimesh
    from services.weave_solid import SolidSettings, build_weave_solid

    points, edges, _ = network("Cylinder", (20, 20, 12), (8, 3, 2), "Grid",
                               caps=("Radial", "Grid"), cap_layout=[(6, 3, 0), (10, 3, 6)])
    paths = [points[list(edge)] for edge in sorted(edges)]
    model = build_weave_solid(paths, SolidSettings())
    mesh = trimesh.Trimesh(model.vertices, model.faces, process=False)
    assert mesh.is_volume and mesh.body_count == 1
    top = mesh.vertices[mesh.vertices[:, 2] > 5]
    assert len(top) and np.linalg.norm(top[:, :2], axis=1).min() > 1
