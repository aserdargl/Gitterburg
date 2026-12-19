"""The general equation-to-STEP experiment must yield a valid, exchanged TPMS solid."""

import numpy as np

from tools import run_tpms_equation_step_experiment as experiment
from tools.tpms_equation_step_field import TpmsField
from tools.tpms_equation_step_quads import surface_net


def test_surface_net_is_manifold_and_on_equation():
    """Projected quad corners lie on the Gyroid surface and edges are manifold."""
    field = TpmsField("Gyroid", 10.0)
    vertices, quads, diagnostics = surface_net(field, np.array([10.0, 10.0, 10.0]), 8)
    assert len(quads) > 0
    assert diagnostics["nonmanifold_edges"] == 0
    assert diagnostics["degenerate_quads"] == 0
    assert field.distance_estimate(vertices[np.unique(quads)]).max() < 1e-9


def test_gyroid_cell_passes_volume_deviation_and_step_readback(tmp_path):
    """One Gyroid cell becomes one valid spline solid with its exact 50 percent phase volume."""
    report = experiment.build_structure("Gyroid", (1, 1, 1), tmp_path, resolutions=(8,), fit="interpolate")
    attempt = report["attempts"][-1]
    assert report["passed"], attempt.get("error")
    assert attempt["step"]["solids"] == 1
    assert attempt["step"]["bspline_faces"] > 0
    assert abs(attempt["volume_mm3"] - 500.0) < 1e-3


def test_toleranced_fit_uses_fewer_poles_and_still_passes(tmp_path):
    """Fewest-pole least squares stays within tolerance and shrinks the STEP file."""
    exact = experiment.build_structure("Gyroid", (1, 1, 1), tmp_path, resolutions=(8,), fit="interpolate")
    reduced = experiment.build_structure("Gyroid", (1, 1, 1), tmp_path, resolutions=(8,), fit="approximate")
    exact_attempt, reduced_attempt = exact["attempts"][-1], reduced["attempts"][-1]
    assert reduced["passed"], reduced_attempt.get("error")
    assert reduced_attempt["max_deviation_mm"] <= experiment.DEVIATION_LIMIT_MM
    assert reduced_attempt["patches"]["poles"] < exact_attempt["patches"]["poles"] / 2
    assert reduced_attempt["step"]["bytes"] < exact_attempt["step"]["bytes"]
    assert abs(reduced_attempt["volume_mm3"] - 500.0) < 0.05
