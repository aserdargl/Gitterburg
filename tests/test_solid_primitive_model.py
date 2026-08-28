from __future__ import annotations

import math

import pytest

from services.solid_primitive_constants import (
    SOLID_BOX,
    SOLID_CYLINDER,
    SOLID_SPHERE,
    SOLID_Z_CENTERED,
    SOLID_Z_NEGATIVE,
    SOLID_Z_POSITIVE,
)
from services.solid_primitive_model import build_solid_primitive_model
from services.solid_primitive_spec import SolidPrimitiveSpec


@pytest.mark.parametrize(
    ("mode", "expected"),
    ((SOLID_Z_POSITIVE, (0.0, 20.0)), (SOLID_Z_NEGATIVE, (-20.0, 0.0)), (SOLID_Z_CENTERED, (-10.0, 10.0))),
)
def test_box_z_placement_uses_the_selected_origin(mode: str, expected: tuple[float, float]) -> None:
    """Each Z mode must place a 20 mm box on the requested side of zero."""
    model = _model(SOLID_BOX, mode)
    assert (model.grid_min[2], model.grid_max[2]) == pytest.approx(expected)
    assert model.stats.solid_volume == pytest.approx(8000.0)


@pytest.mark.parametrize("kind", (SOLID_BOX, SOLID_CYLINDER, SOLID_SPHERE))
def test_every_primitive_is_a_closed_positive_volume_mesh(kind: str) -> None:
    """All palette commands must generate usable triangle geometry."""
    model = _model(kind, SOLID_Z_POSITIVE)
    assert model.vertices.shape[1] == 3
    assert model.faces.shape[1] == 3
    assert model.stats.solid_volume > 0.0
    assert model.stats.surface_area > 0.0


def test_sphere_negative_mode_is_tangent_to_z_zero() -> None:
    """A negative sphere must extend from -diameter to the Z=0 tangent plane."""
    model = _model(SOLID_SPHERE, SOLID_Z_NEGATIVE)
    assert (model.grid_min[2], model.grid_max[2]) == pytest.approx((-20.0, 0.0), abs=1.0e-5)
    assert model.stats.solid_volume == pytest.approx(4000.0 * math.pi / 3.0)


def _model(kind: str, mode: str):
    spec = SolidPrimitiveSpec("solid:test:1", kind, "Test Solid", z_mode=mode)
    result = build_solid_primitive_model(spec)
    assert result.is_success, result.error
    return result.value

