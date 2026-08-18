from __future__ import annotations

import numpy as np
import pytest

from core.libraries import lattice_library
from services.beam_preview_builder import build_beam_preview_model
from services.beam_preview_constants import BEAM_PREVIEW_BACKEND


def test_bcc_preview_contains_only_instanced_geometry() -> None:
    """Direct Preview must retain transforms instead of triangle arrays."""
    model = build_beam_preview_model(_values("BCC"), None)
    geometry = model.beam_preview_geometry
    assert model.vertices.shape == (0, 3)
    assert model.faces.shape == (0, 3)
    assert len(geometry.centers) == 216
    assert len(geometry.nodes) == 91
    assert geometry.radius > 0.0
    assert model.profile["preview_backend"] == BEAM_PREVIEW_BACKEND


def test_classic_beam_centers_follow_the_implicit_centerlines() -> None:
    """Instanced centerlines must be zeros of each established distance field."""
    for structure in ("BCC", "FCC", "Octet Truss", "Cubic"):
        geometry = build_beam_preview_model(_values(structure), None).beam_preview_geometry
        phase = geometry.centers[:64] * (2.0 * np.pi / 2.0)
        field = lattice_library(structure, phase[:, 0], phase[:, 1], phase[:, 2])
        np.testing.assert_allclose(field, 0.0, atol=2e-6)


def test_physical_thickness_sets_beam_radius() -> None:
    """Physical strut thickness must map to half-diameter beam radius."""
    values = {**_values("Cubic"), "thickness_control_mode": "thickness", "field_thickness": 0.8}
    geometry = build_beam_preview_model(values, None).beam_preview_geometry
    assert geometry.radius == pytest.approx(0.4)


def _values(structure: str) -> dict[str, object]:
    return {
        "length": 6.0, "width": 6.0, "height": 6.0,
        "cell": 2.0, "density": 30.0, "tpms": structure,
    }
