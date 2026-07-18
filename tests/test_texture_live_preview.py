"""Regression tests for reversible Texture Studio live preview."""

import pyvista as pv

from ui_components.main_window_geometry_project_mixin import MainWindowGeometryProjectMixin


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

    def update_selection_visual(self) -> None:
        """Provide the UI callback used by preview rendering."""


class _TexturePreviewHost(MainWindowGeometryProjectMixin):
    def __init__(self):
        self.current_mode = "Texture Studio"
        self.current_mesh = pv.Cube().triangulate()
        self.texture_preview_source_mesh = None
        self._texture_preview_rendering = False
        self.selection_controller = _SelectionController()
        self.custom_img_path = None
        self.inputs = self._inputs()

    def _inputs(self) -> dict:
        return {"Texture Studio_live_preview": _Control(1), "Texture Studio_pattern": _Control(0), "Texture Studio_projection": _Control(0), "Texture Studio_tiling_scale": _Control(30), "Texture Studio_displacement_depth": _Control(20)}

    def apply_render_settings(self, reset_camera: bool) -> None:
        """Avoid viewport work while exercising preview mesh replacement."""


def test_live_preview_rebuilds_from_the_unchanged_source_mesh() -> None:
    """Live edits must not compound displacement onto a previous preview."""
    host = _TexturePreviewHost()
    original = host.current_mesh.points.copy()

    host._run_texture_live_preview()
    first_preview = host.current_mesh.points.copy()
    host._run_texture_live_preview()

    assert host.texture_preview_source_mesh is not None
    assert (host.texture_preview_source_mesh.points == original).all()
    assert (host.current_mesh.points == first_preview).all()


def test_disabling_live_preview_restores_the_source_mesh() -> None:
    """Turning Live Preview off must discard the transient displacement."""
    host = _TexturePreviewHost()
    original = host.current_mesh.points.copy()
    host._run_texture_live_preview()

    host.set_texture_live_preview(False)

    assert host.texture_preview_source_mesh is None
    assert (host.current_mesh.points == original).all()

