from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np

from constants import MODEL_FIELD_BACKEND_RUST
from services.node_sphere_field import union_node_spheres
from services.sandwich_rounding import rounded_sandwich_union, sandwich_footprint
from services.sandwich_rounding_constants import SANDWICH_ROUNDING_KEY

from core.analysis import extract_partitioned_solid_mesh
from core.tpms_surface_mesh import extract_tpms_surface_mesh
from services.fdm_layer_quantizer import quantize_vertices_to_fdm_layers
from services.cad_region_mapping import preserved_geometry_shell_field
from services.model_service_fields import _raise_if_cancelled
from services.model_service_constants import CENTER_GAP_ENABLED_KEY, CENTER_GAP_THRESHOLD_KEY
from services.negative_geometry_constants import NEGATIVE_GEOMETRY_KEY
from services.negative_geometry_field import complement_signed_field
from services.tpms_morphology import (
    TPMS_SHEET,
    is_zero_thickness_tpms_surface,
    morphology_signed_field,
    normalized_tpms_morphology,
    normalized_tpms_solid_phase,
)


BoundaryLayersField = Callable[[np.ndarray, np.ndarray, np.ndarray, list[float], str, Any, dict[str, Any]], np.ndarray | None]
SandwichField = Callable[[np.ndarray, np.ndarray, np.ndarray, list[float], str, Any, float, str, dict], np.ndarray]
WallLayerSplitter = Callable[[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, dict[str, Any], Any], tuple[np.ndarray, dict | None]]
VertexTwister = Callable[[np.ndarray, list[float], str, dict], np.ndarray]
SolidMeshExtractor = Callable[[np.ndarray, np.ndarray, np.ndarray, np.ndarray], tuple[np.ndarray, np.ndarray]]
SurfaceMeshExtractor = Callable[[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray], tuple[np.ndarray, np.ndarray]]


@dataclass(frozen=True)
class MeshExtractionInput:
    """Inputs needed to extract generated mesh geometry."""

    values: dict[str, Any]
    field_values: np.ndarray
    thickness_field: np.ndarray | float
    boundary_field: np.ndarray
    signed_field_override: np.ndarray | None
    object_real_x: np.ndarray
    object_real_y: np.ndarray
    object_real_z: np.ndarray
    real_x: np.ndarray
    real_y: np.ndarray
    real_z: np.ndarray
    lengths: list[float]
    boundary_type: str
    radius_value: Any
    imported_geometry: Any
    sandwich_thickness: float
    cancel_check: Any
    lattice_phase_coordinates: tuple | None = None


@dataclass(frozen=True)
class MeshExtractionDependencies:
    """Dependency functions used during mesh extraction."""

    boundary_layers_signed_field: BoundaryLayersField
    outward_sandwich_signed_field: SandwichField
    wall_layer_meshes_from_signed_field: WallLayerSplitter
    apply_twist_to_vertices: VertexTwister
    extract_solid_mesh: SolidMeshExtractor = extract_partitioned_solid_mesh
    extract_surface_mesh: SurfaceMeshExtractor = extract_tpms_surface_mesh


@dataclass(frozen=True)
class MeshExtractionResult:
    """Generated mesh geometry and intermediate signed field."""

    signed_field: np.ndarray
    vertices: np.ndarray
    faces: np.ndarray
    wall_layer_parts: dict | None


def extract_model_mesh(input_data: MeshExtractionInput, dependencies: MeshExtractionDependencies,
                       *, field_backend=None) -> MeshExtractionResult:
    """Build the signed field and extract vertices/faces."""
    if is_zero_thickness_tpms_surface(input_data.values):
        return _extract_zero_thickness_surface(input_data, dependencies)
    from core.surface_extraction_context import active_surface_extractor, use_surface_extractor

    active = active_surface_extractor()
    if getattr(active, "fusion_tile_generator", None) is not None:
        from services.fusion_tile_generation import extract_native_fusion_tile

        native = extract_native_fusion_tile(active, input_data)
        if native is not None:
            return MeshExtractionResult(*native, wall_layer_parts=None)
    if getattr(active, "porous_tile_generator", None) is not None:
        from services.porous_tile_generation import extract_native_porous_tile

        native = extract_native_porous_tile(active, input_data)
        if native is not None:
            return MeshExtractionResult(*native, wall_layer_parts=None)
    if active is not None and field_backend == MODEL_FIELD_BACKEND_RUST:
        from services.tpms_tile_generation import extract_native_tpms_tile

        native = extract_native_tpms_tile(active, input_data)
        if native is not None:
            return MeshExtractionResult(*native, wall_layer_parts=None)
    signed_field = _base_signed_field(input_data)
    signed_field = _apply_boundary_layers(signed_field, input_data, dependencies)
    _raise_if_cancelled(input_data.cancel_check)
    signed_field = _apply_sandwich(signed_field, input_data, dependencies)
    _raise_if_cancelled(input_data.cancel_check)
    from services.progressive_generation import ProgressiveSurfaceExtractor

    # Layer meshes are intermediate metadata; publish only the combined surface.
    silent = ProgressiveSurfaceExtractor(None, input_data.cancel_check, active.target) if active is not None else None
    with use_surface_extractor(silent):
        signed_field, wall_layer_parts = _apply_wall_layers(signed_field, input_data, dependencies)
    if input_data.values.get(NEGATIVE_GEOMETRY_KEY):
        signed_field = complement_signed_field(signed_field, input_data.boundary_field)
        wall_layer_parts = None
    from services.progressive_generation import progressive_mesh_transform

    with progressive_mesh_transform(lambda points: _progress_vertices(points, input_data, dependencies)):
        vertices, faces = dependencies.extract_solid_mesh(signed_field, input_data.real_x, input_data.real_y, input_data.real_z)
    vertices = _apply_generated_twist(vertices, wall_layer_parts, input_data, dependencies)
    vertices = _apply_fdm_layers(vertices, wall_layer_parts, input_data)
    return MeshExtractionResult(signed_field, vertices, faces, wall_layer_parts)


def _extract_zero_thickness_surface(
    input_data: MeshExtractionInput, dependencies: MeshExtractionDependencies,
) -> MeshExtractionResult:
    surface_field = _surface_source_field(input_data)
    from services.progressive_generation import progressive_mesh_transform

    with progressive_mesh_transform(lambda points: _progress_vertices(points, input_data, dependencies)):
        vertices, faces = dependencies.extract_surface_mesh(
            surface_field, input_data.boundary_field,
            input_data.real_x, input_data.real_y, input_data.real_z,
        )
    vertices = _apply_generated_twist(vertices, None, input_data, dependencies)
    vertices = _apply_fdm_layers(vertices, None, input_data)
    return MeshExtractionResult(surface_field, vertices, faces, None)


def _progress_vertices(vertices, input_data, dependencies):
    vertices = _apply_generated_twist(vertices, None, input_data, dependencies)
    return _apply_fdm_layers(vertices, None, input_data)


def _surface_source_field(input_data: MeshExtractionInput) -> np.ndarray:
    source = input_data.signed_field_override
    if source is None:
        source = input_data.field_values
    return np.asarray(source, dtype=np.float32)


def _base_signed_field(input_data: MeshExtractionInput) -> np.ndarray:
    if input_data.signed_field_override is not None:
        signed = np.asarray(input_data.signed_field_override, dtype=np.float32)
    else:
        signed = morphology_signed_field(
            input_data.field_values,
            input_data.thickness_field,
            normalized_tpms_morphology(input_data.values),
            normalized_tpms_solid_phase(input_data.values),
        )
        if input_data.values.get(CENTER_GAP_ENABLED_KEY) and normalized_tpms_morphology(input_data.values) == TPMS_SHEET:
            absolute = np.abs(input_data.field_values).astype(np.float32, copy=False)
            inner = float(input_data.values.get(CENTER_GAP_THRESHOLD_KEY, 0.0) or 0.0) - absolute
            np.maximum(signed, inner, out=signed)
    if input_data.lattice_phase_coordinates is not None:
        signed = union_node_spheres(signed, input_data.values, input_data.lattice_phase_coordinates)
    np.maximum(signed, input_data.boundary_field, out=signed)
    shell_field = preserved_geometry_shell_field(input_data.values, input_data.boundary_field)
    if shell_field is None:
        return signed
    np.minimum(signed, shell_field, out=signed)
    return signed


def _apply_boundary_layers(
    signed_field: np.ndarray,
    input_data: MeshExtractionInput,
    dependencies: MeshExtractionDependencies,
) -> np.ndarray:
    boundary_layer_field = dependencies.boundary_layers_signed_field(input_data.object_real_x, input_data.object_real_y, input_data.object_real_z, input_data.lengths, _effective_boundary_type(input_data), input_data.radius_value, input_data.values)
    if boundary_layer_field is None:
        return signed_field
    np.minimum(signed_field, boundary_layer_field, out=signed_field)
    return signed_field


def _apply_sandwich(
    signed_field: np.ndarray,
    input_data: MeshExtractionInput,
    dependencies: MeshExtractionDependencies,
) -> np.ndarray:
    if not input_data.values.get("sandwich_enabled"):
        return signed_field
    from services.sandwich_axis import normalized_sandwich_axis, sandwich_axis_index

    coordinates = [input_data.object_real_x, input_data.object_real_y, input_data.object_real_z]
    axis = normalized_sandwich_axis(input_data.values)
    index = sandwich_axis_index(axis)
    coordinates[index] = coordinates[index] + input_data.sandwich_thickness
    sandwich_field = dependencies.outward_sandwich_signed_field(*coordinates, input_data.lengths, _effective_boundary_type(input_data), input_data.radius_value, input_data.sandwich_thickness, axis, input_data.values)
    radius = float(input_data.values.get(SANDWICH_ROUNDING_KEY, 0.0))
    footprint = sandwich_footprint(coordinates, input_data.lengths, _effective_boundary_type(input_data), input_data.radius_value, axis, input_data.values) if radius > 0 else None
    return rounded_sandwich_union(signed_field, sandwich_field, coordinates, radius, footprint)


def _apply_wall_layers(
    signed_field: np.ndarray,
    input_data: MeshExtractionInput,
    dependencies: MeshExtractionDependencies,
) -> tuple[np.ndarray, dict | None]:
    if not input_data.values.get("wall_layers_enabled"):
        return signed_field, None
    return dependencies.wall_layer_meshes_from_signed_field(signed_field, input_data.boundary_field, input_data.real_x, input_data.real_y, input_data.real_z, input_data.values, input_data.cancel_check)


def _apply_generated_twist(
    vertices: np.ndarray,
    wall_layer_parts: dict | None,
    input_data: MeshExtractionInput,
    dependencies: MeshExtractionDependencies,
) -> np.ndarray:
    if not input_data.values.get("twist_after_generated"):
        return vertices
    vertices = dependencies.apply_twist_to_vertices(vertices, input_data.lengths, input_data.values.get("twist_system", "cartesian"), input_data.values.get("twist_components", {}))
    if wall_layer_parts:
        for part in wall_layer_parts.values():
            part["vertices"] = dependencies.apply_twist_to_vertices(part["vertices"], input_data.lengths, input_data.values.get("twist_system", "cartesian"), input_data.values.get("twist_components", {}))
    return vertices


def _apply_fdm_layers(
    vertices: np.ndarray,
    wall_layer_parts: dict | None,
    input_data: MeshExtractionInput,
) -> np.ndarray:
    vertices = quantize_vertices_to_fdm_layers(vertices, input_data.values)
    if wall_layer_parts:
        for part in wall_layer_parts.values():
            part["vertices"] = quantize_vertices_to_fdm_layers(part["vertices"], input_data.values)
    return vertices


def _effective_boundary_type(input_data: MeshExtractionInput) -> str:
    return input_data.boundary_type if input_data.imported_geometry is None else "Cuboid"
