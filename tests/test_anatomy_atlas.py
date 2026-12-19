import os

import numpy as np
from PySide6.QtTest import QTest

from services import anatomy_atlas as atlas
from services.region_geometry_loader import region_geometry_bounds
from source_behavior_fixtures import behavior_window, select_mode  # noqa: F401


def test_atlas():
    assert len({part[1] for part in atlas.PARTS}) == len(atlas.PARTS) == 686 + 4*len(atlas.SKINS)
    with np.load(atlas.ROOT / "atlas.npz") as meshes:
        for i in range(686):
            p, f = meshes[f"p{i}"], meshes[f"f{i}"]
            assert np.isfinite(p).all() and f.min() >= 0 and f.max() < len(p)
            assert p.shape[1] == f.shape[1] == 3


def test_outer_surfaces_and_selection():
    from services.anatomy_motion import INDEX, JOINTS, bindings, matrices, selection_indices, skin_region
    for region in atlas.SKINS:
        i = INDEX["Skin "+region]
        p, f = atlas.surface(i, atlas.DEFAULT)
        assert np.isfinite(p).all() and f.min() >= 0 and f.max() < len(p)
        assert all(skin_region(name) == region for name, _ in bindings(i))
        np.testing.assert_allclose(sum(w for _, w in bindings(i)), 1, atol=1e-6)
        moved, _ = atlas.surface(i, atlas.DEFAULT, matrices({"Knee.l": 90, "Elbow.r": 80}))
        assert np.allclose(p, moved) == (region not in ("Leg.l", "Arm.r"))
    for key in JOINTS:
        assert atlas.PARTS[selection_indices([key], True)[-1]][0] == "9"
    ids = selection_indices(["Knee.l", INDEX["Femur.l"], INDEX["Ulna.r"]], True)
    assert len(ids) == len(set(ids)) == 25
    assert INDEX["Skin Leg.l"] in ids and INDEX["Skin Arm.r"] in ids


def test_joint_hierarchy_and_rotation():
    knee = {name for _, name, groups in atlas.PARTS if "Knee joint" in groups}
    assert {"Medial meniscus.l", "Lateral meniscus.r", "Anterior cruciate ligament.l"} <= knee
    index = next(i for i, part in enumerate(atlas.PARTS) if part[1] == "Femur.r")
    initial, _ = atlas.surface(index, atlas.DEFAULT)
    rotated, _ = atlas.surface(index, (100, 100, 100, 0, 90, 0, 0, 0, 0))
    np.testing.assert_allclose(np.ptp(rotated, axis=0), np.ptp(initial, axis=0)[::-1])
    assert initial[:, 0].max() < 0


def test_anatomy_cad(window, tmp_path, monkeypatch):
    monkeypatch.setattr(atlas, "app_data_dir", lambda **kwargs: tmp_path)
    select_mode(window, "regions", "Region Studio")
    previews = []
    monkeypatch.setattr(window, "apply_render_settings",
                        lambda **kw: previews.append((window.current_mesh, window.current_import_overlay_info)))
    window.current_language = "TR"
    window.apply_language()
    panel = window.anatomy_panel
    panel.group.setChecked(True)
    panel.side.setCurrentIndex(1)
    panel.query.setText("Femur")
    assert panel.part.count() == 1
    panel.apply.click()
    regions = window.region_studio_project.regions
    bone = regions[-1]
    assert bone.name == "Femur.l"
    lo, hi = region_geometry_bounds(bone)
    assert lo[0] > 0 and 450 < hi[2] - lo[2] < 460
    panel.target.setCurrentIndex(0)
    panel.kind.setCurrentIndex(1)
    panel.joint.setCurrentText("Knee joint")
    assert panel.part.count() > 5
    panel.query.setText("diz \u00f6n \u00e7apraz")
    assert panel.part.count() == 1
    panel.apply.click()
    ligament = regions[-1]
    assert ligament.name == "Anterior cruciate ligament.l"
    original = ligament.input
    panel.target.setCurrentIndex(1)
    panel.fields[0].setValue(120)
    panel.fields[6].setValue(10)
    panel.apply.click()
    a, b = region_geometry_bounds(bone)
    assert np.isclose(b[0]-a[0], 1.2*(hi[0]-lo[0]))
    assert np.isclose((a[0]+b[0]-lo[0]-hi[0])/2, 10)
    assert ligament.input == original
    panel.target.setCurrentIndex(2)
    for _ in range(100):
        QTest.qWait(50)
        if previews and len((previews[-1][1] or {}).get("regions", [])) == 2:
            break
    assert len(previews[-1][1]["regions"]) == 2
    assert previews[-1][0].n_cells > 1000
    if path := os.getenv("ANATOMY_IMAGE"):
        for width, height in ((1120, 700), (1360, 880)):
            window.resize(width, height)
            QTest.qWait(200)
            window.grab().save(f"{path}{width}.png")
    assert panel.apply.isVisible()
    assert panel.part.width() > 240
