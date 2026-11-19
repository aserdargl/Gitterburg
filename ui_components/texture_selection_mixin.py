"""Texture Studio selection and mesh-history commands."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QMessageBox

from services.file_dialog_history import get_open_file_name
from services.import_geometry_constants import IMPORT_GEOMETRY_FILTER
from services.responsiveness_constants import TEXTURE_IMPORT_STATUS, TEXTURE_IMPORT_TASK_ID
from services.texture.operation_descriptor import TextureOperationDescriptor
from services.result import Result
from services.texture.operation_descriptor_factory import build_baked_operation_descriptor
from services.texture.selection_status import selected_faces_status_text
from ui_components.message_dialogs import show_question_box
from ui_components.texture_operation_editor import restore_texture_operation_controls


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
        from ui_components.texture_coating_controls import pattern_uses_coating

        if getattr(self, "current_mode", None) == "Pattern" and pattern_uses_coating(self):
            return "coating"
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
            controller.set_selection_mode(mode)

    def on_brush_radius_changed(self, value: int) -> None:
        controller = getattr(self, "selection_controller", None)
        if controller is not None:
            controller.brush_radius = value

    def on_surface_angle_changed(self, value: int) -> None:
        """Set the sharp-edge threshold used by Surface selection."""
        controller = getattr(self, "selection_controller", None)
        if controller is not None:
            controller.surface_angle_degrees = value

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
        self._replace_texture_surface(geometry.mesh, native_source=getattr(geometry, "step_native_source", None))
        self.status.setText(f"STL imported: {Path(geometry.path).name}")

    def _replace_texture_surface(self, mesh, *, native_source=None) -> None:
        """Load a fresh surface and reset Texture editing state."""
        self._reset_texture_history()
        self.texture_preview_source_mesh = None
        self._texture_apply_selected_faces = set()
        self._clear_texture_preview_cache()
        self._show_imported_mesh(mesh, reset_camera=True, native_source=native_source)
        self._bind_imported_texture_selection()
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
        self._move_texture_history(self.texture_history.undo, self.texture_operation_tree.undo, "Geometry undone.")

    def redo_texture_geometry(self) -> None:
        """Restore the next committed Texture operation."""
        self._move_texture_history(self.texture_history.redo, self.texture_operation_tree.redo, "Geometry redone.")

    def _move_texture_history(self, operation, tree_move, status: str, on_done=None) -> bool:
        """Queue restoration; snapshot only after preceding history commits."""
        self._restore_texture_preview_mesh()
        if getattr(self, "selection_controller", None) is None or self.current_mesh is None:
            return False
        epoch = getattr(self, "_texture_history_epoch", 0)

        def prepare():
            mesh = self.current_mesh.copy(deep=True)
            selected = set(self.selection_controller.selected_face_indices)
            return lambda: operation(mesh, selected)

        def commit(result):
            if epoch != getattr(self, "_texture_history_epoch", 0):
                return
            if not result.is_success or result.value is None:
                if not result.is_success:
                    self.status.setText(f"Texture history unavailable: {result.error}")
                return
            self._apply_texture_history_state(result.value, self.selection_controller, status)
            tree_move()
            self._update_texture_history_controls()
            if on_done is not None:
                on_done()

        self.submit_background("texture-history", lambda: None, commit,
                               lane="texture-history", latest=False, prepare=prepare,
                               status="Restoring geometry history...")
        return True

    def _restore_texture_history_state(self, operation, status: str) -> bool:
        return self._move_texture_history(operation, lambda: None, status)

    def _apply_texture_history_state(self, state, controller, status: str) -> None:
        """Publish a restored disk-backed geometry state."""
        self.current_mesh = state.mesh
        self._clear_texture_preview_cache()
        self.apply_render_settings(reset_camera=False)
        controller.set_mesh(self.current_mesh)
        controller.selected_face_indices = set(state.selected_face_indices)
        controller.update_selection_visual()
        self.status.setText(status)

    def _record_texture_history(
        self,
        mesh,
        selected_indices: set[int],
        descriptor: TextureOperationDescriptor | None = None,
    ) -> bool:
        snapshot = mesh.copy(deep=True)
        selected = set(selected_indices)
        history = self.texture_history
        node = descriptor or build_baked_operation_descriptor("geometry", "Geometry operation")
        epoch = getattr(self, "_texture_history_epoch", 0)

        def commit(result):
            if epoch != getattr(self, "_texture_history_epoch", 0):
                return
            if not result.is_success:
                self.status.setText(f"Texture history unavailable: {result.error}")
            else:
                self.texture_operation_tree.record(node)
            self._update_texture_history_controls()

        self.submit_background("texture-history", lambda: history.record(snapshot, selected), commit,
                               lane="texture-history", latest=False, status="Saving geometry history...")
        self._update_texture_history_controls()
        return True

    def _reset_texture_history(self) -> None:
        """Invalidate pending restores immediately; serialize filesystem cleanup."""
        self._texture_history_epoch = getattr(self, "_texture_history_epoch", 0) + 1
        history = self.texture_history
        self.texture_operation_tree.reset()

        def commit(result):
            if not result.is_success:
                self.status.setText(f"Texture history cleanup failed: {result.error}")
            self._update_texture_history_controls()

        self.submit_background("texture-history", history.reset, commit,
                               lane="texture-history", latest=False, status="Clearing geometry history...")
        self._update_texture_history_controls()

    def _update_texture_history_controls(self) -> None:
        for mode in ("Texture Studio", "Pattern"):
            for action, enabled in (("undo", self.texture_history.can_undo()), ("redo", self.texture_history.can_redo())):
                button = self.inputs.get(f"{mode}_{action}_btn")
                if button is not None:
                    button.setEnabled(enabled)
            tree = self.inputs.get(f"{mode}_operation_tree")
            if tree is not None:
                tree.set_operations(self.texture_operation_tree.nodes, self.texture_operation_tree.cursor)

    def undo_texture_operation_node(self, identifier: str) -> None:
        """Restore the state immediately before the selected tree node."""
        self._navigate_before_texture_node(identifier)

    def delete_texture_operation_nodes(self, identifiers: tuple[str, ...]) -> None:
        """Delete selected operations and descendants of the earliest one."""
        nodes = self.texture_operation_tree.nodes_for(identifiers)
        if not nodes or not self._confirm_texture_nodes_delete(tuple(node.descriptor.title for node in nodes)):
            return
        identifier = nodes[0].identifier
        def discard():
            self.texture_operation_tree.discard_from(identifier)
            self._update_texture_history_controls()
            self.status.setText(f"{len(nodes)} selected operation(s) and dependent descendants deleted.")

        self._navigate_before_texture_node(identifier, discard, discard_redo=True)

    def edit_texture_operation_node(self, identifier: str) -> None:
        """Restore one selected operation's source and load its controls."""
        node = self.texture_operation_tree.node(identifier)
        if node is None or not node.descriptor.editable:
            return
        def edit():
            restore_texture_operation_controls(self, node.descriptor)
            if node.descriptor.kind == "texture":
                self.preview_texture_operation()
                self.status.setText("Operation loaded for editing. Apply replaces this branch.")
            else:
                self.status.setText("Mesh operation loaded. Generate Mesh replaces this branch.")

        self._navigate_before_texture_node(identifier, edit)

    def _navigate_before_texture_node(self, identifier: str, on_done=None, *, discard_redo=False) -> bool:
        """Resolve and execute a tree navigation as one ordered history request."""
        if self.current_mesh is None or getattr(self, "selection_controller", None) is None:
            return False
        epoch = getattr(self, "_texture_history_epoch", 0)
        history = self.texture_history

        def prepare():
            undo_count, redo_count = self.texture_operation_tree.moves_before(identifier)
            moves = ("undo",) * undo_count + ("redo",) * redo_count
            mesh = self.current_mesh.copy(deep=True)
            selected = set(self.selection_controller.selected_face_indices)

            def compute():
                current, completed = None, []
                source, selection = mesh, selected
                for action in moves:
                    result = getattr(history, action)(source, selection)
                    if not result.is_success or result.value is None:
                        return current, completed, result.error or "History state unavailable."
                    current = result.value
                    source, selection = current.mesh, set(current.selected_face_indices)
                    completed.append(action)
                if discard_redo:
                    history.discard_redo()
                return current, completed, None

            return compute

        def commit(result):
            if epoch != getattr(self, "_texture_history_epoch", 0):
                return
            state, completed, error = result
            if state is not None:
                self._apply_texture_history_state(state, self.selection_controller, "Geometry restored.")
            for action in completed:
                getattr(self.texture_operation_tree, action)()
            self._update_texture_history_controls()
            if error:
                self.status.setText(f"Texture history unavailable: {error}")
            elif on_done is not None:
                on_done()

        self.submit_background("texture-history", lambda: Result.ok(None), commit,
                               lane="texture-history", latest=False, prepare=prepare,
                               status="Restoring geometry history...")
        return True

    def _confirm_texture_nodes_delete(self, titles: tuple[str, ...]) -> bool:
        title = titles[0]
        message = f"Delete '{title}' and every operation that depends on it?"
        if len(titles) > 1:
            message = f"Delete {len(titles)} selected operations and every operation after the earliest selection?"
        answer = show_question_box(
            self,
            "Delete Texture Operation",
            message,
            default_button=QMessageBox.StandardButton.No,
        )
        return answer == QMessageBox.StandardButton.Yes

    def on_selection_changed(self, count: int) -> None:
        self.status.setText(selected_faces_status_text(count, self.current_language))
