"""Routine generation must retain telemetry without full mesh diagnostic scans."""

from unittest.mock import patch

import pytest

from services.model_generation_result import generate_model_result
from services.model_service_constants import GENERATION_ASSEMBLY_STAGE


@pytest.mark.parametrize("origin", ["positive", "centered"])
@pytest.mark.parametrize("preview", [False, True])
def test_generation_does_not_scan_mesh_for_diagnostic_logging(origin, preview):
    """Both origin paths must skip expensive evidence scans, including full production."""
    values = dict(length=2., width=2., height=2., cell=2., density=30.,
                  mesh=.3, boundary="Cuboid", tpms="Gyroid", z_origin_mode=origin)
    with patch("services.mesh_diagnostic_log._record_mesh") as diagnostic:
        result = generate_model_result("Normal", values, None, None, None, preview)
    assert result.is_success, result.error
    assert len(result.value.faces) > 0
    diagnostic.assert_not_called()


def test_origin_work_is_accounted_as_assembly():
    """Origin transformations must not inflate the statistics phase."""
    values = dict(length=2., width=2., height=2., cell=2., density=30.,
                  mesh=.3, boundary="Cuboid", tpms="Gyroid")
    events = []
    with patch("services.model_generation_result.set_generation_stage", side_effect=events.append):
        with patch("services.model_generation_result.apply_model_z_origin", side_effect=
                   lambda model, _: (events.append("origin"), model)[1]):
            result = generate_model_result("Normal", values, None, None, None, False)
    assert result.is_success, result.error
    assert events.index(GENERATION_ASSEMBLY_STAGE) < events.index("origin")

