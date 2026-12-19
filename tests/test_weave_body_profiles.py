import json
import os

import numpy as np
from PySide6.QtTest import QTest

from core.weave_body_profiles import REGIONS, body_sections
from core.weave_shape import checked_profile, default_profile, evaluate
from core.weave_surfaces import SHAPES
from source_behavior_fixtures import behavior_window, select_mode  # noqa: F401


def test_contours():
    seen = set()
    for i, (_, _, parts) in enumerate(REGIONS):
        for j, part in enumerate(parts):
            rows = body_sections(i, j)
            profile = checked_profile(dict(default_profile(), sections=rows))
            values = evaluate(profile, np.linspace(0, 100, 101))
            assert np.all(values[:, :2] > 0)
            assert values.tobytes() not in seen, part
            seen.add(values.tobytes())
            rows[0][1] = 0
            assert body_sections(i, j)[0][1] > 0


def test_body_editor(window):
    select_mode(window, "weave", "Weave")
    e = window.weave_editor
    e.restore(None, [])
    work = e.workbench
    work.buttons["network"].click()
    e.fields[0].setCurrentIndex(SHAPES.index("Spline"))
    e.fields[6].setValue(24)
    work.apply.click()
    work.buttons["profile"].click()
    panel = e.panel
    before = panel.state()
    nodes = e.nodes.copy()
    panel.region.setCurrentIndex(2)
    panel.part.setCurrentIndex(3)
    window.current_language = "TR"
    window.apply_language()
    assert panel.part.currentText() == "Diz"
    panel.load_body.click()
    assert e.profile["sections"] == body_sections(2, 3)
    assert not np.array_equal(nodes, e.nodes)
    panel.undo.click()
    assert panel.state() == before
    panel.redo.click()
    panel.x.setValue(panel.x.value() + 1)
    assert e.profile["sections"] != body_sections(2, 3)
    if path := os.getenv("BODY_CAPTURE"):
        for width, height in ((1120, 700), (1360, 880)):
            window.resize(width, height)
            QTest.qWait(180)
            assert window.grab().save(f"{path}{width}.png")
    work.apply.click()
    state = json.loads(json.dumps(e.snapshot()))
    warnings = []
    e.restore(state, warnings)
    assert not warnings
    assert e.profile == state["profiles"]["Spline"]
    panel.flags["start"].setChecked(True)
    start = e.profile["sections"][0].copy()
    panel.region.setCurrentIndex(0)
    panel.load_body.click()
    assert e.profile["sections"][0] == start
