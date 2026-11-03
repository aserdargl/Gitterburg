"""Shared object-space features for bounded Normal model generation."""

from dataclasses import replace

import numpy as np

from services.import_geometry import build_imported_boundary
from services.model_evaluation_grid import build_evaluation_grid
from services.model_mesh_extractor import (
    MeshExtractionDependencies, MeshExtractionInput,
    _base_signed_field, _apply_boundary_layers, _apply_sandwich,
)
from services.model_service_fields import _object_boundary_field
from services.model_service_shape_fields import (
    _apply_twist, _apply_twist_to_vertices, _boundary_layers_signed_field,
    _outward_sandwich_signed_field, _wall_layer_meshes_from_signed_field,
)
from services.negative_geometry_constants import NEGATIVE_GEOMETRY_KEY
from services.negative_geometry_field import complement_signed_field


def has_streamed_features(values):
    """Return whether shared CPU feature processing is required."""
    return any(values.get(key) for key in (
        "custom_enabled", "sandwich_enabled", "boundary_layers_enabled",
        "twist_enabled", "twist_after_generated",
    )) or values.get("imported_geometry") is not None


def prepare_partition_grid(grid, context, values):
    """Apply the same global object boundary used by full-grid generation."""
    if values.get("imported_geometry") is None and not context.sandwich_enabled:
        return grid
    coordinates = tuple(real - offset for real, offset in zip(
        (grid.real_x, grid.real_y, grid.real_z), context.object_offset,
    ))
    imported = values.get("imported_geometry")
    if imported is not None:
        mask, boundary, _ = build_imported_boundary(
            imported, *coordinates, np.asarray(context.lengths, dtype=float),
            float(values.get("boundary_padding", 0.0)),
        )
    else:
        boundary = _object_boundary_field(
            *coordinates, context.lengths, context.boundary_type, context.radius_value,
        )
        mask = boundary <= 0
    return replace(grid, mask=mask, boundary_field=boundary)


def feature_signed_field(field, threshold, grid, values, context):
    """Apply boundary layers and sandwich in global object coordinates."""
    evaluation = build_evaluation_grid(values, context, grid, _apply_twist)
    data = MeshExtractionInput(
        values, field, threshold, grid.boundary_field, None,
        evaluation.object_real_x, evaluation.object_real_y, evaluation.object_real_z,
        grid.real_x, grid.real_y, grid.real_z, context.lengths,
        context.boundary_type, context.radius_value, values.get("imported_geometry"),
        context.sandwich_thickness, None,
        (grid.x_grid, grid.y_grid, grid.z_grid),
    )
    dependencies = MeshExtractionDependencies(
        _boundary_layers_signed_field, _outward_sandwich_signed_field,
        _wall_layer_meshes_from_signed_field, _apply_twist_to_vertices,
    )
    signed = _base_signed_field(data)
    signed = _apply_boundary_layers(signed, data, dependencies)
    signed = _apply_sandwich(signed, data, dependencies)
    if values.get(NEGATIVE_GEOMETRY_KEY):
        return complement_signed_field(signed, grid.boundary_field)
    return signed


def transform_partition_vertices(vertices, values, context):
    """Apply post-generation twist after cropping in undeformed coordinates."""
    if not values.get("twist_after_generated"):
        return vertices
    return _apply_twist_to_vertices(
        vertices, context.lengths, values.get("twist_system", "cartesian"),
        values.get("twist_components", {}),
    )
