"""Verify the isolated experiment produces curved STEP rather than triangle faces."""

import numpy as np

from tools import run_tpms_spline_experiment as experiment
from tools.tpms_spline_experiment_surface import surface_grid


def test_reference_samples_satisfy_primitive_equation():
    """The quad reference is the repository's Schwarz P nodal zero-level surface."""
    phases = surface_grid(13) * (2 * np.pi) / experiment.CELL_SIZE_MM
    np.testing.assert_allclose(np.cos(phases).sum(axis=-1), 0, atol=1e-14)


def test_spline_step_roundtrip_retains_curvature_and_sampled_accuracy(tmp_path, monkeypatch):
    """Readback must retain one curved open face with acceptable independent error."""
    monkeypatch.setattr(experiment, "OUTPUT_DIRECTORY", tmp_path)
    report = experiment.run_case(7)
    payload = (tmp_path / "primitive_7_spline.step").read_text(encoding="ascii")
    assert "B_SPLINE_SURFACE" in payload
    assert report["spline"]["faces"] == 1
    assert report["spline"]["solids"] == 0
    assert report["spline"]["open_components"] == 1
    assert report["faceted"]["faces"] == 72
    assert report["sampled_error_pass"]
    assert report["spline_bytes"] < report["faceted_bytes"]

