"""Regression tests for reversible manual Texture previews."""

import numpy as np
import pyvista as pv
import vtk

from services.texture import apply_displacement
from services.texture.surface_style_catalog import TEXTURE_OPERATION_RELIEF
from ui_components.main_window_geometry_project_mixin import MainWindowGeometryProjectMixin
from ui_components.render_section_mixin import RenderSectionMixin


class _Control:
    def __init__(self, value: int):
        self._value = value

    def value(self) -> int:
        return self._value

    def currentIndex(self) -> int:
        return self._value

    def isChecked(self) -> bool:
        return bool(self._value)


class _SelectionController:
    def __init__(self):
        self.selected_face_indices = {0}
        self.selection_visible = True

    def update_selection_visual(self) -> None:
        """Provide the UI callback used by preview rendering."""
        self.selection_visible = True

    def remove_selection_visual(self) -> None:
        """Track the preview-only removal of the selection shell."""
        self.selection_visible = False


class _TexturePreviewHost(MainWindowGeometryProjectMixin):
    def __init__(self):
        self.current_mode = "Texture Studio"
        self.texture_operation = TEXTURE_OPERATION_RELIEF
        self.current_mesh = pv.Cube().triangulate()
        self.texture_preview_source_mesh = None
        self._texture_preview_rendering = False
        self.selection_controller = _SelectionController()
        self.custom_img_path = None
        self.inputs = self._inputs()

    def _inputs(self) -> dict:
        return {"Texture Studio_effect": _Control(0), "Texture Studio_projection": _Control(0), "Texture Studio_feature_size": _Control(3), "Texture Studio_depth": _Control(1)}

    def apply_render_settings(self, reset_camera: bool) -> None:
        """Avoid viewport work while exercising preview mesh replacement."""

    plotter = type("Plotter", (), {"render": lambda self: None})()


def test_manual_preview_rebuilds_from_the_unchanged_source_mesh() -> None:
    """Repeated Preview actions must not compound displacement."""
    host = _TexturePreviewHost()
    original = host.current_mesh.points.copy()

    host.preview_texture_operation()
    first_preview = host.current_mesh.points.copy()
    host.preview_texture_operation()

    assert host.texture_preview_source_mesh is not None
    assert (host.texture_preview_source_mesh.points == original).all()
    assert (host.current_mesh.points == first_preview).all()


def test_effect_signal_starts_preview_immediately() -> None:
    """The gallery index payload must be accepted by the direct preview slot."""
    host = _TexturePreviewHost()

    host.preview_texture_operation(1)

    assert host.texture_preview_source_mesh is not None
    assert not host.selection_controller.selection_visible


def test_preview_auto_tessellates_a_coarse_selected_face() -> None:
    """A visible preview must not depend on pressing Generate Mesh first."""
    host = _TexturePreviewHost()
    source_faces = host.current_mesh.n_cells

    host.preview_texture_operation()

    assert host.current_mesh.n_cells > source_faces
    assert not np.allclose(host.current_mesh.bounds, host.texture_preview_source_mesh.bounds)


def test_restore_discards_the_manual_preview() -> None:
    """Leaving the operation must discard transient Preview geometry."""
    host = _TexturePreviewHost()
    original = host.current_mesh.points.copy()
    host.preview_texture_operation()

    host._restore_texture_preview_mesh()

    assert host.texture_preview_source_mesh is None
    assert (host.current_mesh.points == original).all()
    assert host.selection_controller.selection_visible


def test_preview_hides_selection_shell_that_obscures_surface_detail() -> None:
    """Preview must expose displaced geometry instead of covering it in purple."""
    host = _TexturePreviewHost()

    host.preview_texture_operation()

    assert not host.selection_controller.selection_visible


def test_medium_preview_uses_background_route() -> None:
    """The old medium-mesh synchronous preview route must not return."""
    host = _TexturePreviewHost()
    host.current_mesh = pv.Sphere(theta_resolution=34, phi_resolution=34).triangulate()
    host.selection_controller.selected_face_indices = set(range(host.current_mesh.n_cells))
    started = []
    host._start_async_texture_preview = lambda faces: started.append(faces)
    host._build_texture_preview_mesh = lambda _faces: (_ for _ in ()).throw(AssertionError("sync route"))

    host._preview_texture_displacement()

    assert started == [host.selection_controller.selected_face_indices]


def test_medium_preview_uses_gpu_proxy_task_when_opengl_actor_exists() -> None:
    """A renderable medium mesh must not return to CPU displacement preview."""
    host = _TexturePreviewHost()
    host.current_mesh = pv.Sphere(theta_resolution=34, phi_resolution=34).triangulate()
    host.selection_controller.selected_face_indices = set(range(host.current_mesh.n_cells))
    host.current_mesh_actor = vtk.vtkActor()
    host._background_tasks = {}
    started = []
    host._start_background_task = lambda *args: started.append(args[0])
    host._start_async_texture_preview = lambda _faces: (_ for _ in ()).throw(AssertionError("CPU route"))

    host._preview_texture_displacement()

    assert started == ["texture-gpu-preview"]


def test_displacement_keeps_selected_patch_boundary_fixed() -> None:
    """A local texture must not deform faces outside the selected patch."""
    mesh = pv.Plane(i_resolution=4, j_resolution=4).triangulate()
    selected = _left_half_cells(mesh)
    unselected_points = _cell_point_ids(mesh, set(range(mesh.n_cells)) - selected)
    original = mesh.points.copy()

    displaced = apply_displacement(mesh, selected, texture_type="stripes", strength=0.4, direction="Raised")

    np.testing.assert_allclose(displaced.points[unselected_points], original[unselected_points])
    assert not np.allclose(displaced.points, original)


def _left_half_cells(mesh) -> set[int]:
    """Return a connected half-plane selection with interior vertices."""
    centers = np.asarray(mesh.cell_centers().points)
    return set(np.where(centers[:, 0] <= 0.0)[0].tolist())


def _cell_point_ids(mesh, cell_ids: set[int]) -> np.ndarray:
    """Return point ids referenced by the requested triangular cells."""
    triangles = np.asarray(mesh.faces).reshape(-1, 4)[:, 1:]
    return np.unique(triangles[sorted(cell_ids)])


def test_preview_render_sync_preserves_selected_faces() -> None:
    """The display refresh must not clear the faces that triggered the preview."""
    source = open("ui_components/render_camera_scene_mixin.py", encoding="utf-8").read()

    assert "preserve_selection=bool(getattr(self, \"_texture_preview_rendering\", False))" in source


def test_displacement_ignores_stale_face_ids() -> None:
    """The service boundary must reject negative and out-of-range face ids."""
    mesh = pv.Cube().triangulate()

    displaced = apply_displacement(mesh, {-1, mesh.n_cells})

    assert (displaced.points == mesh.points).all()


def test_texture_workspaces_render_the_editable_source_mesh() -> None:
    """Texture pickers and rendering must share the same cell-id space."""
    source = pv.Cube().triangulate()
    host = type("Host", (RenderSectionMixin,), {})()
    host.current_mesh = source
    host.current_mode = "Texture Studio"
    assert host._mesh_for_display() is source
