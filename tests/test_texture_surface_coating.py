"""Physical relief and solid coating acceptance paths."""

import numpy as np
import pyvista as pv
import pytest
import trimesh

from services.texture.displacement import apply_displacement
from services.texture.geometry_coating import apply_geometry_coating
from services.texture.preview_task import build_texture_preview_task
from ui_components.main_window_geometry_project_mixin import MainWindowGeometryProjectMixin as Pipeline


def _box():
    mesh = pv.Box(bounds=(-4, 4, -4, 4, -2, 0)).triangulate()
    selected = set(np.flatnonzero(mesh.face_normals[:, 2] > 0.9).tolist())
    return mesh, selected


@pytest.mark.parametrize("shape", ["Sphere", "Cube", "Cylinder", "Pyramid"])
def test_coating_unions_real_closed_solids_and_preserves_opposite_face(shape):
    mesh, selected = _box()
    result = apply_geometry_coating(mesh, selected, shape=shape)
    assert result.is_success, result.error
    coated = result.value
    solid = trimesh.Trimesh(coated.points, coated.faces.reshape(-1, 4)[:, 1:])
    assert solid.is_volume
    assert len(solid.split()) == 1
    assert coated.bounds[4] == pytest.approx(-2)
    assert coated.bounds[5] == pytest.approx(1.7)
    assert coated.area > mesh.area


def test_imported_stl_preview_apply_and_export_share_geometry(tmp_path):
    mesh, selected = _box()
    path = tmp_path / "motif.stl"
    trimesh.creation.box().export(path)
    options = {"shape": "STL", "stl_path": str(path), "rotation_degrees": 30}
    payload = Pipeline._texture_mesh_payload(mesh)
    preview = build_texture_preview_task(payload, selected, "coating", options, 10000)
    assert preview.is_success, preview.error
    applied, selection, details = Pipeline._apply_texture_payload(payload, selected, "coating", options, {"adaptive": True, "resolution": 1})
    assert not selection  # Boolean face ids must never reuse pre-union selection ids.
    assert np.array_equal(applied[0], preview.value.preview_payload[0])
    assert np.array_equal(applied[1], preview.value.preview_payload[1])
    output = Pipeline._texture_mesh_from_payload(applied)
    output.save(tmp_path / "result.stl")
    reopened = pv.read(tmp_path / "result.stl")
    assert reopened.area == pytest.approx(details["area_after"], rel=1e-6)
    assert details["area_after"] > details["area_before"]


def test_curved_closed_surface_accepts_coating():
    mesh = pv.Sphere(radius=4, theta_resolution=24, phi_resolution=24).triangulate()
    result = apply_geometry_coating(mesh, set(range(mesh.n_cells)), size_mm=1, height_mm=1, gap_mm=2, embed_mm=0.4)
    assert result.is_success, result.error
    assert result.value.area > mesh.area
    assert result.value.n_open_edges == 0


@pytest.mark.parametrize("shape", ["circle", "square", "hexagon", "triangle"])
def test_2d_shapes_raise_and_engrave_real_geometry_with_increased_area(shape):
    mesh = pv.Plane(i_size=8, j_size=8, i_resolution=120, j_resolution=120).triangulate()
    selected = set(range(mesh.n_cells))
    options = dict(texture_type=shape, feature_size_mm=2, gap_mm=1, strength=0.3, proj_mode="z")
    raised = apply_displacement(mesh, selected, direction="Raised", **options)
    engraved = apply_displacement(mesh, selected, direction="Engraved", **options)
    assert raised.area > mesh.area
    assert engraved.area > mesh.area
    assert raised.points[:, 2].max() == pytest.approx(0.3)
    assert engraved.points[:, 2].min() == pytest.approx(-0.3)
    assert np.allclose(raised.points[:, 2], -engraved.points[:, 2])


def test_physical_pattern_has_same_pitch_on_different_model_extents():
    from services.texture.physical_height import sample_physical_height
    from services.texture.projection import TextureTransform
    points = np.column_stack((np.linspace(0, 10, 1001), np.zeros(1001), np.zeros(1001)))
    normals = np.tile((0, 0, 1), (len(points), 1))
    def sample(bounds):
        return sample_physical_height(points, normals, bounds, "stripes", "z", 2, 0, None, TextureTransform(), 0, 0)
    first = sample((0, 10, 0, 10, 0, 1))
    second = sample((0, 100, 0, 100, 0, 10))
    assert np.allclose(first, second)
    assert np.allclose(first[:-200], first[200:])


def test_invalid_sources_and_parameters_return_errors_without_changing_source():
    mesh, selected = _box()
    original = mesh.points.copy()
    assert not apply_geometry_coating(mesh, selected, embed_mm=0).is_success
    assert not apply_geometry_coating(mesh, selected, shape="STL", stl_path="missing.stl").is_success
    assert not apply_geometry_coating(pv.Plane().triangulate(), {0}).is_success
    assert np.array_equal(mesh.points, original)


def test_physical_relief_preview_refines_coarse_surface_before_displacement():
    mesh, selected = _box()
    payload = Pipeline._texture_mesh_payload(mesh)
    options = {"texture_type": "circle", "feature_size_mm": 2, "gap_mm": 1, "strength": 0.3, "direction": "Raised"}
    preview = build_texture_preview_task(payload, selected, "relief", options, 12000)
    assert preview.is_success, preview.error
    result = Pipeline._texture_mesh_from_payload(preview.value.preview_payload)
    assert result.n_cells > mesh.n_cells
    assert result.area > mesh.area
    assert result.bounds[5] == pytest.approx(0.3)


def test_adaptive_triangle_budget_preserves_the_complete_closed_surface():
    from services.texture.adaptive_preparation import prepare_adaptive_texture_mesh
    mesh, selected = _box()
    result = prepare_adaptive_texture_mesh(mesh, selected, 0.01, 12000)
    assert result.is_success
    assert result.value.mesh.area == pytest.approx(mesh.area)
    assert result.value.mesh.n_open_edges == 0
    assert result.value.mesh.n_cells <= 12000
