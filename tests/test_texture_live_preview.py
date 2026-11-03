"""Regression tests for reversible manual Texture previews."""

import numpy as np
import pyvista as pv
import vtk
from vtk.util.numpy_support import vtk_to_numpy

from services.texture import apply_displacement
from services.texture.preview_color_service import TEXTURE_PREVIEW_COLOR_ARRAY
from services.texture.surface_style_catalog import TEXTURE_OPERATION_RELIEF
from ui_components.main_window_geometry_project_mixin import MainWindowGeometryProjectMixin
from ui_components.render_section_mixin import RenderSectionMixin
from ui_components.texture_studio_constants import TEXTURE_LIVE_INPUT_KEY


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
        self.status = type("Status", (), {"setText": lambda owner, text: setattr(owner, "text", text)})()
        self.current_mesh_actor = self._mesh_actor()
        self.plotter = _Plotter()
        self._background_tasks = {}

    def _start_background_task(self, task_id, message, task, on_success, *args):
        """Execute the worker deterministically while preserving its result callback."""
        on_success(task())

    def _inputs(self) -> dict:
        return {
            "Texture Studio_effect": _Control(0),
            "Texture Studio_projection": _Control(0),
            "Texture Studio_feature_size": _Control(3),
            "Texture Studio_depth": _Control(1),
            TEXTURE_LIVE_INPUT_KEY: _Control(1),
        }

    def apply_render_settings(self, reset_camera: bool) -> None:
        """Avoid viewport work while exercising preview mesh replacement."""

    def _mesh_actor(self):
        mapper = vtk.vtkOpenGLPolyDataMapper()
        mapper.SetInputData(self.current_mesh)
        actor = vtk.vtkActor()
        actor.SetMapper(mapper)
        return actor


class _Plotter:
    def __init__(self):
        self.actors = []

    def add(self, actor) -> None:
        self.actors.append(actor)

    def remove(self, actor) -> None:
        self.actors.remove(actor)

    def render(self) -> None:
        """Provide the render callback used by overlay orchestration."""


def test_manual_preview_rebuilds_from_the_unchanged_source_mesh() -> None:
    """Repeated Preview actions must not compound displacement."""
    host = _TexturePreviewHost()
    original = host.current_mesh.points.copy()

    host.preview_texture_operation()
    first_preview_mesh = host._texture_preview_overlay.mapper.GetInput()
    first_preview = vtk_to_numpy(first_preview_mesh.GetPoints().GetData()).copy()
    host.preview_texture_operation()

    assert host.texture_preview_source_mesh is not None
    assert (host.texture_preview_source_mesh.points == original).all()
    assert (host.current_mesh.points == original).all()
    current_mesh = host._texture_preview_overlay.mapper.GetInput()
    current_preview = vtk_to_numpy(current_mesh.GetPoints().GetData())
    np.testing.assert_allclose(current_preview, first_preview)


def test_effect_signal_starts_preview_immediately() -> None:
    """The gallery index payload must be accepted by the direct preview slot."""
    host = _TexturePreviewHost()

    host.preview_texture_operation(1)

    assert host.texture_preview_source_mesh is not None
    assert not host.selection_controller.selection_visible


def test_disabled_live_does_not_preview_parameter_changes() -> None:
    """Live off must leave parameter changes pending for Preview or Apply."""
    host = _TexturePreviewHost()
    host.inputs[TEXTURE_LIVE_INPUT_KEY] = _Control(0)

    host.schedule_texture_preview()

    assert host.texture_preview_source_mesh is None


def test_enabling_live_previews_the_current_texture_settings() -> None:
    """Checking Live must render immediately without another parameter edit."""
    host = _TexturePreviewHost()
    host.inputs[TEXTURE_LIVE_INPUT_KEY] = _Control(0)

    host.set_texture_live_preview_enabled(True)

    assert host.texture_preview_source_mesh is not None


def test_manual_preview_still_works_when_live_is_disabled() -> None:
    """Preview remains an explicit command while automatic updates are off."""
    host = _TexturePreviewHost()
    host.inputs[TEXTURE_LIVE_INPUT_KEY] = _Control(0)

    host.preview_texture_operation()

    assert host.texture_preview_source_mesh is not None


def test_preview_reports_missing_surface_selection() -> None:
    """Visual Preview must explain why no rendered result can be produced."""
    host = _TexturePreviewHost()
    host.selection_controller.selected_face_indices = set()

    host.preview_texture_operation()

    assert host.status.text == "Select surface faces before previewing Texture."


def test_preview_auto_tessellates_a_coarse_selected_face() -> None:
    """A visible preview must not depend on pressing Generate Mesh first."""
    host = _TexturePreviewHost()
    source_faces = host.current_mesh.n_cells

    host.preview_texture_operation()

    preview = host._texture_preview_overlay.mapper.GetInput()
    assert preview.GetNumberOfCells() > source_faces
    assert host.current_mesh.n_cells == source_faces


def test_restore_discards_the_manual_preview() -> None:
    """Leaving the operation must discard transient Preview geometry."""
    host = _TexturePreviewHost()
    original = host.current_mesh.points.copy()
    host.preview_texture_operation()

    host._restore_texture_preview_mesh()

    assert host.texture_preview_source_mesh is None
    assert host._texture_preview_overlay is None
    assert (host.current_mesh.points == original).all()
    assert host.current_mesh_actor.GetVisibility()
    assert host.selection_controller.selection_visible


def test_preview_hides_selection_shell_that_obscures_surface_detail() -> None:
    """Preview must expose displaced geometry instead of covering it in purple."""
    host = _TexturePreviewHost()

    host.preview_texture_operation()

    assert not host.selection_controller.selection_visible


def test_preview_overlay_owns_the_processed_surface_colors() -> None:
    """The temporary actor must carry Texture colors without touching the base actor."""
    host = _TexturePreviewHost()

    host.preview_texture_operation()

    preview_data = host._texture_preview_overlay.mapper.GetInput().GetCellData()
    base_data = host.current_mesh_actor.GetMapper().GetInput().GetCellData()
    assert preview_data.GetArray(TEXTURE_PREVIEW_COLOR_ARRAY) is not None
    assert base_data.GetArray(TEXTURE_PREVIEW_COLOR_ARRAY) is None


def test_clearing_preview_cache_removes_the_overlay() -> None:
    """Apply and reset paths must not leave the temporary actor visible."""
    host = _TexturePreviewHost()
    host.preview_texture_operation()

    host._clear_texture_preview_cache()

    assert host._texture_preview_overlay is None
    assert host.current_mesh_actor.GetVisibility()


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


def test_projection_order_survives_language_changes_and_collects_correct_modes():
    from PySide6.QtWidgets import QApplication, QComboBox
    from ui_components.language_update_helpers import TEXTURE_STUDIO_PROJECTION_ITEMS, _replace_combo_items
    from ui_components.texture_operation_editor import PROJECTION_INDEX

    app = QApplication.instance() or QApplication([])
    host = _TexturePreviewHost()
    combo = QComboBox()
    combo.addItems(TEXTURE_STUDIO_PROJECTION_ITEMS[False])
    host.inputs["Texture Studio_projection"] = combo
    expected = ("3d_procedural", "x", "y", "z", "triplanar", "cubic", "cylindrical", "spherical")
    for index, mode in enumerate(expected):
        combo.setCurrentIndex(PROJECTION_INDEX[mode])
        assert combo.currentIndex() == index
        for is_tr in (True, False):
            _replace_combo_items(combo, TEXTURE_STUDIO_PROJECTION_ITEMS[is_tr])
            assert combo.count() == len(expected)
            assert host._texture_displacement_options()["proj_mode"] == mode
    combo.close()
    app.processEvents()


def test_volume_preview_accepts_relief_and_requires_custom_image():
    host = _TexturePreviewHost()
    assert host._texture_displacement_options()["texture_type"] == "stripes"
    assert host._texture_preview_is_valid()
    host._selected_texture_type = lambda: "custom"
    assert not host._texture_preview_is_valid()
    host.custom_img_path = "height.png"
    assert host._texture_preview_is_valid()
