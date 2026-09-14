"""Full-cell regressions must prove actual closure, phase and curved STEP readback."""

import numpy as np
import pytest
from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.TopAbs import TopAbs_IN, TopAbs_OUT
from OCP.gp import gp_Pnt

from tools import run_tpms_cell_experiment as experiment
from tools.tpms_cell_experiment_atlas import patch_descriptors, patch_grid


def test_full_atlas_covers_cell_and_satisfies_nodal_equation():
    """Every reflected patch stays on the nodal zero-level surface within the cell."""
    grids = np.asarray([patch_grid(index, reflection, 13) for index, reflection in patch_descriptors()])
    assert len(grids) == 48
    assert grids.min() == 0
    assert grids.max() == experiment.CELL_SIZE_MM
    phases = grids * (2 * np.pi) / experiment.CELL_SIZE_MM
    np.testing.assert_allclose(np.cos(phases).sum(axis=-1), 0, atol=1e-14)


def test_capped_cell_roundtrip_is_closed_and_preserves_analytic_phase(tmp_path):
    """All 48 curved faces and six domain caps must retain correct shape and volume."""
    surfaces, descriptors, solid, diagnostics = experiment.build_cell()
    report = experiment.validate_export(tmp_path / "cell.step", solid, surfaces, descriptors)
    assert diagnostics["boundary_loops"] == 6
    assert diagnostics["solid"] == dict(free_edges=0, multiple_edges=0, valid=True)
    assert report["roundtrip"]["solids"] == 1
    assert report["roundtrip"]["faces"] == 54
    assert report["spline_face_count"] == 48
    assert report["sampled_error_pass"] and report["phase_volume_pass"]
    for point, expected in [((1., 1., 1.), TopAbs_IN), ((.01, .01, .01), TopAbs_OUT)]:
        assert BRepClass3d_SolidClassifier(solid, gp_Pnt(*point), 1e-7).State() == expected


def test_missing_patch_cannot_be_reported_as_complete_cell(monkeypatch):
    """A missing interface face must not return a successful capped cell."""
    descriptors = patch_descriptors()[:-1]
    monkeypatch.setattr(experiment, "patch_descriptors", lambda: descriptors)
    with pytest.raises(RuntimeError):
        experiment.build_cell()

