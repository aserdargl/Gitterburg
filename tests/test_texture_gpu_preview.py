"""Regression coverage for VTK GPU texture displacement."""

import pyvista as pv
import vtk

from services.texture.gpu_preview_constants import GPU_TEXTURE_WEIGHT_ARRAY
from services.texture.gpu_preview_service import configure_gpu_texture_actor, prepare_gpu_texture_mesh, supports_gpu_texture_preview, update_gpu_texture_mask
from services.texture.gpu_preview_task import build_gpu_texture_preview_source
from ui_components.texture_gpu_preview_mixin import TextureGpuPreviewMixin


def test_gpu_preview_supports_procedural_relief_but_not_equations() -> None:
    """Only operations represented by the shared vertex shader may use GPU preview."""
    options = {"texture_type": "bricks"}
    assert supports_gpu_texture_preview("relief", options)
    assert supports_gpu_texture_preview("roughness", options)
    assert not supports_gpu_texture_preview("equation", options)
    assert not supports_gpu_texture_preview("relief", {"texture_type": "custom"})


def test_gpu_preview_maps_selection_weights_to_the_actor() -> None:
    """The shader must receive a bounded point mask for partial selections."""
    mesh = pv.Plane(i_resolution=8, j_resolution=8).triangulate()
    selected = set(range(mesh.n_cells // 2))
    prepared = prepare_gpu_texture_mesh(mesh, selected, 3)
    assert prepared.is_success
    assert GPU_TEXTURE_WEIGHT_ARRAY in prepared.value.point_data
    assert 0.0 < prepared.value.point_data[GPU_TEXTURE_WEIGHT_ARRAY].max() <= 1.0


def test_gpu_preview_uses_constant_weight_for_whole_object() -> None:
    """Whole-object previews must bypass the partial-boundary graph path."""
    mesh = pv.Sphere(theta_resolution=16, phi_resolution=16).triangulate()
    prepared = prepare_gpu_texture_mesh(mesh, set(range(mesh.n_cells)), 3)
    assert prepared.is_success
    assert (prepared.value.point_data[GPU_TEXTURE_WEIGHT_ARRAY] == 1.0).all()


def test_gpu_preview_installs_reusable_shader_stages() -> None:
    """Parameter updates must reuse shader replacements instead of stacking them."""
    mesh = pv.Sphere(theta_resolution=16, phi_resolution=16).triangulate()
    prepared = prepare_gpu_texture_mesh(mesh, set(range(mesh.n_cells)), 1)
    actor = _actor_for(prepared.value)
    options = _options()
    first = configure_gpu_texture_actor(actor, options, mesh.bounds)
    second = configure_gpu_texture_actor(actor, {**options, "strength": 0.4}, mesh.bounds)
    assert first.is_success and second.is_success
    assert actor.GetShaderProperty().GetNumberOfShaderReplacements() == 4


def test_gpu_preview_renders_visible_geometry_with_pyvista_actor() -> None:
    """A real PyVista actor must remain visible after its mapper is upgraded."""
    mesh = pv.Sphere(theta_resolution=16, phi_resolution=16).triangulate()
    prepared = prepare_gpu_texture_mesh(mesh, set(range(mesh.n_cells)), 1).value
    plotter = pv.Plotter(off_screen=True, window_size=(160, 160))
    plotter.set_background("black")
    actor = plotter.add_mesh(prepared, color="white")
    actor.GetProperty().SetAmbient(1.0)
    result = configure_gpu_texture_actor(actor, _options(), mesh.bounds)
    plotter.reset_camera()
    image = plotter.screenshot(return_img=True)
    plotter.close()
    assert result.is_success
    assert image.max() > 100


def test_gpu_mask_updates_the_mapper_owned_array() -> None:
    """Live Mask Fade changes must reach the already-rendered VTK actor."""
    mesh = pv.Plane(i_resolution=8, j_resolution=8).triangulate()
    selected = set(range(mesh.n_cells))
    prepared = prepare_gpu_texture_mesh(mesh, selected, 1)
    actor = _actor_for(prepared.value)
    result = update_gpu_texture_mask(actor, prepared.value, selected, 3)
    mapped = actor.GetMapper().GetInput().GetPointData().GetArray(GPU_TEXTURE_WEIGHT_ARRAY)
    assert result.is_success
    assert mapped.GetNumberOfTuples() == mesh.n_points


def test_gpu_preview_refines_a_fully_selected_coarse_object() -> None:
    """Object selection must not leave Texture preview on eight cube vertices."""
    mesh = pv.Cube(x_length=10, y_length=10, z_length=10).triangulate()
    result = build_gpu_texture_preview_source(mesh, set(range(mesh.n_cells)), 20_000, 1.0)
    assert result.is_success
    assert result.value.mesh.n_cells > mesh.n_cells
    assert result.value.mesh.n_cells <= 20_000


def test_gpu_preview_updates_current_actor_before_proxy_finishes() -> None:
    """The first interaction must render before background refinement returns."""
    host = _ImmediatePreviewHost()

    assert host._try_gpu_texture_preview(set(range(host.current_mesh.n_cells)))
    assert host.render_count == 1
    assert host.started_tasks == ["texture-gpu-preview"]
    assert host.current_mesh_actor.GetShaderProperty().GetNumberOfShaderReplacements() == 4


def _actor_for(mesh):
    mapper = vtk.vtkOpenGLPolyDataMapper()
    mapper.SetInputData(mesh)
    actor = vtk.vtkActor()
    actor.SetMapper(mapper)
    return actor


class _ImmediatePreviewHost(TextureGpuPreviewMixin):
    def __init__(self) -> None:
        self.current_mesh = pv.Cube().triangulate()
        self.texture_preview_source_mesh = self.current_mesh.copy(deep=False)
        self.current_mesh_actor = _actor_for(self.current_mesh)
        self._background_tasks = {}
        self.started_tasks = []
        self.render_count = 0
        self.plotter = type("Plotter", (), {"render": lambda owner: setattr(self, "render_count", self.render_count + 1)})()

    def _selected_texture_operation(self) -> str:
        return "relief"

    def _texture_displacement_options(self) -> dict:
        return _options()

    def _texture_input_value(self, _name: str, default: float) -> float:
        return default

    def _start_gpu_preview_task(self, _selected_faces, _key) -> None:
        self.started_tasks.append("texture-gpu-preview")


def _options() -> dict:
    return {
        "texture_type": "bricks", "proj_mode": "triplanar", "direction": "Raised",
        "strength": 0.2, "scale": 3.0, "scale_u": 1.0, "scale_v": 1.0,
        "offset_u": 0.0, "offset_v": 0.0, "rotation_degrees": 0.0,
        "transition_smoothing": 0.5,
    }
