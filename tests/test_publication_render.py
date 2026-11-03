"""Render lighting and temporary normals preserve scientific mesh data."""

from types import SimpleNamespace

import numpy as np
import vtk
from vtk.util.numpy_support import vtk_to_numpy

from services.render_preset_constants import (
    RENDER_CONTROL_SLIDER_ATTRIBUTES,
    RENDER_CONTROL_SLIDER_DEFAULTS,
)
from ui_components.compare_render_controls_mixin import CompareRenderControlsMixin
from ui_components.render_surface_normals import prepare_render_normals, restore_render_normals


def test_normals_preserve_source_and_restore_original_pipeline():
    source = vtk.vtkSphereSource()
    source.Update()
    data = source.GetOutput()
    points = vtk_to_numpy(data.GetPoints().GetData()).copy()
    mapper = vtk.vtkPolyDataMapper()
    mapper.SetInputConnection(source.GetOutputPort())
    actor = vtk.vtkActor()
    actor.SetMapper(mapper)
    bindings = {}
    meshes = [SimpleNamespace(actor=actor)]
    prepare_render_normals(meshes, bindings)
    prepared = mapper.GetInputConnection(0, 0)
    prepare_render_normals(meshes, bindings)
    assert mapper.GetInputConnection(0, 0) == prepared
    np.testing.assert_array_equal(vtk_to_numpy(data.GetPoints().GetData()), points)
    assert data.GetNumberOfPoints() == len(points)
    restore_render_normals(bindings)
    assert mapper.GetInputConnection(0, 0) == source.GetOutputPort()
    assert not bindings


def test_render_lights_are_directional_camera_lights_and_material_is_bounded():
    probe = CompareRenderControlsMixin()
    for name, attribute in RENDER_CONTROL_SLIDER_ATTRIBUTES.items():
        setattr(probe, attribute, SimpleNamespace(value=lambda n=name: RENDER_CONTROL_SLIDER_DEFAULTS[n]))
    renderer = vtk.vtkRenderer()
    probe._plotter = SimpleNamespace(renderer=renderer)
    probe._add_lights()
    lights = renderer.GetLights()
    assert lights.GetNumberOfItems() == 3
    for index in range(3):
        light = lights.GetItemAsObject(index)
        assert light.LightTypeIsCameraLight()
        assert not light.GetPositional()
        assert 0 < light.GetIntensity() <= 1
    actor = vtk.vtkActor()
    probe._vedo_mesh = SimpleNamespace(actor=actor)
    probe._owner = SimpleNamespace(gradient_enabled=True)
    actor.GetProperty().SetColor(0.2, 0.4, 0.6)
    probe._apply_material()
    prop = actor.GetProperty()
    np.testing.assert_allclose(prop.GetColor(), (0.2, 0.4, 0.6))
    assert prop.GetAmbient() < 0.2
    assert prop.GetDiffuse() + prop.GetSpecular() <= 1
    assert prop.GetInterpolation() == vtk.VTK_PHONG
