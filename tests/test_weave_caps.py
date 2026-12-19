"""End patterns, shared boundaries and saved manual edits."""
import json
import os

import numpy as np
import pytest
from PySide6.QtTest import QTest
from source_behavior_fixtures import behavior_window, select_mode  # noqa: F401

from core.weave import network
from core.weave_surfaces import CAP_COUNT, SHAPES, cap_modes

ARGS = (60, 40, 80), (12, 6, 4), "Woven"


@pytest.mark.parametrize("shape", CAP_COUNT)
def test_end_patterns(shape):
    count = CAP_COUNT[shape]
    opened = ["Open"] * count
    body, sides, _ = network(shape, *ARGS, caps=opened)
    np.testing.assert_array_equal(network(shape, *ARGS)[0],
                                  network(shape, *ARGS, caps=["Auto"]*count)[0])
    for side in range(count):
        level = body[:, 2].max() if side else body[:, 2].min()
        rim = set(np.flatnonzero(body[:, 2] == level))
        assert len(rim) == (36 if shape in ("Cube", "Box") else 12)
        assert not any(set(pair) <= rim for pair in sides)
        for mode in cap_modes(shape):
            if mode in ("Open", "Auto"):
                continue
            caps = opened.copy()
            caps[side] = mode
            points, edges, spans = network(shape, *ARGS, caps=caps)
            np.testing.assert_array_equal(body, points[:len(body)])
            assert len(np.unique(points.round(8), axis=0)) == len(points)
            assert sides < edges
            ends = {i for pair in edges-sides for i in pair}
            assert rim <= ends
            assert all(points[i, 2] == level for i in ends)
            for (i, j), samples in spans.items():
                np.testing.assert_allclose(samples[[0, -1]], points[[i, j]], atol=1e-9)
                if (i, j) not in sides:
                    assert np.ptp(samples[:, 2]) > 0


def test_invalid_caps():
    for shape, caps in (("Box", ["Radial", "Open"]), ("Cone", ["Grid", "Open"]),
                        ("Cylinder", ["Open", "Bad"]), ("Sphere", ["Grid"])):
        with pytest.raises(ValueError):
            network(shape, *ARGS, caps=caps)


def test_cap_controls(window):
    select_mode(window, "weave", "Weave")
    e = window.weave_editor
    window.current_language = "TR"
    window.apply_language()
    e.restore(None, [])
    panel = e.cap_panel
    assert panel.group.isHidden()
    e.fields[0].setCurrentIndex(SHAPES.index("Cylinder"))
    e.edit.setChecked(False)
    panel.group.setChecked(True)
    panel.bottom.setCurrentIndex(panel.bottom.findData("Open"))
    panel.top.setCurrentIndex(panel.top.findData("Reverse Woven"))
    QTest.qWait(120)
    assert panel.top.isVisible() and panel.bottom.isVisible()
    assert e.caps == ("Open", "Reverse Woven")
    if os.getenv("WEAVE_CAP_IMAGE"):
        window.grab().scaledToWidth(1050).save(os.environ["WEAVE_CAP_IMAGE"])
    e.pick(0)
    e.pick(len(e.nodes)-1)
    e.add.click()
    assert e.curves
    panel.top.setCurrentIndex(panel.top.findData("Open"))
    assert not e.curves
    e.fields[0].setCurrentIndex(SHAPES.index("Cone"))
    assert panel.top.parentWidget().isHidden()
    e.fields[0].setCurrentIndex(SHAPES.index("Cube"))
    assert panel.top.findData("Radial") == -1
    e.fields[0].setCurrentIndex(SHAPES.index("Cylinder"))
    state = json.loads(json.dumps(e.snapshot()))
    warnings = []
    e.restore(state, warnings)
    assert not warnings and e.caps == ("Open", "Open")
    panel.top.setCurrentIndex(panel.top.findData("Reverse Woven"))
    assert e.curves
    e.restore({"fields": state["fields"]}, warnings)
    assert not warnings and e.caps == ("Auto", "Auto")
    assert len(e.nodes) == 12*7+2
    assert "Radyal" in panel.hint.text()
    if os.getenv("WEAVE_CAP_IMAGE"):
        previous = window.size()
        window.resize(window.minimumSize())
        QTest.qWait(100)
        panel.group.grab().save(os.environ["WEAVE_CAP_IMAGE"] + ".min.png")
        window.resize(previous)
