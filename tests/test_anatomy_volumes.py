import os

import numpy as np
import pytest
from PySide6.QtTest import QTest

from services import anatomy_atlas as atlas
from services.anatomy_motion import INDEX, matrices, selection_indices
from services.anatomy_volumes import DEFAULT_DEPTHS, LAYERS, depths, grid, voxels
from source_behavior_fixtures import behavior_window, select_mode  # noqa: F401


def test_volume_cells_and_faces():
    import trimesh
    for region in atlas.SKINS:
        labels = voxels(region, DEFAULT_DEPTHS)
        assert set(np.unique(labels)) == {0, 1, 2, 3}
        assert not np.any(labels[grid(region)[4] > 0])
        for name, _, _ in LAYERS.values():
            i = INDEX[name+" "+region]
            points, faces = atlas.surface(i, atlas.DEFAULT)
            mesh = trimesh.Trimesh(points, faces, process=False)
            assert mesh.is_volume, (region, name, mesh.volume)
    for bad in [(0, 2), (2, 11), (1, float("nan"))]:
        with pytest.raises(ValueError):
            depths(atlas.DEFAULT+bad)


def test_deformed_layers():
    import trimesh
    for region, key in (("Leg.l", "Knee.l"), ("Arm.r", "Elbow.r")):
        pose = matrices({key: 80})
        for name, _, _ in LAYERS.values():
            i = INDEX[name+" "+region]
            rest, faces = atlas.surface(i, atlas.DEFAULT)
            points, bent_faces = atlas.surface(i, atlas.DEFAULT, pose)
            assert np.array_equal(faces, bent_faces)
            assert np.max(np.linalg.norm(points-rest, axis=1)) > 100
            assert trimesh.Trimesh(points, faces, process=False).is_volume
    assert len(selection_indices([INDEX["Radius.l"], INDEX["Ulna.l"]], layers=LAYERS)) == 5


def test_tissue_picker(window, tmp_path, monkeypatch):
    monkeypatch.setattr(atlas, "app_data_dir", lambda **kwargs: tmp_path)
    select_mode(window, "regions", "Region Studio")
    monkeypatch.setattr(window, "apply_render_settings", lambda **kw: None)
    window.current_language = "TR"
    window.apply_language()
    panel = window.anatomy_panel
    panel.pick.click()
    picker = panel.picker
    picker.skin.setChecked(True)
    for box in picker.volume_boxes.values():
        box.click()
    assert not picker.skin.isChecked()
    picker.choose(INDEX["Ulna.l"], True)
    picker.choose(INDEX["Radius.l"], True)
    if path := os.getenv("ANATOMY_IMAGE"):
        for width, height in ((1120, 700), (1360, 880)):
            window.resize(width, height)
            QTest.qWait(150)
            window.grab().save(f"{path}-layers{width}.png")
    picker.add.click()
    regions = window.region_studio_project.regions
    assert len(regions) == 5
    cells = {r.name: r for r in regions}
    skin = cells["Dermis Arm.l"]
    bone = cells["Ulna.l"].input
    panel.target.setCurrentIndex(panel.target.findData(skin.input))
    assert panel.depth_panel.isVisible()
    panel.depth_fields[0].setValue(3)
    panel.fields[6].setValue(1)
    panel.apply.click()
    if path := os.getenv("ANATOMY_IMAGE"):
        QTest.qWait(150)
        window.grab().save(f"{path}-edit-layers.png")
    assert cells["Ulna.l"].input == bone
    panel.target.setCurrentIndex(0)
    panel.kind.setCurrentIndex(atlas.KINDS.index("F"))
    panel.part.setCurrentIndex(panel.part.findData(INDEX["Fat Arm.l"]))
    assert panel.depth_fields[0].value() == 3
    for name, _, _ in LAYERS.values():
        recipe = cells[name+" Arm.l"]
        index, values, _ = atlas.state(recipe.input)
        assert depths(values) == (3, 4)
        assert values[6] == int(recipe is skin)
        import pyvista as pv
        imported = pv.read(recipe.input)
        assert imported.n_open_edges == 0 and imported.volume > 0
    panel.motion.joint.setCurrentIndex(panel.motion.joint.findData("Elbow.l"))
    panel.motion.angle.setValue(60)
    panel.motion.apply.click()
    for recipe in regions:
        assert atlas.state(recipe.input)[2] == {"Elbow.l": 60}
