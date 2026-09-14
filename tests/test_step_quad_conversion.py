"""Bounded quad conversion must preserve sharp features and actual CAD exchange."""

from unittest.mock import patch

import numpy as np
import pytest
import trimesh

from services.result import Result
from services.step_export_outcome import StepExportOutcome
from services.step_mesh_exporter import export_step_geometry
from services.step_quad_constants import QUAD_MAX_DISTANCE_MM
from services.step_quad_planner import plan_step_quads
from services.step_quad_surface import bilinear_quad_surface
from services.step_solid_kernel import export_step_solid


def _quad(height):
    return trimesh.Trimesh(vertices=[[0, 0, 0], [1, 0, 0], [1, 1, height], [0, 1, 0]],
                           faces=[[0, 1, 2], [0, 2, 3]], process=False)


def test_actual_quad_surface_stays_within_mesh_distance_envelope():
    """Independent closest-point samples must agree with the conservative envelope."""
    mesh = _quad(.0001)
    plan = plan_step_quads(mesh)
    surface = bilinear_quad_surface(mesh.vertices[plan.quads[0]])
    points = np.asarray([surface.Value(float(u), float(v)).Coord()
                         for u in np.linspace(0, 1, 20) for v in np.linspace(0, 1, 20)])
    _, distances, _ = trimesh.proximity.closest_point_naive(mesh, points)
    assert distances.max() <= plan.maximum_distance_mm
    assert plan.maximum_distance_mm <= QUAD_MAX_DISTANCE_MM
    assert len(plan.quads) * 2 + len(plan.triangles) == len(mesh.faces)


@pytest.mark.parametrize("height", [.1, 2.])
def test_out_of_tolerance_or_sharp_fold_keeps_source_triangles(height):
    """Neither large warping nor sharp folds may be rounded by quad conversion."""
    mesh = _quad(height)
    plan = plan_step_quads(mesh)
    assert len(plan.quads) == 0
    np.testing.assert_array_equal(plan.triangles, mesh.faces)


def test_concave_boundary_cannot_be_replaced_by_bilinear_quad():
    """A re-entrant planar boundary must not be filled by a convex quad patch."""
    mesh = _quad(0)
    mesh.vertices[2] = [.2, .2, 0]
    plan = plan_step_quads(mesh)
    assert len(plan.quads) == 0
    assert len(plan.triangles) == 2


def test_curved_open_surface_uses_real_isolated_worker(tmp_path):
    """Desktop's shared worker must report a curved surface rather than a solid."""
    mesh = _quad(.0001)
    path = tmp_path / "quad.step"
    report = export_step_geometry(path, mesh.vertices, mesh.faces)
    assert report["representation"] == "spline"
    assert report["faces"] == 1 and report["solids"] == 0
    assert report["open_components"] == 1
    assert "B_SPLINE_SURFACE" in path.read_text(encoding="ascii")
    assert "1 curved patches" in StepExportOutcome(str(path), report).summary


def test_curved_closed_body_preserves_volume_and_face_count(tmp_path):
    """A slightly warped closed cube must remain a valid solid after STEP exchange."""
    mesh = trimesh.creation.box()
    mesh.vertices[7, 2] += .00001
    report = export_step_solid(tmp_path / "warped.step", mesh.vertices, mesh.faces)
    assert report["solids"] == 1
    assert report["representation"] == "spline"
    assert report["curved_quad_faces"] > 0
    assert report["volume"] == pytest.approx(mesh.volume, rel=1e-5)
    assert report["area"] == pytest.approx(mesh.area, rel=1e-5)


def test_failed_quad_validation_reports_fallback_without_changing_source(tmp_path):
    """Invalid approximation must retain the original geometry and expose the reason."""
    mesh = _quad(.0001)
    before = mesh.vertices.copy()
    with patch("services.step_surface_export.try_quad_shape", return_value=Result.fail("rejected test geometry")):
        report = export_step_solid(tmp_path / "original.step", mesh.vertices, mesh.faces, allow_open=True)
    assert report["representation"] == "faceted"
    assert report["faceted_reasons"] == ["rejected test geometry"]
    assert report["faces"] == 2
    assert report["area"] == pytest.approx(mesh.area, rel=1e-5)
    np.testing.assert_array_equal(mesh.vertices, before)


def test_invalid_spline_exchange_retries_original_geometry(tmp_path):
    """A CAD-valid patch which fails STEP readback must not break original export."""
    from services.step_exchange_adapter import checked_step_exchange

    mesh = _quad(.0001)
    original = checked_step_exchange
    responses = iter([Result.fail("rejected spline exchange")])
    def exchange(*args):
        return next(responses, None) or original(*args)
    with patch("services.step_surface_export.checked_step_exchange", side_effect=exchange):
        report = export_step_solid(tmp_path / "retry.step", mesh.vertices, mesh.faces, allow_open=True)
    assert report["representation"] == "faceted"
    assert report["faces"] == 2
    assert report["faceted_reasons"] == ["rejected spline exchange"]

