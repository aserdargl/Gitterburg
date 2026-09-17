"""Validate the isolated clean-room Gyroid constrained-PIA experiment."""

import numpy as np

from tools.gyroid_cpia_constants import CELL_SIZE_MM, CONTROL_POINT_COUNT
from tools.gyroid_cpia_fitting import fit_constrained, fit_independent, open_uniform_knots, seam_metrics
from tools.gyroid_cpia_geometry import adjoining_patch_grids, gyroid_value
from tools.run_gyroid_cpia_experiment import run_experiment


def test_analytic_samples_satisfy_gyroid_equation():
    """Every generated point must lie on the intended Gyroid zero level."""
    patches = adjoining_patch_grids(21)
    phases = np.concatenate(patches) * (2.0 * np.pi / CELL_SIZE_MM)
    np.testing.assert_allclose(gyroid_value(phases), 0.0, atol=1.0e-14)


def test_constraints_remove_c0_c1_c2_seam_mismatch():
    """Projected CPIA must improve all seam orders over independent PIA."""
    samples = adjoining_patch_grids(CONTROL_POINT_COUNT)
    knots = open_uniform_knots(CONTROL_POINT_COUNT)
    independent = [fit_independent(patch, knots)[0] for patch in samples]
    constrained = fit_constrained(*samples, knots)[:2]
    baseline = seam_metrics(*independent, knots)
    improved = seam_metrics(*constrained, knots)
    assert improved["c1_mm"] < baseline["c1_mm"]
    assert improved["c2_mm"] < baseline["c2_mm"]
    assert max(improved.values()) < 1.0e-9


def test_step_roundtrip_keeps_two_curved_faces(tmp_path):
    """The constrained result must survive STEP exchange within the error limit."""
    report = run_experiment(tmp_path)
    payload = (tmp_path / "gyroid_constrained.step").read_text(encoding="ascii")
    assert "B_SPLINE_SURFACE" in payload
    assert report["constrained"]["step"]["faces"] == 2
    assert report["constrained"]["sampled_error_pass"]
