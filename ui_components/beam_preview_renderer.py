"""VTK GPU-instancing helpers for direct beam previews."""

from __future__ import annotations

import numpy as np
import pyvista as pv
import vtk
from vtkmodules.util.numpy_support import numpy_to_vtk

from services.beam_preview_constants import (
    BEAM_PREVIEW_CYLINDER_RESOLUTION,
    BEAM_PREVIEW_CYLINDER_ROTATION_DEGREES,
    BEAM_PREVIEW_DIRECTION_ARRAY,
    BEAM_PREVIEW_SCALE_ARRAY,
    BEAM_PREVIEW_SPHERE_PHI_RESOLUTION,
    BEAM_PREVIEW_SPHERE_THETA_RESOLUTION,
)
from services.beam_preview_geometry import BeamPreviewGeometry


def create_beam_preview_actors(geometry: BeamPreviewGeometry, color: str) -> tuple[vtk.vtkActor, vtk.vtkActor]:
    """Create GPU-instanced beam and node actors for one preview geometry."""
    beam_actor = _beam_actor(geometry)
    node_actor = _node_actor(geometry)
    rgb = pv.Color(color).float_rgb
    for actor in (beam_actor, node_actor):
        actor.GetProperty().SetColor(*rgb)
        _clip_mapper(actor.GetMapper(), geometry.bounds)
    return beam_actor, node_actor


def beam_preview_bounds_mesh(geometry: BeamPreviewGeometry) -> pv.PolyData:
    """Return a point-only mesh exposing stable viewport bounds."""
    xmin, xmax, ymin, ymax, zmin, zmax = geometry.bounds
    points = np.asarray([[xmin, ymin, zmin], [xmax, ymax, zmax]], dtype=np.float32)
    return pv.PolyData(points)


def _beam_actor(geometry: BeamPreviewGeometry) -> vtk.vtkActor:
    data = _point_data(geometry.centers)
    _add_vector_array(data, BEAM_PREVIEW_DIRECTION_ARRAY, geometry.directions)
    radii = _radii(geometry)
    scales = np.column_stack((geometry.lengths, radii, radii))
    _add_vector_array(data, BEAM_PREVIEW_SCALE_ARRAY, scales)
    source = _cylinder_source()
    mapper = _beam_mapper(data, source)
    return _actor(mapper)


def _node_actor(geometry: BeamPreviewGeometry) -> vtk.vtkActor:
    source = vtk.vtkSphereSource()
    source.SetRadius(geometry.radius)
    source.SetPhiResolution(BEAM_PREVIEW_SPHERE_PHI_RESOLUTION)
    source.SetThetaResolution(BEAM_PREVIEW_SPHERE_THETA_RESOLUTION)
    mapper = vtk.vtkGlyph3DMapper()
    mapper.SetInputData(_point_data(geometry.nodes))
    mapper.SetSourceConnection(source.GetOutputPort())
    mapper.ScalingOff()
    return _actor(mapper)


def _point_data(points: np.ndarray) -> vtk.vtkPolyData:
    vtk_points = vtk.vtkPoints()
    vtk_points.SetData(numpy_to_vtk(np.ascontiguousarray(points), deep=True))
    data = vtk.vtkPolyData()
    data.SetPoints(vtk_points)
    return data


def _add_vector_array(data: vtk.vtkPolyData, name: str, values: np.ndarray) -> None:
    array = numpy_to_vtk(np.ascontiguousarray(values, dtype=np.float32), deep=True)
    array.SetName(name)
    data.GetPointData().AddArray(array)


def _cylinder_source() -> vtk.vtkTransformPolyDataFilter:
    source = vtk.vtkCylinderSource()
    source.SetRadius(1.0)
    source.SetHeight(1.0)
    source.SetResolution(BEAM_PREVIEW_CYLINDER_RESOLUTION)
    source.CappingOn()
    transform = vtk.vtkTransform()
    transform.RotateZ(BEAM_PREVIEW_CYLINDER_ROTATION_DEGREES)
    transformed = vtk.vtkTransformPolyDataFilter()
    transformed.SetTransform(transform)
    transformed.SetInputConnection(source.GetOutputPort())
    return transformed


def _beam_mapper(data: vtk.vtkPolyData, source: vtk.vtkAlgorithm) -> vtk.vtkGlyph3DMapper:
    mapper = vtk.vtkGlyph3DMapper()
    mapper.SetInputData(data)
    mapper.SetSourceConnection(source.GetOutputPort())
    mapper.SetOrientationArray(BEAM_PREVIEW_DIRECTION_ARRAY)
    mapper.SetOrientationModeToDirection()
    mapper.SetScaleArray(BEAM_PREVIEW_SCALE_ARRAY)
    mapper.SetScaleModeToScaleByVectorComponents()
    return mapper


def _actor(mapper: vtk.vtkMapper) -> vtk.vtkActor:
    actor = vtk.vtkActor()
    actor.SetMapper(mapper)
    return actor


def _radii(geometry: BeamPreviewGeometry) -> np.ndarray:
    return np.full(len(geometry.lengths), geometry.radius, dtype=np.float32)


def _clip_mapper(mapper: vtk.vtkMapper, bounds: tuple[float, ...]) -> None:
    xmin, xmax, ymin, ymax, zmin, zmax = bounds
    planes = (
        ((xmin, 0.0, 0.0), (1.0, 0.0, 0.0)), ((xmax, 0.0, 0.0), (-1.0, 0.0, 0.0)),
        ((0.0, ymin, 0.0), (0.0, 1.0, 0.0)), ((0.0, ymax, 0.0), (0.0, -1.0, 0.0)),
        ((0.0, 0.0, zmin), (0.0, 0.0, 1.0)), ((0.0, 0.0, zmax), (0.0, 0.0, -1.0)),
    )
    for origin, normal in planes:
        plane = vtk.vtkPlane()
        plane.SetOrigin(*origin)
        plane.SetNormal(*normal)
        mapper.AddClippingPlane(plane)
