"""Texture Studio selection and mesh-history commands."""

from __future__ import annotations

from pathlib import Path

from services.file_dialog_history import get_open_file_name
from services.import_geometry_constants import IMPORT_GEOMETRY_FILTER
from services.responsiveness_constants import TEXTURE_IMPORT_STATUS, TEXTURE_IMPORT_TASK_ID


class TextureSelectionMixin:
    def _selected_texture_type(self) -> str:
        """Return the selected Relief or Roughness displacement type."""
        from services.texture.surface_style_catalog import (
            TEXTURE_OPERATION_RELIEF,
            TEXTURE_RELIEF_TYPES,
            TEXTURE_ROUGHNESS_TYPES,
        )
        effect = self.inputs.get("Texture Studio_effect")
        if effect is not None and hasattr(effect, "selected_type"):
            return effect.selected_type()
        index = effect.currentIndex() if effect else 0
        types = TEXTURE_RELIEF_TYPES if self._selected_texture_operation() == TEXTURE_OPERATION_RELIEF else TEXTURE_ROUGHNESS_TYPES
        return types[index] if 0 <= index < len(types) else types[0]

    def _selected_texture_operation(self) -> str:
        """Return the active purpose-first Texture operation."""
        from services.texture.surface_style_catalog import TEXTURE_OPERATION_RELIEF

        return str(getattr(self, "texture_operation", TEXTURE_OPERATION_RELIEF))

    def _texture_displacement_parameters(self) -> tuple[float, float]:
        """Return the active Texture Studio displacement settings."""
        strength = self.inputs.get("Texture Studio_depth")
        scale = self.inputs.get("Texture Studio_feature_size")
        depth_mm = strength.value() if strength else 0.2
        feature_scale = scale.value() if scale else 3.0
        return depth_mm, feature_scale

    """Own Texture Studio selection, import, and undo/redo commands."""

    def set_selection_mode(self, mode: str) -> None:
        controller = getattr(self, "selection_controller", None)
        if controller is not None:
            controller.selection_mode = mode

    def on_brush_radius_changed(self, value: int) -> None:
        controller = getattr(self, "selection_controller", None)
        if controller is not None:
            controller.brush_radius = value

    def on_feature_angle_changed(self, value: int) -> None:
        """Set the sharp-edge threshold used by Feature selection."""
        controller = getattr(self, "selection_controller", None)
        if controller is not None:
            controller.feature_angle_degrees = value

    def select_all_faces(self) -> None:
        controller = getattr(self, "selection_controller", None)
        if controller is not None:
            controller.select_all()

    def clear_faces(self) -> None:
        controller = getattr(self, "selection_controller", None)
        if controller is not None:
            controller.clear_selection()

    def clear_active_workspace(self) -> None:
        """Route the global Clear action to the active workspace owner."""
        from services.texture.surface_style_catalog import TEXTURE_WORKSPACE_MODES

        if self.current_mode in TEXTURE_WORKSPACE_MODES:
            self.clear_faces()
            return
        self.clear_imported_geometry()

    def import_texture_stl(self) -> None:
        """Import an STL mesh as the active Texture Studio surface."""
        filename = get_open_file_name(self, "Import STL", "", IMPORT_GEOMETRY_FILTER)
        if not filename:
            return
        self._load_texture_stl(filename)

    def _load_texture_stl(self, filename: str) -> None:
        """Read a Texture mesh outside the UI thread."""
        self._start_background_task(
            TEXTURE_IMPORT_TASK_ID,
            TEXTURE_IMPORT_STATUS,
            lambda: self._read_texture_geometry(filename),
            self._commit_texture_geometry,
            self._handle_texture_import_failed,
        )

    @staticmethod
    def _read_texture_geometry(filename: str):
        """Read and clean one Texture mesh in a worker."""
        from services.import_geometry import load_imported_geometry

        return load_imported_geometry(filename)

    def _commit_texture_geometry(self, geometry) -> None:
        """Publish a worker-loaded Texture mesh from the UI thread."""
        self.current_mesh = geometry.mesh
        self._reset_texture_history()
        self.texture_preview_source_mesh = None
        self._texture_apply_selected_faces = set()
        self._clear_texture_preview_cache()
        self.current_model = None
        self.current_solid_mesh = None
        self.apply_render_settings(reset_camera=True)
        self._bind_imported_texture_selection()
        self.status.setText(f"STL imported: {Path(geometry.path).name}")
        self._update_texture_history_controls()

    def _bind_imported_texture_selection(self) -> None:
        """Bind the selection controller to a newly imported mesh."""
        controller = getattr(self, "selection_controller", None)
        if controller is not None:
            controller.bind_viewport(self.plotter, getattr(self, "preview_interactor", None))
            controller.set_mesh(self.current_mesh)
            controller.set_pick_actor(self.current_mesh_actor)

    def _handle_texture_import_failed(self, reason: str) -> None:
        """Report a Texture import worker failure."""
        self._report_error("STL import failed: {reason}", "Import Error", "STL file could not be imported.", reason)

    def undo_texture_geometry(self) -> None:
        """Restore the mesh before the last committed Texture operation."""
        self._restore_texture_history_state(self.texture_history.undo, "Geometry undone.")

    def redo_texture_geometry(self) -> None:
        """Restore the next committed Texture operation."""
        self._restore_texture_history_state(self.texture_history.redo, "Geometry redone.")

    def _restore_texture_history_state(self, operation, status: str) -> None:
        self._restore_texture_preview_mesh()
        controller = getattr(self, "selection_controller", None)
        if controller is None or self.current_mesh is None:
            return
        result = operation(self.current_mesh, controller.selected_face_indices)
        if not result.is_success:
            self.status.setText(f"Texture history unavailable: {result.error}")
            return
        state = result.value
        if state is None:
            return
        self._apply_texture_history_state(state, controller, status)

    def _apply_texture_history_state(self, state, controller, status: str) -> None:
        """Publish a restored disk-backed geometry state."""
        self.current_mesh = state.mesh
        self._clear_texture_preview_cache()
        self.apply_render_settings(reset_camera=False)
        controller.set_mesh(self.current_mesh)
        controller.selected_face_indices = set(state.selected_face_indices)
        controller.update_selection_visual()
        self.status.setText(status)
        self._update_texture_history_controls()

    def _record_texture_history(self, mesh, selected_indices: set[int]) -> None:
        result = self.texture_history.record(mesh, selected_indices)
        if not result.is_success:
            self.status.setText(f"Texture history unavailable: {result.error}")
        self._update_texture_history_controls()

    def _reset_texture_history(self) -> None:
        """Remove every persisted state for the active Texture mesh."""
        result = self.texture_history.reset()
        if not result.is_success:
            self.status.setText(f"Texture history cleanup failed: {result.error}")
        self._update_texture_history_controls()

    def _update_texture_history_controls(self) -> None:
        for key, enabled in (
            ("Texture Studio_undo_btn", self.texture_history.can_undo()),
            ("Texture Studio_redo_btn", self.texture_history.can_redo()),
        ):
            button = self.inputs.get(key)
            if button is not None:
                button.setEnabled(enabled)

    def on_selection_changed(self, count: int) -> None:
        label = f"Selected Faces: {count}"
        if self.current_language == "TR":
            label = f"Seçili Yüzey: {count}"
        self.status.setText(label)
