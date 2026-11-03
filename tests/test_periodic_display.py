"""Periodic display eligibility, seams, real-geometry fallbacks and isolation."""

from dataclasses import replace
from hashlib import sha256
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pytest

from services.periodic_display_geometry import build_periodic_display, instance_groups
from services.periodic_display_policy import periodic_display_eligible, periodic_render_allowed
from services.streamed_generation_settings import set_streamed_generation_enabled, streamed_generation_enabled
from services.uniform_grid_axis import UniformGridAxis


def values():
    return dict(length=4., width=4., height=4., cell=2., mesh=.1,
                boundary="Cuboid", tpms="Gyroid", lattice_family="tpms", density=30.)


@pytest.fixture(autouse=True)
def restore_switch():
    previous = streamed_generation_enabled()
    yield
    set_streamed_generation_enabled(previous)


@pytest.mark.parametrize("mode", ["Normal", "TPMS", "Lattice"])
def test_uniform_whole_cuboid_eligible(mode):
    assert periodic_display_eligible(mode, values())


@pytest.mark.parametrize("extra", [
    {"cell": [2., 2., 2.]}, {"cell": 0.}, {"cell": float("nan")},
    {"length": 4.1}, {"width": float("inf")}, {"mesh": -1.},
    {"boundary": "Cylindrical"}, {"boundary": "Imported"},
    {"twist_enabled": True}, {"twist_after_generated": True}, {"twist_components": {"x": 1}},
    {"phase_origin_mm": (1, 0, 0)}, {"cell_x": 2.}, {"shift": 1.},
    {"grad_x": True}, {"gradient_profile_enabled": True}, {"gradient_helical_enabled": True},
    {"custom_enabled": True}, {"features": []}, {"regions": []}, {"imported_geometry": None},
    {"node_sphere_diameter_mm": .1}, {"node_spheres_enabled": True},
    {"sandwich_enabled": True}, {"wall_layers_enabled": True}, {"boundary_layers_enabled": True},
    {"structures": []}, {"assembly_parts": []}, {"core_layers_enabled": True},
    {"core_layer_coordinates_enabled": True}, {"fdm_enabled": True},
    {"negative_geometry": True}, {"center_gap_enabled": True}, {"production_model": "cad"},
    {"generation_format": "STEP"}, {"tpms": "Custom Field"}, {"tpms_morphology": "Surface"},
    {"_direct_geometry": True}, {"mesh_representation": "tetrahedral"},
    {"unit_cell_system": "Tetragonal"}, {"lattice_variant": "Sheet"},
    {"density": 100.}, {"field_thickness": -1.}, {"future_geometry_modifier": False},
    {"z_origin_mode": "centered"},
])
def test_geometry_modifiers_and_unknown_keys_rejected(extra):
    assert not periodic_display_eligible("Normal", {**values(), **extra})


@pytest.mark.parametrize("mode", ["Gradient", "Shift", "Hierarchic", "Anisotropic", "Hybrid", "Core Layers", "Wall Layers", "Advanced"])
def test_other_modes_rejected(mode):
    assert not periodic_display_eligible(mode, values())


def test_audited_disabled_ui_values_are_eligible():
    assert periodic_display_eligible("Normal", {**values(), "sandwich_enabled": False,
        "sandwich_thickness": 1., "sandwich_rounding_mm": .2, "wall_layers_enabled": False,
        "wall_layer_count": 0, "boundary_layers_enabled": False, "boundary_layer_sides": {"xmin": True},
        "retain_mesh_chunks": True, "preview": False, "point_budget": None})


def test_desktop_request_metadata_is_supported():
    assert periodic_display_eligible("Normal", {**values(), "_direct_geometry": False,
        "_preview": False, "_point_budget": None, "cad_surface_tolerance_mm": None,
        "mesh_representation": "surface", "adaptive_tetra_interior": True})


def test_instance_origins_and_external_caps():
    groups = instance_groups((2, 3, 4), 2.)
    body = groups[(False,) * 6]
    assert len(body) == 24
    assert len(np.unique(body, axis=0)) == 24
    np.testing.assert_array_equal(body.min(0), [0, 0, 0])
    np.testing.assert_array_equal(body.max(0), [2, 4, 6])
    for flags, origins in groups.items():
        for axis in range(3):
            if flags[2 * axis]:
                assert np.all(origins[:, axis] == 0)
            if flags[2 * axis + 1]:
                assert np.all(origins[:, axis] == (2, 4, 6)[axis])


@pytest.mark.parametrize("flag", ["section_enabled", "csa_enabled", "gradient_enabled",
    "field_view_enabled", "surface_mesh_edges_enabled", "designer_render_enabled", "picking"])
def test_advanced_display_falls_back(flag):
    set_streamed_generation_enabled(True)
    window = SimpleNamespace(**({flag: True} if flag != "picking" else
                                {"surface_select_button": SimpleNamespace(isChecked=lambda: True)}))
    assert not periodic_render_allowed(window)


def test_mode_off_never_renders_instances():
    set_streamed_generation_enabled(False)
    assert not periodic_render_allowed(SimpleNamespace())
    set_streamed_generation_enabled(True)
    assert periodic_render_allowed(SimpleNamespace())


def plan(length=4., points=40):
    axis = UniformGridAxis(length, points)
    return SimpleNamespace(x_mm=axis, y_mm=axis, z_mm=axis)


def test_sampling_is_closest_noncoarser_integer_cell_spacing():
    display = build_periodic_display("Normal", values(), plan(), .47)
    assert display.spacing == .1
    assert display.spacing <= display.reference_spacing
    assert display.cell / (round(display.cell / display.spacing) - 1) > display.reference_spacing
    assert display.uploaded_triangles < 12000
    source, normals = display.sources[0], display.normals[0]
    triangles = source.vertices[source.faces]
    winding = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    assert np.all(np.sum(winding * normals[source.faces].mean(1), axis=1) > 0)


def test_gpu_mappers_and_geometry_fallback_builders():
    import vtk
    from ui_components.main_window_generation_mixin import MainWindowGenerationMixin
    from ui_components.periodic_display_renderer import create_periodic_actors

    display = build_periodic_display("Normal", values(), plan(), .47)
    actors = create_periodic_actors(display, "blue")
    assert all(isinstance(actor.GetMapper(), vtk.vtkGlyph3DMapper) for actor in actors)
    assert all(not actor.GetMapper().GetScaling() and not actor.GetMapper().GetOrient() for actor in actors)
    source = display.sources[0]
    model = SimpleNamespace(periodic_display=display, vertices=source.vertices, faces=source.faces)
    from services.periodic_display_policy import model_geometry_signature, periodic_display_for_model
    display.model_signature = model_geometry_signature(model)
    renderer = MainWindowGenerationMixin()
    set_streamed_generation_enabled(True)
    renderer._build_pyvista_mesh(model)
    assert renderer._periodic_bounds_only
    assert renderer.current_mesh_parts == []
    assert tuple(renderer.current_mesh.bounds) == display.bounds
    renderer.section_enabled = True
    renderer._build_pyvista_mesh(model)
    assert not renderer._periodic_bounds_only
    assert renderer.current_mesh.n_cells == len(source.faces)
    renderer.section_enabled = False
    set_streamed_generation_enabled(False)
    renderer._build_pyvista_mesh(model)
    assert renderer.current_mesh.n_cells == len(source.faces)
    model.vertices = model.vertices + 1.
    assert periodic_display_for_model(model) is None


@pytest.mark.parametrize("length", [2., 4.])
def test_aligned_triangle_set_matches_full_mesh(length):
    from core.analysis import extract_solid_mesh_partition
    from core.grid import _meshgrid_from_axes
    from core.libraries import tpms_library
    from scipy.spatial import cKDTree

    v = {**values(), "length": length, "width": length, "height": length}
    points = round(length / .1) + 1
    display = build_periodic_display("Normal", v, plan(length, points), .47)
    full_grid = _meshgrid_from_axes(np.full(3, 2.), *([np.linspace(0, length, points)] * 3))
    signed = np.maximum(np.abs(tpms_library("Gyroid", *full_grid[:3])) - .47, -1.)
    vertices, faces = extract_solid_mesh_partition(signed, *full_grid[3:], (True,) * 6)
    expected = vertices[faces]
    actual = np.concatenate([source.vertices[source.faces] + origin
                             for source, origins in zip(display.sources, display.positions) for origin in origins])
    assert len(actual) == len(expected)
    # Match triangle centers and then all three vertex coordinates, allowing
    # only cyclic/permutation differences in triangle indexing.
    distance, index = cKDTree(expected.mean(1)).query(actual.mean(1))
    assert distance.max() < 5e-6
    assert len(np.unique(index)) == len(expected)
    matched = expected[index]
    vertex_distances = np.linalg.norm(actual[:, :, None] - matched[:, None, :], axis=3)
    assert vertex_distances.min(axis=2).max() < 5e-6


def _generate():
    from services.model_generation_context import build_model_generation_context
    from services.model_generation_settings import resolve_generation_resolution
    from services.model_service_shape_fields import _boundary_layer_padding
    from services.model_slab_pipeline import generate_model_streamed

    v = values()
    return generate_model_streamed("Normal", v, build_model_generation_context(v, _boundary_layer_padding),
        resolve_generation_resolution(v, None, None, False), None, False, slab_target_voxels=10000)


def _digest(model):
    digest = sha256()
    for chunk in model.mesh_chunks:
        digest.update(chunk.vertices.tobytes())
        digest.update(chunk.faces.tobytes())
    return digest.digest()


def test_export_and_statistics_unchanged_and_error_guard_rejects():
    set_streamed_generation_enabled(False)
    baseline = _generate()
    try:
        digest, stats = _digest(baseline), baseline.stats
        assert baseline.periodic_display is None
        set_streamed_generation_enabled(True)
        instanced = _generate()
        try:
            assert instanced.periodic_display is not None
            assert instanced.periodic_display.error["hausdorff_grid_fraction"] <= 1.
            assert instanced.stats == stats
            assert _digest(instanced) == digest
            assert replace(instanced).periodic_display is None
        finally:
            instanced.mesh_chunks.close()
        with patch("services.periodic_display_lifecycle.measure_periodic_error", return_value={"accepted": False}):
            rejected = _generate()
        try:
            assert rejected.periodic_display is None
            assert rejected.stats == stats
            assert _digest(rejected) == digest
        finally:
            rejected.mesh_chunks.close()
    finally:
        baseline.mesh_chunks.close()


def test_displaced_candidate_fails_measured_error_guard():
    from services.periodic_surface_error import measure_periodic_error

    set_streamed_generation_enabled(False)
    model = _generate()
    try:
        candidate = build_periodic_display("Normal", values(), plan(), float(model.thickness_field))
        candidate = replace(candidate, positions=tuple(p + 1. for p in candidate.positions))
        assert not measure_periodic_error(candidate, model, sample_count=64)["accepted"]
    finally:
        model.mesh_chunks.close()
