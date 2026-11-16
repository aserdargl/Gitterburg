"""Geometry safety and repeat continuity for the shared Texture pipeline."""

import numpy as np
import pyvista as pv
import pytest

from services.texture.adaptive_preparation import prepare_adaptive_texture_mesh
from services.texture.displacement import apply_displacement
from services.texture.equation_displacement import apply_equation_displacement
from services.texture.image_height_map import sample_height_map
from services.texture.mask_falloff import selected_vertex_weights
from services.texture.preview_task import build_texture_preview_task
from services.texture.projection import TextureTransform, sample_projected_height
from services.texture.selected_surface_remesh import remesh_selected_surface


def _top_faces(mesh):
    return set(np.flatnonzero(np.asarray(mesh.cell_normals)[:, 2] > 0.9).tolist())


def _payload(mesh):
    return mesh.points.copy(), mesh.faces.copy()


def test_coarse_partial_selection_never_moves_unselected_faces():
    mesh = pv.Cube().triangulate()
    selected = _top_faces(mesh)
    original = mesh.points.copy()
    vertices, _ = selected_vertex_weights(mesh, selected, 1, allow_boundary_fallback=True)
    assert not len(vertices)  # All corners are shared with an unselected wall.
    result = apply_displacement(mesh, selected, texture_type="stone", direction="Raised")
    np.testing.assert_array_equal(result.points, original)
    equation = apply_equation_displacement(mesh, selected, "1", 0.2, 1, "Raised")
    assert not equation.is_success
    assert "subdivision" in equation.error
    np.testing.assert_array_equal(mesh.points, original)


def test_even_point_only_contact_with_unselected_face_is_pinned():
    mesh = pv.Plane(i_resolution=4, j_resolution=4).triangulate()
    center = int(np.argmin(np.linalg.norm(mesh.points, axis=1)))
    points = np.vstack((mesh.points, [[0, 0, 1], [1, 0, 1]]))
    faces = np.concatenate((mesh.faces, [3, center, mesh.n_points, mesh.n_points + 1]))
    touching = pv.PolyData(points, faces)
    vertices, _ = selected_vertex_weights(touching, set(range(mesh.n_cells)), 1)
    assert center not in vertices


def test_mask_fade_uses_smoothstep_between_fixed_boundary_and_full_depth():
    mesh = pv.Plane(i_resolution=10, j_resolution=10).triangulate()
    vertices, weights = selected_vertex_weights(mesh, set(range(mesh.n_cells)), 4)
    for x_value, expected in [(-0.4, 0.15625), (-0.3, 0.5), (-0.2, 0.84375), (-0.1, 1.0)]:
        row = np.flatnonzero(np.isclose(mesh.points[vertices, 0], x_value)
                             & np.isclose(mesh.points[vertices, 1], 0))
        assert len(row) == 1
        assert weights[row[0]] == pytest.approx(expected)


@pytest.mark.parametrize("direction, sign", [("Raised", 1), ("Engraved", -1)])
def test_remeshed_patch_stays_closed_and_displacement_preserves_other_faces(direction, sign):
    mesh = pv.Cube().triangulate()
    original = mesh.points.copy()
    prepared, selected = remesh_selected_surface(mesh, _top_faces(mesh), 0.2)
    assert prepared.n_cells > mesh.n_cells
    assert prepared.n_open_edges == 0
    assert prepared.area == pytest.approx(mesh.area)
    assert 0 < len(selected) < prepared.n_cells
    assert np.all(prepared.cell_centers().points[sorted(selected), 2] == 0.5)
    faces = prepared.faces.reshape(-1, 4)[:, 1:]
    unselected = sorted(set(range(prepared.n_cells)) - selected)
    fixed_vertices = np.unique(faces[unselected])
    result = apply_displacement(prepared, selected, texture_type="stone", strength=0.1, direction=direction)
    offsets = result.points - prepared.points
    np.testing.assert_array_equal(result.points[fixed_vertices], prepared.points[fixed_vertices])
    assert np.max(sign * offsets[:, 2]) > 0
    assert np.max(sign * offsets[:, 2]) <= 0.100001
    assert result.n_open_edges == 0
    np.testing.assert_array_equal(mesh.points, original)


def test_equation_uses_current_patch_normals_despite_stale_arrays():
    mesh = pv.Cube().triangulate().subdivide(2, subfilter="linear")
    selected = _top_faces(mesh)
    mesh.point_data["Normals"] = np.tile((1.0, 0.0, 0.0), (mesh.n_points, 1))
    original = mesh.points.copy()
    result = apply_equation_displacement(mesh, selected, "1", 0.2, 1, "Raised")
    assert result.is_success, result.error
    offsets = result.value.points - original
    np.testing.assert_allclose(offsets[:, :2], 0, atol=1e-7)
    assert offsets[:, 2].max() == pytest.approx(0.2)
    np.testing.assert_array_equal(mesh.points, original)


@pytest.mark.parametrize("axis", [0, 1])
def test_image_repeat_is_continuous_on_both_sides_of_every_seam(axis):
    image = np.array([[0, 1, 0.2], [0.3, 0.1, 0.9]])
    uv = np.array([[-1.0, 0.23], [0.0, 0.23], [1.0, 0.23]])
    if axis == 1:
        uv = uv[:, ::-1]
    delta = np.eye(2)[axis] * 1e-8
    before = sample_height_map(*(uv - delta).T, image)
    after = sample_height_map(*(uv + delta).T, image)
    np.testing.assert_allclose(before, after, atol=1e-6)
    np.testing.assert_allclose(before, np.repeat(before[0], 3))


def test_wrapped_image_sampler_hits_texel_centers_and_handles_single_pixel():
    image = np.array([[0.1, 0.7], [0.2, 1.0]])
    u, v = np.meshgrid([0.25, 0.75], [0.75, 0.25])
    np.testing.assert_allclose(sample_height_map(u, v, image), image)
    np.testing.assert_allclose(sample_height_map(u, v, np.array([[0.6]])), 0.6)


@pytest.mark.parametrize("mode", ["triplanar", "cubic"])
def test_box_blend_is_independent_of_normal_magnitude_and_handles_zero_normals(mode):
    points = np.array([[0.2, 0.4, 0.6]] * 4)
    normals = np.array([[1, 2, 3], [1e-100, 2e-100, 3e-100], [1e100, 2e100, 3e100], [0, 0, 0]])
    heights = sample_projected_height(points, normals, (0, 1, 0, 1, 0, 1), mode,
                                      lambda u, v: (u + v) / 2, TextureTransform(), 0)
    np.testing.assert_allclose(heights[:3], heights[0])
    assert heights[3] == pytest.approx(0.4)


@pytest.mark.parametrize("options", [
    {"strength": np.nan}, {"strength": -1}, {"scale": 0}, {"scale_u": np.inf},
    {"offset_v": np.nan}, {"rotation_degrees": np.inf}, {"feature_size_mm": np.nan},
    {"feature_size_mm": 0}, {"gap_mm": -1}, {"texture_smoothing": -1}, {"direction": "typo"},
])
def test_invalid_displacement_inputs_do_not_corrupt_geometry(options):
    mesh = pv.Sphere(theta_resolution=8, phi_resolution=8)
    original = mesh.points.copy()
    with pytest.raises(ValueError):
        apply_displacement(mesh, set(range(mesh.n_cells)), **options)
    np.testing.assert_array_equal(mesh.points, original)


def test_nonfinite_sampler_output_is_rejected_without_mutating_source(monkeypatch):
    monkeypatch.setattr("services.texture.displacement._sample_heights", lambda *args: np.array([np.nan]))
    mesh = pv.Sphere(theta_resolution=8, phi_resolution=8)
    original = mesh.points.copy()
    with pytest.raises(ValueError, match="non-finite heights"):
        apply_displacement(mesh, set(range(mesh.n_cells)))
    np.testing.assert_array_equal(mesh.points, original)


@pytest.mark.parametrize("amplitude, wavelength", [(np.nan, 1), (1, np.nan), (np.inf, 1), (1, np.inf)])
def test_equation_rejects_nonfinite_dimensions(amplitude, wavelength):
    mesh = pv.Plane().triangulate()
    result = apply_equation_displacement(mesh, set(range(mesh.n_cells)), "1", amplitude, wavelength, "Raised")
    assert not result.is_success


@pytest.mark.parametrize("resolution", [np.nan, np.inf, 0, -1])
def test_adaptive_preparation_rejects_invalid_resolution(resolution):
    mesh = pv.Cube().triangulate()
    result = prepare_adaptive_texture_mesh(mesh, {0}, resolution, 1000)
    assert not result.is_success


def test_preview_reports_insufficient_refinement_budget_instead_of_moving_boundary():
    mesh = pv.Cube().triangulate()
    result = build_texture_preview_task(_payload(mesh), _top_faces(mesh), "relief", {}, mesh.n_cells)
    assert not result.is_success
    assert "subdivision" in result.error


@pytest.mark.parametrize("options", [
    {"texture_type": "custom", "custom_img_path": "missing-texture-image.png"},
    {"proj_mode": "typo"}, {"strength": np.nan},
])
def test_preview_returns_actionable_errors_for_invalid_sources_and_options(options):
    mesh = pv.Sphere(theta_resolution=8, phi_resolution=8)
    original = _payload(mesh)
    result = build_texture_preview_task(original, set(range(mesh.n_cells)), "relief", options, 12000)
    assert not result.is_success
    assert result.error
    np.testing.assert_array_equal(original[0], mesh.points)
