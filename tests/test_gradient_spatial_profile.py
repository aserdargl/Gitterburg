"""Regression coverage for Advanced Gradient spatial density profiles."""

import numpy as np
import pytest

from services.gradient_density_field import (
    build_gradient_density_field,
    gradient_density_values,
    resolve_gradient_axes,
)
from services.gradient_spatial_profile import validate_spatial_profile
from services.model_generation_context import build_model_generation_context
from services.model_generation_settings import resolve_generation_resolution
from services.model_mesh_parts import materialize_model_mesh
from services.model_service import generate_model
from services.model_service_shape_fields import _boundary_layer_padding
from services.model_slab_pipeline import generate_model_streamed


def test_advanced_profile_overrides_legacy_axes_and_values() -> None:
    """Enabled Advanced settings must ignore every Start-Middle-End value."""
    values = _values()
    axes = resolve_gradient_axes(values, *_grids(), [10.0, 10.0, 10.0], _coordinates)
    field, _ = build_gradient_density_field(values, (1, 1, 3), axes, float)

    assert len(axes) == 1
    assert axes[0].key == "z"
    assert np.allclose(field.reshape(-1), [20.0, 80.0, 40.0])
    assert gradient_density_values(axes) == (20.0, 40.0, 80.0)


def test_disabled_profile_preserves_start_middle_end() -> None:
    """Disabled Advanced settings must leave the legacy interpolation intact."""
    values = {**_values(), "gradient_profile_enabled": False}
    axes = resolve_gradient_axes(values, *_grids(), [10.0, 10.0, 10.0], _coordinates)
    field, _ = build_gradient_density_field(values, (1, 1, 3), axes, float)

    assert axes[0].profile == ()
    assert np.allclose(field.reshape(-1), [10.0, 30.0, 90.0])


def test_profile_validation_rejects_duplicate_positions() -> None:
    """Ambiguous physical locations must be rejected before generation."""
    values = _values()
    values["gradient_profile_points"] = [
        {"position": 0.0, "density": 20.0},
        {"position": 0.0, "density": 80.0},
    ]

    with pytest.raises(ValueError, match="unique"):
        validate_spatial_profile(values)


def test_advanced_profile_matches_full_and_streamed_density() -> None:
    """Full and streamed paths must realize the same measured density."""
    values = _generation_values()
    full = generate_model("Gradient", dict(values))
    context = build_model_generation_context(values, _boundary_layer_padding)
    resolution = resolve_generation_resolution(values, None, None, False)
    streamed = generate_model_streamed(
        "Gradient", dict(values), context, resolution, None, False,
        slab_target_voxels=400,
    )
    materialize_model_mesh(full)
    materialize_model_mesh(streamed)
    assert full.faces.size > 0 and streamed.faces.size > 0
    assert abs(full.stats.relative_density - streamed.stats.relative_density) < 1.0e-9


def test_xyz_control_points_interpolate_in_physical_space() -> None:
    values = {**_values(), "gradient_profile_axis": "xyz", "gradient_profile_points": [
        {"x": 0.0, "y": 0.0, "z": 0.0, "density": 20.0},
        {"x": 10.0, "y": 10.0, "z": 10.0, "density": 80.0},
    ]}
    validate_spatial_profile(values)
    line = np.array([0.0, 5.0, 10.0]).reshape(3, 1, 1)
    axes = resolve_gradient_axes(values, line, line, line, [10.0] * 3, _coordinates)
    field, _ = build_gradient_density_field(values, line.shape, axes, float)

    assert np.allclose(field.reshape(-1), [20.0, 50.0, 80.0])
    assert gradient_density_values(axes) == (20.0, 80.0)


def test_xyz_profile_matches_full_and_streamed_density() -> None:
    values = {**_generation_values(), "gradient_profile_axis": "xyz",
              "gradient_profile_points": [
                  {"x": 0.0, "y": 0.0, "z": 0.0, "density": 25.0},
                  {"x": 6.0, "y": 6.0, "z": 6.0, "density": 70.0},
              ]}
    full = generate_model("Gradient", dict(values))
    context = build_model_generation_context(values, _boundary_layer_padding)
    resolution = resolve_generation_resolution(values, None, None, False)
    streamed = generate_model_streamed(
        "Gradient", dict(values), context, resolution, None, False,
        slab_target_voxels=400,
    )
    materialize_model_mesh(full)
    materialize_model_mesh(streamed)
    assert full.faces.size > 0 and streamed.faces.size > 0
    assert abs(full.stats.relative_density - streamed.stats.relative_density) < 1.0e-9


def _values() -> dict:
    return {
        "length": 10.0, "width": 10.0, "height": 10.0,
        "gradient_mode": "density", "gradient_coord_system": "cartesian",
        "grad_x": False, "grad_y": False, "grad_z": True,
        "z_start": 10.0, "z_middle": 30.0, "z_end": 90.0,
        "gradient_profile_enabled": True, "gradient_profile_axis": "z",
        "gradient_profile_points": [
            {"position": 0.0, "density": 20.0},
            {"position": 5.0, "density": 80.0},
            {"position": 10.0, "density": 40.0},
        ],
    }


def _grids() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    axis = np.asarray([0.0, 5.0, 10.0], dtype=np.float32)
    return np.zeros((1, 1, 3)), np.zeros((1, 1, 3)), axis.reshape(1, 1, 3)


def _generation_values() -> dict:
    return {
        **_values(), "length": 6.0, "width": 6.0, "height": 6.0,
        "mesh": 0.5, "radius": 3.0, "cell": 2.0, "boundary": "Cuboid",
        "tpms": "Gyroid", "lattice_family": "tpms",
        "gradient_profile_points": [
            {"position": 0.0, "density": 25.0},
            {"position": 3.0, "density": 70.0},
            {"position": 6.0, "density": 40.0},
        ],
    }


def _coordinates(_system, x, y, z, _lengths):
    return {"x": ("X", x), "y": ("Y", y), "z": ("Z", z)}
