"""Instancing inherits the normal model material without a second style path."""

from types import SimpleNamespace

import pytest
import vtk

from services.periodic_display_geometry import build_periodic_display
from services.periodic_display_policy import periodic_render_allowed
from services.periodic_surface_error import chunk_polydata
from services.streamed_generation_settings import set_streamed_generation_enabled, streamed_generation_enabled
from services.uniform_grid_axis import UniformGridAxis
from ui_components.periodic_display_renderer import create_periodic_actors
from ui_components.render_camera_scene_mixin import RenderCameraSceneMixin
from ui_components.render_mesh_factory import create_render_mesh


PROPERTY_FIELDS = (
    "Color", "AmbientColor", "DiffuseColor", "SpecularColor", "Ambient", "Diffuse",
    "Specular", "SpecularPower", "Interpolation", "Opacity", "Lighting",
    "BackfaceCulling", "FrontfaceCulling", "Metallic", "Roughness", "BaseIOR",
    "CoatStrength", "CoatRoughness", "CoatIOR", "EdgeVisibility", "EdgeColor",
    "EdgeOpacity", "LineWidth", "RenderPointsAsSpheres", "RenderLinesAsTubes",
)


@pytest.mark.parametrize("style", ["flat", "pbr"])
def test_periodic_and_normal_actor_properties_match(style):
    axis = UniformGridAxis(4., 40)
    values = dict(length=4., width=4., height=4., cell=2., mesh=.1,
                  boundary="Cuboid", tpms="Gyroid", lattice_family="tpms", density=30.)
    display = build_periodic_display("Normal", values, SimpleNamespace(x_mm=axis, y_mm=axis, z_mm=axis), .47)
    host = RenderCameraSceneMixin()
    host.current_lighting = 125
    host.material_opacity = 63
    host.designer_render_enabled = style == "pbr"

    def configure(actor):
        host._style_main_mesh_actor(actor)
        backface = vtk.vtkProperty()
        backface.SetColor(.12, .23, .34)
        backface.SetOpacity(.41)
        actor.SetBackfaceProperty(backface)

    normal = create_render_mesh(chunk_polydata(display.sources[0]), "#7299B2")
    configure(normal.actor)
    instances = create_periodic_actors(display, "#7299B2", configure)
    for actor in instances:
        for field in PROPERTY_FIELDS:
            getter = "Get" + field
            assert getattr(actor.GetProperty(), getter)() == pytest.approx(getattr(normal.actor.GetProperty(), getter)(), abs=1e-14, rel=0), field
            assert getattr(actor.GetBackfaceProperty(), getter)() == pytest.approx(getattr(normal.actor.GetBackfaceProperty(), getter)(), abs=1e-14, rel=0), field
        assert actor.GetProperty() is not normal.actor.GetProperty()
        assert actor.GetBackfaceProperty() is not normal.actor.GetBackfaceProperty()
        # Both paths use the factory's flat-shading source policy, not a
        # glyph-only analytic normal array that changes the perceived color.
        source = actor.GetMapper().GetSource(0)
        assert bool(source.GetPointData().GetNormals()) == bool(normal.dataset.GetPointData().GetNormals())


def test_core_material_overlay_uses_normal_scene():
    previous = streamed_generation_enabled()
    try:
        set_streamed_generation_enabled(True)
        host = SimpleNamespace(_physical_core_material_overlay_active=lambda: True)
        assert not periodic_render_allowed(host)
    finally:
        set_streamed_generation_enabled(previous)


def test_render_presets_target_every_glyph_and_restore_source_normals():
    from ui_components.main_render_settings_window import MainRenderSettingsWindow
    from ui_components.render_surface_normals import prepare_render_normals, restore_render_normals

    sphere = vtk.vtkSphereSource()
    sphere.Update()
    actors = []
    for _ in range(2):
        mapper = vtk.vtkGlyph3DMapper()
        points = vtk.vtkPolyData()
        mapper.SetInputData(points)
        mapper.SetSourceConnection(sphere.GetOutputPort())
        actor = vtk.vtkActor()
        actor.SetMapper(mapper)
        actors.append(actor)
    owner = SimpleNamespace(current_mesh_actor=actors[0], current_region_mesh_actors=actors,
                            current_mesh=SimpleNamespace(bounds=(0, 4, 0, 4, 0, 4)))
    targets = MainRenderSettingsWindow._actor_mesh_targets(SimpleNamespace(_owner=owner))
    assert [target.actor for target in targets] == actors
    bindings = {}
    prepare_render_normals(targets, bindings)
    assert len(bindings) == 2
    for actor in actors:
        assert actor.GetMapper().GetInput().GetNumberOfPoints() == 0
        assert actor.GetMapper().GetInputConnection(1, 0) != sphere.GetOutputPort()
    restore_render_normals(bindings)
    assert all(actor.GetMapper().GetInputConnection(1, 0) == sphere.GetOutputPort() for actor in actors)


def test_preview_verification_stage_is_neutral_and_after_meshing():
    from services.generation_progress_constants import GENERATION_PREVIEW_VERIFICATION_STAGE
    from services.generation_progress_parser import generation_stage_percent

    assert GENERATION_PREVIEW_VERIFICATION_STAGE == "verifying preview"
    percentages = [generation_stage_percent(stage) for stage in (
        "stream mesh brick 10/10", "stream finalization",
        GENERATION_PREVIEW_VERIFICATION_STAGE, "surface mesh finalization", "ready for viewport",
    )]
    assert percentages == [90, 92, 93, 94, 96]


@pytest.mark.parametrize("designer", [False, True])
def test_normal_and_instanced_scenes_use_identical_lights(designer):
    from unittest.mock import Mock

    host = RenderCameraSceneMixin()
    host.plotter = SimpleNamespace(renderer=vtk.vtkRenderer())
    host._clear_render_scene = Mock()
    host.designer_render_enabled = designer
    host._configure_preview_lights = Mock(side_effect=lambda: host.plotter.renderer.AddLight(vtk.vtkLight()))
    host._prepare_surface_scene()
    expected = host.plotter.renderer.GetLights().GetNumberOfItems()
    host._configure_preview_lights.reset_mock()
    host._prepare_chunked_scene()
    assert host.plotter.renderer.GetLights().GetNumberOfItems() == expected == int(designer)
    assert host.plotter.renderer.GetAutomaticLightCreation()
    assert host._configure_preview_lights.call_count == int(designer)


def test_material_controls_update_all_instance_actors():
    from unittest.mock import Mock
    from ui_components.render_export_mixin import RenderExportMixin

    host = RenderExportMixin()
    host.current_mesh = object()
    host.current_mesh_actor = vtk.vtkActor()
    host.current_region_mesh_actors = [host.current_mesh_actor, vtk.vtkActor()]
    host.current_vedo_mesh = None
    host.roughness_slider = SimpleNamespace(value=lambda: 43)
    host.metallic_slider = SimpleNamespace(value=lambda: 17)
    host._current_material_render_color = lambda: "#336699"
    host._sync_material_color_controls = Mock()
    host._render_export_scalar_overlay_enabled = lambda: False
    host._region_colored_render_active = lambda: False
    host.plotter = SimpleNamespace(render=Mock())
    host._fast_update_color()
    for actor in host.current_region_mesh_actors:
        prop = actor.GetProperty()
        assert prop.GetColor() == pytest.approx((.2, .4, .6))
        assert prop.GetInterpolation() == vtk.VTK_PBR
        assert prop.GetRoughness() == pytest.approx(.43)
        assert prop.GetMetallic() == pytest.approx(.17)
