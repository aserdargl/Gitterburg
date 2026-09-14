from __future__ import annotations

import math
from dataclasses import fields

import pytest

from services.solid_primitive_constants import (
    SOLID_BOX,
    SOLID_CYLINDER,
    SOLID_SPHERE,
    SOLID_SURFACE_XY,
    SOLID_SURFACE_XZ,
    SOLID_SURFACE_YZ,
    SOLID_SURFACE_SELECTED,
)
from services.solid_primitive_model import build_solid_primitive_model
from services.solid_primitive_spec import SolidPrimitiveSpec


@pytest.mark.parametrize(
    ("surface", "expected_min", "expected_max"),
    (
        (SOLID_SURFACE_XY, (-10.0, -6.0, -3.0), (10.0, 6.0, 3.0)),
        (SOLID_SURFACE_YZ, (-3.0, -10.0, -6.0), (3.0, 10.0, 6.0)),
        (SOLID_SURFACE_XZ, (-10.0, -3.0, -6.0), (10.0, 3.0, 6.0)),
    ),
)
def test_box_is_centered_on_each_selected_surface(surface, expected_min, expected_max) -> None:
    """Height must follow the plane normal while every axis straddles zero."""
    model = _model(SOLID_BOX, surface, length=20, width=12, height=6)
    assert model.grid_min == pytest.approx(expected_min)
    assert model.grid_max == pytest.approx(expected_max)
    assert model.stats.solid_volume == pytest.approx(1440.0)


@pytest.mark.parametrize(
    ("surface", "normal_axis"),
    ((SOLID_SURFACE_XY, 2), (SOLID_SURFACE_YZ, 0), (SOLID_SURFACE_XZ, 1)),
)
def test_cylinder_height_follows_selected_surface_normal(surface: str, normal_axis: int) -> None:
    """Cylinder height must extend equally along both signs of the normal axis."""
    model = _model(SOLID_CYLINDER, surface, radius=5, height=14)
    spans = [model.grid_max[index] - model.grid_min[index] for index in range(3)]
    assert spans[normal_axis] == pytest.approx(14.0)
    assert all(abs(model.grid_min[index] + model.grid_max[index]) < 1.0e-5 for index in range(3))


@pytest.mark.parametrize("kind", (SOLID_BOX, SOLID_CYLINDER, SOLID_SPHERE))
def test_every_primitive_is_a_closed_positive_volume_mesh(kind: str) -> None:
    """All palette commands must generate usable triangle geometry."""
    model = _model(kind, SOLID_SURFACE_XY)
    assert model.vertices.shape[1] == 3
    assert model.faces.shape[1] == 3
    assert model.stats.solid_volume > 0.0
    assert model.stats.surface_area > 0.0


def test_sphere_remains_centered_for_any_selected_surface() -> None:
    """A sphere records its support surface without acquiring an offset."""
    model = _model(SOLID_SPHERE, SOLID_SURFACE_YZ)
    assert model.grid_min == pytest.approx((-10.0, -10.0, -10.0), abs=0.02)
    assert model.grid_max == pytest.approx((10.0, 10.0, 10.0), abs=0.02)
    assert model.stats.solid_volume == pytest.approx(4000.0 * math.pi / 3.0)


def test_box_uses_the_picked_face_origin_and_local_normal() -> None:
    """A mesh-face support must orient the box and place its base on the face."""
    spec = SolidPrimitiveSpec(
        "solid:test:1", SOLID_BOX, "Test Solid", SOLID_SURFACE_SELECTED,
        length=20, width=12, height=6, support_origin=(10.0, 20.0, 30.0),
        support_normal=(1.0, 0.0, 0.0), support_x_axis=(0.0, 1.0, 0.0),
        support_selected=True,
    )
    result = build_solid_primitive_model(spec)
    assert result.is_success, result.error
    assert result.value.grid_min == pytest.approx((10.0, 10.0, 24.0))
    assert result.value.grid_max == pytest.approx((16.0, 30.0, 36.0))


@pytest.mark.parametrize(
    ("kind", "height", "radius", "expected_min", "expected_max"),
    (
        (SOLID_CYLINDER, 8.0, 2.0, 5.0, 13.0),
        (SOLID_SPHERE, 8.0, 2.0, 5.0, 9.0),
    ),
)
def test_round_solids_touch_the_selected_surface_without_intersection(
    kind: str, height: float, radius: float, expected_min: float, expected_max: float,
) -> None:
    """Cylinder bases and sphere tangent points must start at the support plane."""
    spec = SolidPrimitiveSpec(
        "solid:test:1", kind, "Test Solid", SOLID_SURFACE_SELECTED,
        height=height, radius=radius, support_origin=(5.0, 0.0, 0.0),
        support_normal=(1.0, 0.0, 0.0), support_x_axis=(0.0, 1.0, 0.0), support_selected=True,
    )
    result = build_solid_primitive_model(spec)
    assert result.is_success, result.error
    assert result.value.grid_min[0] == pytest.approx(expected_min, abs=0.02)
    assert result.value.grid_max[0] == pytest.approx(expected_max, abs=0.02)


def test_removed_one_sided_placement_path_does_not_return() -> None:
    """Solid state must contain only the selected surface, never legacy Z placement."""
    names = {field.name for field in fields(SolidPrimitiveSpec)}
    model = _model(SOLID_BOX, SOLID_SURFACE_XY)
    assert "surface" in names and "z_mode" not in names
    assert "surface" in model.profile and "z_placement" not in model.profile


def _model(kind: str, surface: str, **dimensions):
    spec = SolidPrimitiveSpec("solid:test:1", kind, "Test Solid", surface, **dimensions)
    result = build_solid_primitive_model(spec)
    assert result.is_success, result.error
    return result.value
