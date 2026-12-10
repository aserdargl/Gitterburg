"""Independent field, gradient, real-volume and application-route regressions."""

import math

import numpy as np
import pytest
import trimesh

from core.libraries import TPMS_FUNCTIONS

from services.tpms_morph_field import (
    MORPH_MODE, REFERENCE_VARIANTS, VARIANTS, MorphParameters, evaluate_morph, sample_morph_grid, smootherstep,
)
from services.tpms_morph_mesh import generate_morph, validate_morph_mesh
from services.model_mesh_parts import iter_model_mesh_parts


@pytest.mark.parametrize("material", list(TPMS_FUNCTIONS))
@pytest.mark.parametrize("variant", [*VARIANTS, *REFERENCE_VARIANTS])
def test_native_grid_matches_numpy_reference(monkeypatch, material, variant):
    from services.tpms_morph_field import _RUST_BACKEND

    native = getattr(pytest.importorskip("gitterburg_accel"), "sample_tpms_morph_grid", None)
    if native is None:
        pytest.skip("Installed accelerator predates Morph sampling")
    axes = tuple(np.linspace(-.4, length + .3, count)
                 for length, count in zip((3., 4., 5.), (7, 8, 9)))
    for axis, target, fixed in (("X", 1, False), ("Y", 2, True), ("Z", 2, False)):
        p = MorphParameters(material_1=material, material_2="Gyroid", axis=axis,
                            start=.5, end=2.5, variant=variant, cell=2.7, cell_2=3.4,
                            phase_shift=(.1, -.2, .3), phase_target=target, fixed_blend=fixed)
        monkeypatch.setattr(_RUST_BACKEND, "tpms_morph_sampler", lambda: native)
        actual = sample_morph_grid(axes, p)
        monkeypatch.setattr(_RUST_BACKEND, "tpms_morph_sampler", lambda: None)
        expected = sample_morph_grid(axes, p)
        for output, reference_values in zip(actual, expected):
            np.testing.assert_allclose(
                np.broadcast_to(output, actual[0].shape),
                np.broadcast_to(reference_values, actual[0].shape),
                rtol=1e-11, atol=1e-12,
            )


def small_test_mesh(model):
    """Independently combine only these small test fixtures for comparison."""
    parts = [trimesh.Trimesh(part.vertices, part.faces, process=False)
             for part in iter_model_mesh_parts(model)]
    mesh = trimesh.util.concatenate(parts)
    mesh.merge_vertices(digits_vertex=12)
    return mesh


def reference(x, y, z, p):
    X, Y, Z = [2 * math.pi * c / p.cell for c in (x, y, z)]
    t = min(1., max(0., ((x, y, z)["XYZ".index(p.axis)] - p.start) / (p.end - p.start)))
    e = 6 * t**5 - 15 * t**4 + 10 * t**3
    w = {"Normal": 0, "Phased": e, "TransitionPhase": 16 * e**2 * (1 - e)**2}[p.variant]
    q = Z + p.amplitude * w * math.sin(X) * math.sin(Y) * math.sin(Z)
    g = math.sin(X) * math.cos(Y) + math.sin(Y) * math.cos(Z) + math.sin(Z) * math.cos(X)
    d = (math.sin(X) * math.sin(Y) * math.sin(q) + math.sin(X) * math.cos(Y) * math.cos(q)
         + math.cos(X) * math.sin(Y) * math.cos(q) + math.cos(X) * math.cos(Y) * math.sin(q))
    return (1 - e) * g + e * d


@pytest.mark.parametrize("variant", VARIANTS)
@pytest.mark.parametrize("z", [2., 10., 13.7, 15., 20., 26.])
def test_field_reference(variant, z):
    p = MorphParameters(variant=variant)
    assert evaluate_morph(.73, 1.29, z, p)[0] == pytest.approx(reference(.73, 1.29, z, p), abs=2e-14)


@pytest.mark.parametrize("variant", VARIANTS)
@pytest.mark.parametrize("axis", ["X", "Y", "Z"])
def test_complete_gradient(variant, axis):
    p = MorphParameters(variant=variant, axis=axis)
    point = np.array([13.1, 14.3, 16.7])
    gradient = evaluate_morph(*point, p)[1]
    for i in range(3):
        delta = np.eye(3)[i] * 1e-5
        numerical = (reference(*(point + delta), p) - reference(*(point - delta), p)) / 2e-5
        assert gradient[i] == pytest.approx(numerical, abs=2e-9)


def test_phase_locality_and_zero_amplitude():
    for z in (3.1, 14.1, 24.1):
        values = []
        for variant in VARIANTS:
            p = MorphParameters(variant=variant, amplitude=0)
            values.append(evaluate_morph(.73, 1.29, z, p)[0])
        np.testing.assert_allclose(values, values[0], atol=1e-14)
    for z in (0., 9.9, 10., 20., 20.1, 30.):
        assert evaluate_morph(.73, 1.29, z, MorphParameters(variant="TransitionPhase"))[3] == 0
    phased = evaluate_morph(.73, 1.29, 24.1, MorphParameters(variant="Phased"))
    normal = evaluate_morph(.73, 1.29, 24.1, MorphParameters())
    assert abs(phased[0] - normal[0]) > 1e-4
    for variant in VARIANTS[1:]:
        assert abs(evaluate_morph(.73, 1.29, 14.1, MorphParameters(variant=variant))[0]
                   - evaluate_morph(.73, 1.29, 14.1, MorphParameters())[0]) > 1e-4


def test_smootherstep_endpoint_derivatives_and_window():
    assert smootherstep(-1.) == smootherstep(0.) == 0
    assert smootherstep(1.) == smootherstep(2.) == 1
    for t in (0., 1.):
        assert 30 * t**2 * (1 - t)**2 == 0
        assert 60 * t * (2 * t**2 - 3 * t + 1) == 0
    assert 16 * smootherstep(.5)**2 * (1 - smootherstep(.5))**2 == 1
    for end in (10., 20.):
        p = MorphParameters(variant="TransitionPhase")
        left = evaluate_morph(.73, 1.29, end - 1e-5, p)
        right = evaluate_morph(.73, 1.29, end + 1e-5, p)
        np.testing.assert_allclose(left[1], right[1], atol=2e-5)


@pytest.mark.parametrize("variant", VARIANTS)
def test_xy_periodicity(variant):
    p = MorphParameters(variant=variant)
    base = evaluate_morph(.73, 1.29, 14.1, p)[0]
    assert evaluate_morph(10.73, 1.29, 14.1, p)[0] == pytest.approx(base, abs=1e-14)
    assert evaluate_morph(.73, 11.29, 14.1, p)[0] == pytest.approx(base, abs=1e-14)


@pytest.mark.parametrize("kwargs", [{"end": 10}, {"start": 21}, {"end": float("inf")},
                                    {"cell": 0}, {"spacing": 0}, {"amplitude": float("nan")}, {"target": 1}])
def test_validation(kwargs):
    with pytest.raises(ValueError):
        MorphParameters(**kwargs)


@pytest.mark.parametrize("start,end", [(-10, 40), (0, 30), (10, 20), (40, 50), (-20, -10)])
def test_unrestricted_transition_intervals(start, end):
    p = MorphParameters(start=start, end=end, dimensions=(18, 18, 18))
    assert p.start == start and p.end == end
    assert math.isfinite(float(evaluate_morph(.73, 1.29, 12., p)[0]))


@pytest.mark.parametrize("axis,length", [("X", 6), ("Y", 7), ("Z", 8)])
def test_full_transition_tracks_selected_dimension(axis, length):
    from dataclasses import replace
    p = MorphParameters(dimensions=(6, 7, 8), axis=axis, full_transition=True)
    assert (p.start, p.end) == (0, length)
    changed = replace(p, dimensions=(30, 30, 30))
    assert (changed.start, changed.end) == (0, 30)


@pytest.mark.parametrize("variant", VARIANTS)
def test_full_transition_mesh(variant):
    p = MorphParameters(dimensions=(6, 6, 6), cell=3, spacing=.3,
                        full_transition=True, variant=variant)
    model = generate_morph(p)
    assert model.profile["morph_quality"]["valid"]
    assert abs(model.stats.relative_density - p.target) <= .001


@pytest.mark.parametrize("variant", VARIANTS)
def test_geometry_volume_quality_and_stl(variant, tmp_path):
    p = MorphParameters(dimensions=(6., 6., 6.), cell=3, start=2, end=4, spacing=.3, variant=variant)
    model = generate_morph(p)
    mesh = small_test_mesh(model)
    assert abs(model.stats.relative_density - p.target) <= .001
    assert model.stats.solid_volume == pytest.approx(mesh.volume)
    assert model.stats.relative_density == pytest.approx(mesh.volume / 216)
    np.testing.assert_allclose(mesh.bounds, [[0, 0, 0], [6, 6, 6]], atol=1e-5)
    quality = model.profile["morph_quality"]
    assert quality["valid"] and quality["watertight"] and quality["winding_consistent"]
    assert quality["non_manifold_edges"] == quality["degenerate_triangles"] == 0
    path = tmp_path / f"{variant}.stl"
    mesh.export(path)
    loaded = trimesh.load(path, force="mesh")
    assert loaded.is_watertight and loaded.volume == pytest.approx(mesh.volume, rel=1e-5)


def test_explicit_density_failure(monkeypatch):
    import services.tpms_morph_mesh as module
    box = trimesh.creation.box()
    monkeypatch.setattr(module, "extract_solid_mesh", lambda *args: (box.vertices, box.faces))
    with pytest.raises(ValueError, match="could not be bracketed"):
        module.generate_morph(MorphParameters(dimensions=(6, 6, 6), cell=3, start=2, end=4, spacing=.5))


def test_density_refinement_cannot_report_false_success(monkeypatch):
    import services.tpms_morph_mesh as module
    box = trimesh.creation.box(bounds=[[0, 0, 0], [1, 1, 1]])
    monkeypatch.setattr(module, "extract_solid_mesh", lambda *args: (box.vertices, box.faces))
    with pytest.raises(ValueError, match="matching failed"):
        module.generate_morph(MorphParameters(dimensions=(1, 1, 1), cell=1, start=.3, end=.6, spacing=.1))


def test_nominal_sheet_thickness_without_density_matching():
    p = MorphParameters(dimensions=(6, 6, 6), cell=3, start=2, end=4,
                        spacing=.3, thickness=.4, match_density=False)
    model = generate_morph(p)
    assert model.thickness_field == .4
    assert not model.profile["morph_density_matched"]
    assert model.profile["morph_iterations"] == 0


def test_quality_detects_defects():
    mesh = trimesh.creation.box(bounds=[[0, 0, 0], [1, 1, 1]])
    broken = trimesh.Trimesh(mesh.vertices, mesh.faces[:-1], process=False)
    report = validate_morph_mesh(broken, (1, 1, 1))
    assert not report["valid"] and report["open_edges"] > 0


def test_shared_application_route():
    from services.model_service import generate_model
    values = dict(length=6, width=6, height=6, cell=3, mesh=.3, density=30,
                  morph_start=2, morph_end=4, morph_amplitude=.6, morph_variant="TransitionPhase")
    model = generate_model(MORPH_MODE, values)
    assert model.profile["morph_quality"]["valid"]


def test_morph_navigation_in_tpms_and_truss():
    from mode_catalog import SUB_TABS
    assert MORPH_MODE in SUB_TABS["tpms"]
    assert MORPH_MODE in SUB_TABS["lattice"]


@pytest.mark.parametrize("variant", ["Gyroid", "Diamond"])
def test_reference_fields(variant):
    from constants import SCHWARZ_DIAMOND_NAME
    from core.libraries import TPMS_FUNCTIONS
    p = MorphParameters(variant=variant)
    coords = np.array([.73, 1.29, 14.1])
    expected = TPMS_FUNCTIONS["Gyroid" if variant == "Gyroid" else SCHWARZ_DIAMOND_NAME](*(coords * 2 * np.pi / p.cell))
    assert evaluate_morph(*coords, p)[0] == pytest.approx(expected, abs=1e-14)


def test_real_batch_csv_and_reloaded_stls(tmp_path):
    import csv
    from services.tpms_morph_export import export_morph_batch
    rows = export_morph_batch(MorphParameters(spacing=.75), tmp_path)
    assert len(rows) == 9
    assert {r["variant"] for r in rows} == set(VARIANTS)
    assert {r["cell"] for r in rows} == {15, 10, 7.5}
    assert all(abs(r["density_error"]) <= .001 and r["watertight"] for r in rows)
    with (tmp_path / "morph_comparison.csv").open(newline="") as stream:
        assert len(list(csv.DictReader(stream))) == 9
    for path in tmp_path.glob("*.stl"):
        assert trimesh.load_mesh(path).is_watertight
    with pytest.raises(ValueError, match="empty"):
        export_morph_batch(MorphParameters(spacing=1.5), tmp_path)


def test_budget_and_cancel_fail_explicitly():
    from services.model_service_fields import GenerationCancelledError
    with pytest.raises(ValueError, match="increase mesh spacing"):
        generate_morph(MorphParameters(), point_budget=100)
    with pytest.raises(GenerationCancelledError):
        generate_morph(MorphParameters(), lambda: True)


def test_preview_respects_shared_budget():
    from services.model_service import generate_model
    values = dict(length=30, width=30, height=30, cell=10, mesh=.2, density=30,
                  morph_start=10, morph_end=20, morph_amplitude=.6, morph_variant="Normal")
    model = generate_model(MORPH_MODE, values, point_budget=120_000, is_preview=True)
    assert np.prod(model.grid_shape) <= 120_000
    assert model.profile["morph_quality"]["valid"]


def test_full_generation_fits_budget_and_reports_spacing():
    from services.model_service import generate_model
    values = dict(length=6, width=6, height=6, cell=3, mesh=.02, density=30,
                  morph_start=2, morph_end=4, morph_amplitude=.6, morph_variant="Normal")
    model = generate_model(MORPH_MODE, values, point_budget=120_000)
    assert np.prod(model.grid_shape) <= 120_000
    assert model.profile["morph_quality"]["valid"]
    assert abs(model.stats.relative_density - .3) <= .001
    assert model.profile["mesh_spacing_mm"] > values["mesh"]
    assert model.profile["morph_requested_spacing_mm"] == values["mesh"]
    assert model.profile["morph_grid_spacing_adjusted"]
    assert "adjusted to fit point budget" in model.description
    assert values["mesh"] == .02


@pytest.mark.parametrize("budget", [None, 30_000_000])
def test_reported_27_million_point_grid_keeps_requested_spacing(monkeypatch, budget):
    from types import SimpleNamespace
    import services.tpms_morph_mesh as module
    values = dict(length=30, width=30, height=30, cell=10, mesh=.1, density=30,
                  morph_start=10, morph_end=20, morph_amplitude=.6, morph_variant="Normal")
    requested = MorphParameters.from_values(values)
    assert math.prod(n + 3 for n in module._morph_grid_counts(requested)) == 27_818_127

    def capture(p, cancel_check, *, point_budget, chunked_enabled, plates):
        assert math.prod(n + 3 for n in module._morph_grid_counts(p)) == 27_818_127
        assert point_budget == budget
        assert p.spacing == requested.spacing
        assert plates is None
        return SimpleNamespace(profile={}, description="Morph")

    monkeypatch.setattr(module, "generate_morph", capture)
    model = module.generate_morph_command(SimpleNamespace(
        values=values, is_preview=False, point_budget=budget,
        mesh_pts_override=None, cancel_check=None))
    assert not model.profile["morph_grid_spacing_adjusted"]


def test_external_end_plates_preserve_the_density_target_of_the_core():
    from services.tpms_morph_mesh import generate_morph
    from services.tpms_morph_plates import MorphPlates

    p = MorphParameters(dimensions=(4., 4., 4.), cell=2., spacing=.2, target=.3,
                        material_2="Gyroid", full_transition=True)
    plates = MorphPlates.from_values({"morph_plate_bottom": True, "morph_plate_bottom_thickness": 5.,
                                     "morph_plate_overlap": .2}, p.dimensions)
    model = generate_morph(p, chunked_enabled=False, plates=plates)
    assert model.profile["morph_core_height_mm"] == 4.
    assert model.profile["morph_total_height_mm"] == 9.
    assert model.profile["morph_density_matched"]
    assert model.profile["morph_actual_density"] == pytest.approx(.3, abs=.001)
    assert model.vertices[:, 2].min() == pytest.approx(0.)
    assert model.vertices[:, 2].max() == pytest.approx(9.)
    assert model.stats.relative_density == pytest.approx(model.stats.solid_volume / (4 * 4 * 9))


def test_sandwich_rounding_matches_across_morph_blocks():
    from services.tpms_morph_mesh import generate_morph
    from services.tpms_morph_plates import MorphPlates

    p = MorphParameters(dimensions=(4., 4., 4.), cell=2., spacing=.2, thickness=.3, match_density=False,
                        material_2="Gyroid", full_transition=True)
    values = {"sandwich_enabled": True, "sandwich_axis": "x", "sandwich_thickness": .4,
              "sandwich_size_y": 3.6, "sandwich_size_z": 4.2}
    sharp = generate_morph(p, chunked_enabled=False, plates=MorphPlates.from_values(values, p.dimensions))
    rounding = MorphPlates.from_values({**values, "sandwich_rounding_mm": .35}, p.dimensions)
    rounded = generate_morph(p, chunked_enabled=False, plates=rounding)
    streamed = generate_morph(p, chunked_enabled=True, block_target_points=2000, plates=rounding)
    try:
        assert rounded.stats.solid_volume > sharp.stats.solid_volume
        assert streamed.profile["generation_blocks"] > 1
        assert streamed.stats.solid_volume == pytest.approx(rounded.stats.solid_volume, rel=1e-5)
    finally:
        streamed.mesh_chunks.close()
        streamed.solid_field_store.close()
        streamed.raw_field_store.close()


def test_spacing_planner_preserves_small_grids_and_handles_thin_domains():
    from services.tpms_morph_mesh import _fit_morph_spacing, _morph_grid_counts
    p = MorphParameters(dimensions=(60, .1, .1), spacing=.01)
    fitted = _fit_morph_spacing(p, 1000)
    assert math.prod(n + 3 for n in _morph_grid_counts(fitted)) <= 1000
    assert _fit_morph_spacing(fitted, 1000) is fitted
    assert math.prod(n + 3 for n in _morph_grid_counts(_fit_morph_spacing(p, 64))) == 64
    with pytest.raises(ValueError, match="at least 64"):
        _fit_morph_spacing(p, 63)


def test_grid_failure_replaces_stale_completed_stage():
    from services.model_service_fields import current_generation_stage, set_generation_stage
    set_generation_stage("completed")
    with pytest.raises(ValueError, match="increase mesh spacing"):
        generate_morph(MorphParameters(), point_budget=100)
    assert current_generation_stage() == "morph grid planning"


@pytest.mark.parametrize("material", list(TPMS_FUNCTIONS))
def test_selected_material_endpoints_and_gradients(material):
    from core.libraries import TPMS_FUNCTIONS
    from constants import SCHWARZ_PRIMITIVE_NAME
    p = MorphParameters(material_1=material, material_2=SCHWARZ_PRIMITIVE_NAME,
                        cell_2=7., variant="TransitionPhase")
    for point, name, cell in ((np.array([1.3, 2.7, 3.1]), material, p.cell),
                              (np.array([1.3, 2.7, 25.1]), p.material_2, p.cell_2)):
        field, gradient, _, _ = evaluate_morph(*point, p)
        assert field == pytest.approx(TPMS_FUNCTIONS[name](*(point * 2 * np.pi / cell)))
        for axis in range(3):
            delta = np.eye(3)[axis] * 1e-5
            numerical = (evaluate_morph(*(point + delta), p)[0]
                         - evaluate_morph(*(point - delta), p)[0]) / 2e-5
            assert gradient[axis] == pytest.approx(numerical, abs=2e-8)
    point = np.array([1.3, 2.7, 14.1])
    for axis in range(3):
        delta = np.eye(3)[axis] * 1e-5
        numerical = (evaluate_morph(*(point + delta), p)[0]
                     - evaluate_morph(*(point - delta), p)[0]) / 2e-5
        assert evaluate_morph(*point, p)[1][axis] == pytest.approx(numerical, abs=2e-8)


def test_morph_is_immediately_after_wall_layers():
    from mode_catalog import SUB_TABS
    for family in ("tpms", "lattice"):
        modes = SUB_TABS[family]
        assert modes.index(MORPH_MODE) == modes.index("Wall Layers") + 1


@pytest.mark.parametrize("kwargs", [{"material_1": "missing"}, {"material_2": "missing"},
                                   {"cell_2": 0}, {"cell_2": float("nan")}])
def test_invalid_material_settings(kwargs):
    with pytest.raises(ValueError):
        MorphParameters(**kwargs)


@pytest.mark.parametrize("target", [1, 2])
@pytest.mark.parametrize("variant", VARIANTS)
def test_phase_target_shifts_and_complete_gradient(target, variant):
    from dataclasses import replace
    p = MorphParameters(phase_target=target, phase_shift=(.25, -.1, .3), variant=variant)
    point = np.array([1.3, 2.7, 14.1])
    gradient = evaluate_morph(*point, p)[1]
    for axis in range(3):
        delta = np.eye(3)[axis] * 1e-5
        numerical = (evaluate_morph(*(point + delta), p)[0]
                     - evaluate_morph(*(point - delta), p)[0]) / 2e-5
        assert gradient[axis] == pytest.approx(numerical, abs=2e-8)
    # In Normal mode only the selected endpoint receives fixed phase shifts.
    for z, name, endpoint in ((3., p.material_1, 1), (25., p.material_2, 2)):
        coords = np.array([1.3, 2.7, z]) * 2 * np.pi / p.cell
        if target == endpoint:
            coords += 2 * np.pi * np.array(p.phase_shift)
        expected = TPMS_FUNCTIONS[name](*coords)
        assert evaluate_morph(1.3, 2.7, z, replace(p, variant="Normal"))[0] == pytest.approx(expected)


@pytest.mark.parametrize("ratio", [0., .3, .5, 1.])
def test_fixed_blend_uses_constant_weights_and_preserves_phase(ratio):
    from dataclasses import replace
    p = MorphParameters(fixed_blend=True, blend_ratio=ratio,
                        phase_target=1, phase_shift=(.25, -.1, .3))
    for z in (-2., 0., 13., 30., 35.):
        point = np.array([1.3, 2.7, z])
        first_coords = point * 2 * np.pi / p.cell + 2 * np.pi * np.array(p.phase_shift)
        second_coords = point * 2 * np.pi / p.cell
        expected = ((1 - ratio) * TPMS_FUNCTIONS[p.material_1](*first_coords)
                    + ratio * TPMS_FUNCTIONS[p.material_2](*second_coords))
        field, gradient, eta, _ = evaluate_morph(*point, p)
        assert field == pytest.approx(expected)
        assert eta == ratio
        assert evaluate_morph(*point, replace(p, axis="X", start=5, end=5))[0] == field


@pytest.mark.parametrize("target", [1, 2])
@pytest.mark.parametrize("variant", VARIANTS)
def test_fixed_blend_complete_gradient_with_modulation(target, variant):
    p = MorphParameters(fixed_blend=True, blend_ratio=.3, variant=variant,
                        phase_target=target, phase_shift=(.25, -.1, .3), start=0, end=0)
    point = np.array([1.3, 2.7, 14.1])
    field, gradient, eta, _ = evaluate_morph(*point, p)
    assert eta == .3
    for axis in range(3):
        delta = np.eye(3)[axis] * 1e-5
        numerical = (evaluate_morph(*(point + delta), p)[0]
                     - evaluate_morph(*(point - delta), p)[0]) / 2e-5
        assert gradient[axis] == pytest.approx(numerical, abs=2e-8)


@pytest.mark.parametrize("ratio", [-.1, 1.1, float("nan")])
def test_fixed_blend_rejects_invalid_ratio(ratio):
    with pytest.raises(ValueError):
        MorphParameters(fixed_blend=True, blend_ratio=ratio)


@pytest.mark.parametrize("variant,target,fixed", [("Normal", .2, True), ("Phased", .35, False),
                                                 ("TransitionPhase", .6, True)])
def test_density_solver_converges_with_fewer_mesh_extractions(variant, target, fixed):
    p = MorphParameters(dimensions=(6, 6, 6), cell=1.5, start=2, end=4, spacing=.1,
                        target=target, variant=variant, fixed_blend=fixed)
    model = generate_morph(p)
    mesh = small_test_mesh(model)
    assert abs(mesh.volume / 216 - target) <= .001
    assert model.profile["morph_quality"]["valid"]
    assert model.profile["morph_mesh_evaluations"] <= 8
    assert model.profile["morph_density_seconds"] > 0


@pytest.mark.parametrize("inverted", [False, True])
def test_volume_only_integral_matches_trimesh_across_chunks(inverted):
    from services.tpms_morph_mesh import _signed_mesh_volume
    mesh = trimesh.creation.icosphere(subdivisions=7, radius=2.)
    mesh.apply_scale([.7, 1.3, 2.])
    mesh.apply_translation([3., -7., 11.])
    if inverted:
        mesh.invert()
    assert len(mesh.faces) > 131_072
    assert _signed_mesh_volume(mesh.vertices, mesh.faces) == pytest.approx(mesh.volume, rel=1e-12)


def test_volume_only_integral_respects_cavities_and_empty_meshes():
    from services.tpms_morph_mesh import _signed_mesh_volume
    outer = trimesh.creation.box(extents=[2., 2., 2.])
    inner = trimesh.creation.box()
    inner.invert()
    cavity = trimesh.util.concatenate([outer, inner])
    assert _signed_mesh_volume(cavity.vertices, cavity.faces) == pytest.approx(7.)
    assert _signed_mesh_volume(np.empty((0, 3)), np.empty((0, 3), dtype=int)) == 0.
