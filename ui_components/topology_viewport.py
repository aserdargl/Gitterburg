"""Isolated topology preview sharing the existing main renderer."""
from vtkmodules.vtkRenderingCore import vtkCamera, vtkLight
from PySide6.QtGui import QColor

from constants import C_TEXT_BLUE, MODEL_COLOR
from services.topology_models import TOPOLOGY_MODE


class TopologyViewport:
    """Preserve the generated workspace and camera while showing imported solids."""

    def __init__(self, app):
        self.app = app
        self.mesh = None
        self.actor = None
        self._saved_props = None
        self._camera = None
        self._hint_visible = False
        self._hint_text = ""
        self._lights = []
        self._automatic_lights = True
        self.selection = None
        self.on_leave = None

    def enter(self):
        """Save scene references once, then present the independent topology scene."""
        self.app._ensure_render_viewport()
        if self._saved_props is None:
            renderer = self.app.plotter.renderer
            self._saved_props = list(renderer.GetViewProps())
            self._lights = list(renderer.GetLights())
            self._automatic_lights = renderer.GetAutomaticLightCreation()
            self._camera = vtkCamera()
            self._camera.DeepCopy(renderer.GetActiveCamera())
            self._hint_visible = self.app.preview_hint.isVisible()
            self._hint_text = self.app.preview_hint.text()
            renderer.RemoveAllViewProps()
            renderer.RemoveAllLights()
            light = vtkLight()
            light.SetLightTypeToCameraLight()
            light.SetPosition(1.0, -0.5, 2.0)
            light.SetFocalPoint(0.0, 0.0, 0.0)
            light.SetIntensity(1.0)
            renderer.AddLight(light)
        self.show(self.mesh, reset_camera=True)

    def leave(self):
        """Restore original actors, including axes and scalar bars, exactly."""
        if self.on_leave is not None:
            self.on_leave()
        if self.selection is not None:
            self.selection.stop()
        if self._saved_props is None:
            return
        renderer = self.app.plotter.renderer
        renderer.RemoveAllViewProps()
        for actor in self._saved_props:
            renderer.AddViewProp(actor)
        renderer.RemoveAllLights()
        for light in self._lights:
            renderer.AddLight(light)
        renderer.SetAutomaticLightCreation(self._automatic_lights)
        renderer.GetActiveCamera().DeepCopy(self._camera)
        self._saved_props = None
        self.actor = None
        self.app.preview_hint.setVisible(self._hint_visible)
        self.app.preview_hint.setText(self._hint_text)
        self.app.plotter.render()

    def show(self, mesh=None, reset_camera=False):
        """Display density or solid output only when Topology owns the viewport."""
        if mesh is not None:
            self.mesh = mesh
        if self.app.current_mode != TOPOLOGY_MODE or self._saved_props is None:
            return
        from ui_components.render_mesh_factory import create_render_mesh

        renderer = self.app.plotter.renderer
        if self.actor is not None:
            renderer.RemoveViewProp(self.actor.actor)
            self.actor = None
        self.app.preview_hint.setVisible(self.mesh is None)
        if self.mesh is None:
            self.app.preview_hint.setText("Import a closed solid or use the current model.")
        else:
            self.actor = create_render_mesh(self.mesh, MODEL_COLOR)
            self.actor.compute_normals()
            self.app._style_main_mesh_actor(self.actor.actor, base_opacity=1.0)
            # This isolated scene has a camera light rather than the material
            # editor's environment, so use its standard surface shading.
            self.actor.properties.SetInterpolationToFlat()
            self.actor.properties.LightingOn()
            if "TopologyMeshPreview" in self.mesh.field_data:
                self.actor.properties.EdgeVisibilityOn()
                self.actor.properties.SetEdgeColor(*QColor(C_TEXT_BLUE).getRgbF()[:3])
                self.actor.properties.SetLineWidth(1.0)
            if "Density" in self.mesh.cell_data:
                self.actor.cmap("viridis", "Density", on="cells", vmin=0, vmax=1)
            renderer.AddViewProp(self.actor.actor)
            if reset_camera:
                renderer.ResetCamera()
            renderer.ResetCameraClippingRange()
        if self.selection is not None:
            self.selection.refresh()
        self.app.plotter.render()
