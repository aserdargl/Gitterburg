"""Physical patch tests and full arbitrary-solid optimization regressions."""
import numpy as np
import pyvista as pv
import pytest
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve

from services.import_geometry import load_imported_geometry
from services.topology_domain import prepare_topology_domain
from services.topology_models import TopologyRegion, TopologySettings
from services.topology_optimizer import TopologyOptimizer, _filter_arrays, load_topology_backend


@pytest.fixture
def backend():
    try:
        return load_topology_backend()
    except (ImportError, RuntimeError) as exc:
        pytest.skip(f"Native topology module is not installed: {exc}")


def conditions(force=(0, 0, -100)):
    return (TopologyRegion("Fixed", (0, 0.01, 0, 1, 0, 1)),
            TopologyRegion("Force", (0.99, 1, 0, 1, 0, 1), force))


def domain(settings=None, regions=None):
    result = prepare_topology_domain(pv.Box(bounds=(0, 4, 0, 2, 0, 2)), settings or TopologySettings(resolution=8, volume_fraction=0.6), regions or conditions())
    assert result.is_success, result.error
    return result.value


def test_uniaxial_patch_matches_exact_extension(backend):
    settings = TopologySettings(resolution=8, young=1000, poisson=0, volume_fraction=0.6)
    model = domain(settings, conditions((100, 0, 0)))
    stiffness = backend.topology_hex_stiffness(model.spacing, settings.poisson)
    # The boundary forces are distributed equally over nodes, so use a consistent
    # traction load: corners/edges receive the corresponding face-area fractions.
    force = np.zeros_like(model.force).reshape(-1, 3)
    for cell in model.cells:
        face = cell[[1, 2, 6, 5]]
        if np.allclose(model.points[face, 0], 4):
            force[face, 0] += 100 / 4 * model.spacing**2 / 4
    u, _, compliance, residual = backend.topology_analyze(model.dofs, stiffness, np.ones(len(model.cells)), model.fixed, force.ravel(), settings.young)
    displacement = u.reshape(-1, 3)
    assert np.allclose(displacement[:, 0], model.points[:, 0] * 100 / (4 * settings.young), atol=1e-9)
    assert np.allclose(displacement[:, 1:], 0, atol=1e-9)
    assert compliance == pytest.approx(10.0, rel=1e-7)
    assert residual < 1e-7


def test_rust_elasticity_matches_independent_sparse_solution(backend):
    model = domain()
    ke = backend.topology_hex_stiffness(model.spacing, 0.3)
    rho = np.linspace(0.2, 1, len(model.cells))
    u, energies, compliance, _ = backend.topology_analyze(model.dofs, ke, rho, model.fixed, model.force, 2000)
    rows = np.broadcast_to(model.dofs[:, :, None], (len(rho), 24, 24)).ravel()
    cols = np.broadcast_to(model.dofs[:, None, :], (len(rho), 24, 24)).ravel()
    values = ((2000 * (1e-6 + (1 - 1e-6) * rho**3))[:, None, None] * ke).ravel()
    matrix = coo_matrix((values, (rows, cols)), shape=(len(u), len(u))).tocsr()
    free = np.setdiff1d(np.arange(len(u)), model.fixed)
    expected = np.zeros(len(u))
    expected[free] = spsolve(matrix[free][:, free], model.force[free])
    assert np.allclose(u, expected, rtol=1e-5, atol=1e-8)
    assert compliance == pytest.approx(model.force @ expected, rel=1e-7)
    assert np.all(energies >= 0)


def test_oc_update_preserves_regions_and_volume(backend):
    centers = np.column_stack((np.arange(8), np.zeros((8, 2))))
    offsets, neighbors, weights = _filter_arrays(centers, 1.5)
    rho = np.full(8, 0.5)
    rho[0], rho[-1] = 1, 0
    mask = np.array([1, 0, 0, 0, 0, 0, 0, -1], dtype=np.int64)
    updated = backend.topology_update(rho, np.arange(1, 9, dtype=float), offsets, neighbors, weights, mask, 0.5)
    assert updated[0] == 1 and updated[-1] == 0
    assert updated.sum() == pytest.approx(4, abs=1e-7)
    assert np.max(abs(updated - rho)) <= 0.150001


@pytest.mark.parametrize("region,error", [
    (TopologyRegion("Force", (0, 0.01, 0, 1, 0, 1)), "overlap"),
    (TopologyRegion("Force", (0.99, 1, 0, 1, 0, 1), (0, 0, 0)), "nonzero"),
    (TopologyRegion("Force", (0.4, 0.41, 0.4, 0.41, 0.4, 0.41)), "no boundary"),
])
def test_invalid_load_regions_fail(region, error):
    result = prepare_topology_domain(pv.Box(), TopologySettings(resolution=8), (conditions()[0], region))
    assert not result.is_success and error in result.error


def test_reject_open_geometry_and_unrestrained_solid():
    assert not prepare_topology_domain(pv.Plane(), TopologySettings(), conditions()).is_success
    result = prepare_topology_domain(pv.Box(), TopologySettings(), (conditions()[1],))
    assert not result.is_success and "noncollinear" in result.error


def test_target_must_accommodate_protected_attachment_regions():
    result = prepare_topology_domain(pv.Box(), TopologySettings(resolution=4, volume_fraction=0.1), conditions())
    assert not result.is_success and "protected" in result.error


def test_full_import_optimization_export_roundtrip(tmp_path, backend):
    path = tmp_path / "solid.stl"
    original = pv.Box(bounds=(0, 4, 0, 2, 0, 2)).triangulate()
    original.save(path)
    imported = load_imported_geometry(str(path))
    before = imported.mesh.points.copy()
    events = []
    settings = TopologySettings(resolution=8, iterations=30, volume_fraction=0.65)
    result = TopologyOptimizer(backend).run(imported.mesh, settings, conditions(), lambda *event: events.append(event), lambda: False)
    assert result.is_success, result.error
    output = result.value
    assert len(output.history) > 1
    assert output.history[-1][1] < output.history[0][1]
    assert np.mean(output.densities) == pytest.approx(settings.volume_fraction, abs=1e-5)
    assert output.surface is not None, output.message
    assert output.final_compliance >= output.initial_compliance * 0.999
    assert output.max_displacement > 0
    assert np.array_equal(imported.mesh.points, before)
    exported = tmp_path / "optimized.stl"
    output.surface.save(exported)
    reopened = pv.read(exported).clean()
    assert reopened.n_cells > 0 and reopened.n_open_edges == 0
    assert events[-1][0] == 100


def test_arbitrary_curved_solid_and_keep_out(backend):
    source = pv.Sphere(radius=2, theta_resolution=24, phi_resolution=24)
    settings = TopologySettings(resolution=8, volume_fraction=0.7, iterations=3)
    regions = (TopologyRegion("Fixed", (0, 0.2, 0, 1, 0, 1)),
               TopologyRegion("Force", (0.8, 1, 0, 1, 0, 1)),
               TopologyRegion("Exclude", (0.35, 0.65, 0.35, 0.65, 0.35, 0.65)))
    prepared = prepare_topology_domain(source, settings, regions)
    assert prepared.is_success, prepared.error
    result = TopologyOptimizer(backend).run(source, settings, regions, lambda *_: None, lambda: False)
    assert result.is_success, result.error
    assert np.all(result.value.densities[prepared.value.passive == -1] == 0)


def test_cancelled_optimization_returns_no_product(backend):
    result = TopologyOptimizer(backend).run(pv.Box(), TopologySettings(), conditions(), lambda *_: None, lambda: True)
    assert not result.is_success and "cancelled" in result.error


def test_bad_native_indices_fail_without_crashing(backend):
    with pytest.raises(ValueError):
        backend.topology_analyze(np.full((1, 24), 999999, dtype=np.int64), np.eye(24), np.ones(1), np.array([0], dtype=np.int64), np.ones(24), 1000)


def test_native_elastic_solver_accepts_cancellation(backend):
    model = domain()
    with pytest.raises(ValueError, match="cancelled"):
        backend.topology_analyze(model.dofs, backend.topology_hex_stiffness(model.spacing, 0.3),
                                 np.ones(len(model.cells)), model.fixed, model.force, 1000, lambda: True)


@pytest.mark.parametrize("extension", ["stl", "obj", "ply", "vtp"])
def test_shared_mesh_import_formats(tmp_path, extension):
    path = tmp_path / f"source.{extension}"
    pv.Sphere(theta_resolution=16, phi_resolution=16).save(path)
    imported = load_imported_geometry(str(path))
    assert imported.mesh.n_cells > 0 and imported.mesh.n_open_edges == 0


@pytest.mark.parametrize("extension", ["step", "iges"])
def test_native_cad_import_prepares_a_general_solid(tmp_path, extension):
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox

    path = tmp_path / f"solid.{extension}"
    shape = BRepPrimAPI_MakeBox(4, 2, 2).Shape()
    if extension == "step":
        from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
        writer = STEPControl_Writer()
        writer.Transfer(shape, STEPControl_AsIs)
        writer.Write(str(path))
    else:
        from OCP.IGESControl import IGESControl_Writer
        writer = IGESControl_Writer()
        writer.AddShape(shape)
        writer.Write(str(path))
    imported = load_imported_geometry(str(path))
    from services.import_geometry_constants import IMPORTED_CAD_FACE_ID_ARRAY
    from services.topology_selection import TopologyPickGeometry

    assert len(np.unique(imported.mesh.cell_data[IMPORTED_CAD_FACE_ID_ARRAY])) == 6
    assert len(TopologyPickGeometry(imported.mesh).surface(0)) == 2
    prepared = prepare_topology_domain(imported.mesh, TopologySettings(resolution=8, volume_fraction=0.6), conditions())
    assert prepared.is_success, prepared.error


def test_exclusion_cannot_split_the_load_path():
    regions = (*conditions(), TopologyRegion("Exclude", (0.4, 0.6, 0, 1, 0, 1)))
    result = prepare_topology_domain(pv.Box(), TopologySettings(resolution=8, volume_fraction=0.6), regions)
    assert not result.is_success and "disconnected" in result.error


def test_boundary_selection_snaps_to_non_aligned_source_extents():
    source = pv.Box(bounds=(0, 4, 0, 1.3, 0, 2))
    regions = (TopologyRegion("Fixed", (0, 1, 0, 0.01, 0, 1)),
               TopologyRegion("Force", (0, 1, 0.99, 1, 0, 1)))
    result = prepare_topology_domain(source, TopologySettings(resolution=8, volume_fraction=0.8), regions)
    assert result.is_success, result.error
    assert result.value.force.reshape(-1, 3).sum(axis=0) == pytest.approx((0, 0, -100))


@pytest.mark.parametrize("settings", [TopologySettings(young=float("nan")), TopologySettings(resolution=9999), TopologySettings(volume_fraction=0)])
def test_invalid_settings_fail_before_allocating(settings):
    assert not prepare_topology_domain(pv.Box(), settings, conditions()).is_success


def test_testplate_default_grid_adapts_to_its_thickness():
    from pathlib import Path

    import os

    asset_root = Path(os.environ.get("GITTERBURG_TEST_ASSET_ROOT", Path(__file__).resolve().parents[1]))
    source = load_imported_geometry(str(asset_root / "TestPlate_1.STL")).mesh
    settings = TopologySettings()
    events = []
    regions = (TopologyRegion("Fixed", (0, 1, 0, 0.01, 0, 1)),
               TopologyRegion("Force", (0, 1, 0.99, 1, 0, 1)))
    result = prepare_topology_domain(source, settings, regions, progress=lambda *event: events.append(event))
    assert result.is_success, result.error
    assert result.value.grid_shape == (2, 20, 10)
    assert len(result.value.cells) == 400
    assert result.value.spacing == 1
    assert settings.resolution == 16
    assert any("16 -> 20" in text for _, text, _ in events)


def test_preparation_can_cancel_before_sampling(monkeypatch):
    cancelled = False
    def report(percent, _text, _preview):
        nonlocal cancelled
        cancelled = percent == 6
    def must_not_sample(*_args, **_kwargs):
        pytest.fail("Sampling started after cancellation")
    monkeypatch.setattr(pv.PolyData, "select_interior_points", must_not_sample)
    result = prepare_topology_domain(pv.Box(), TopologySettings(), conditions(),
                                     progress=report, cancelled=lambda: cancelled)
    assert not result.is_success and "cancelled" in result.error


def test_extremely_thin_solid_reports_the_required_grid_limit():
    source = pv.Box(bounds=(0, 0.03125, 0, 20, 0, 10))
    result = prepare_topology_domain(source, TopologySettings(), conditions())
    assert not result.is_success
    assert "1280" in result.error and "limit is 128" in result.error


def test_preparation_and_first_solve_report_distinct_stages(backend):
    events = []
    settings = TopologySettings(resolution=8, iterations=2, volume_fraction=0.65)
    result = TopologyOptimizer(backend).run(pv.Box(bounds=(0, 4, 0, 2, 0, 2)), settings,
        conditions(), lambda *event: events.append(event), lambda: False)
    assert result.is_success, result.error
    texts = [text for _, text, _ in events]
    assert any("Sampling solid grid" in text for text in texts)
    assert any("Solving original solid" in text for text in texts)
    assert any("Solving iteration 1/2" in text for text in texts)
    assert [percent for percent, _, _ in events] == sorted(percent for percent, _, _ in events)
    assert events[-1][0] == 100
