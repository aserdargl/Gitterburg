"""Main-window commands for the shared object library."""

import sqlite3

from PySide6.QtCore import QPoint, QSize
from PySide6.QtWidgets import QDialogButtonBox, QInputDialog, QMenu, QPushButton

from services.responsiveness_constants import FDM_APPLY_TASK_ID, GCODE_IMPORT_TASK_ID, GCODE_SOLIDIFY_TASK_ID
from services.result import Result
from services.texture.surface_style_catalog import TEXTURE_STUDIO_MODE, TEXTURE_WORKSPACE_MODES
from services.topology_models import TOPOLOGY_MODE
from services.workspace_objects import (
    capture_product_surface, freeze_product_source, object_surface, snapshot_surface, workspace_object_fdm_model,
)
from ui_components.button_layout import standard_button_min_width
from ui_components.button_layout_constants import STANDARD_ACTION_BUTTON_MIN_WIDTH
from ui_components.command_button import configure_command_button
from ui_components.command_bar_constants import COMMAND_BUTTON_HEIGHT
from ui_components.icon_catalog import load_icon
from ui_components.icon_button_constants import HEADER_ICON_SIZE, IconName
from ui_components.workbench_styles import workspace_objects_menu_stylesheet


class WorkspaceObjectsMixin:
    """Connect complete product generation to reusable, independent surfaces."""

    def build_sample_naming_button(self):
        button = QPushButton("R")
        button.setObjectName("sampleNamingButton")
        button.setToolTip("Numune adlandirma / Sample naming")
        button.setAccessibleName("Sample naming")
        configure_command_button(button, COMMAND_BUTTON_HEIGHT)
        button.clicked.connect(self.open_sample_settings)
        return button

    def open_sample_settings(self):
        from ui_components.sample_naming import SampleNamingDialog
        SampleNamingDialog(self).exec()

    def _configured_sample_name(self):
        from ui_components.sample_naming import configured_name
        snapshot = getattr(self, "_sample_naming_product", None)
        if snapshot and snapshot[0] == id(getattr(self, "current_model", None)):
            return configured_name(self, snapshot[1])
        return configured_name(self)

    def build_workspace_objects_plus_button(self) -> QPushButton:
        """Build a compact shortcut to the same object commands."""
        button = QPushButton()
        button.setObjectName("workspaceObjectsPlusButton")
        button.setIcon(load_icon(IconName.OBJECTS))
        button.setIconSize(QSize(HEADER_ICON_SIZE, HEADER_ICON_SIZE))
        label = "Nesneler" if self.current_language == "TR" else "Objects"
        button.setToolTip(label)
        button.setAccessibleName(label)
        configure_command_button(button, COMMAND_BUTTON_HEIGHT)
        button.clicked.connect(lambda: self.workspace_objects_menu.popup(button.mapToGlobal(QPoint(0, button.height()))))
        return button

    def build_workspace_objects_button(self) -> QPushButton:
        """Expose the shared object actions on every production workspace."""
        button = QPushButton("Nesneler" if self.current_language == "TR" else "Objects")
        button.setObjectName("workspaceObjectsActionsButton")
        button.setMenu(self.workspace_objects_menu)
        self.workspace_objects_button = button
        return button

    def build_workspace_objects_menu(self) -> None:
        menu = QMenu(self)
        menu.setObjectName("workspaceObjectsMenu")
        menu.setStyleSheet(workspace_objects_menu_stylesheet())
        self.workspace_objects_menu = menu
        self._add_object_action = menu.addAction("", lambda: self.add_workspace_object())
        self._send_object_action = menu.addAction("", lambda: self.add_workspace_object(True))
        self._delete_object_action = menu.addAction("", self.delete_selected_workspace_object)
        self._delete_object_action.setEnabled(False)
        self._object_menu_separator = menu.addSeparator()
        self._object_menu_entries = []
        self._selected_workspace_object = None
        menu.aboutToShow.connect(self._refresh_workspace_object_menu)
        self.refresh_workspace_object_labels()
        self._refresh_workspace_object_menu()

    def refresh_workspace_object_labels(self) -> None:
        """Keep shared commands synchronized with the application language."""
        tr = self.current_language == "TR"
        for shortcut in self.findChildren(QPushButton, "workspaceObjectsPlusButton"):
            shortcut.setToolTip("Nesneler" if tr else "Objects")
            shortcut.setAccessibleName("Nesneler" if tr else "Objects")
        button = getattr(self, "workspace_objects_button", None)
        if button is not None:
            button.setText("Nesneler" if tr else "Objects")
        menu = getattr(self, "workspace_objects_menu", None)
        if menu is not None:
            menu.setTitle("Nesneler" if tr else "Objects")
            self._add_object_action.setText("Nesne ekle..." if tr else "Add Object...")
            self._send_object_action.setText("Texture'a gonder..." if tr else "Send current to Texture...")
            self._delete_object_action.setText("Nesneyi sil" if tr else "Delete Object")

    def _refresh_workspace_object_menu(self) -> None:
        try:
            entries = self.workspace_objects.entries()
        except (OSError, sqlite3.Error) as error:
            self._report_workspace_storage_error(error)
            return
        menu = self.workspace_objects_menu
        for action in self._object_menu_entries:
            menu.removeAction(action)
            action.deleteLater()
        self._object_menu_entries.clear()

        selected = self._selected_workspace_object
        for identifier, name in entries:
            action = menu.addAction(name.replace("&", "&&"))
            action.setCheckable(True)
            action.setChecked(selected == identifier)
            action.setData(identifier)
            action.triggered.connect(lambda checked=False, entry=identifier: self.open_workspace_object(entry))
            self._object_menu_entries.append(action)
        self._object_menu_separator.setVisible(bool(self._object_menu_entries))
        self._delete_object_action.setEnabled(any(action.isChecked() for action in self._object_menu_entries))

    def delete_selected_workspace_object(self) -> None:
        selected = self._selected_workspace_object
        if selected is not None:
            self._start_background_task(
                "workspace-object-delete", "Deleting object...",
                lambda: self.workspace_objects.remove(selected),
                lambda name: self._workspace_object_deleted(selected, name),
                self._report_workspace_storage_error,
            )

    def _workspace_object_deleted(self, identifier, name) -> None:
        if self._selected_workspace_object == identifier:
            self._selected_workspace_object = None
        self._refresh_workspace_object_menu()
        if name is not None:
            label = "Nesne silindi" if self.current_language == "TR" else "Object deleted"
            self.status.setText(f"{label}: {name}")

    def _report_workspace_storage_error(self, error) -> None:
        status = getattr(self, "status", None)
        if status is not None:
            label = "Nesne havuzuna erisilemedi" if self.current_language == "TR" else "Could not access Objects"
            status.setText(f"{label}: {error}")

    def add_workspace_object(self, send_to_texture: bool = False) -> None:
        """Ask for a name, then snapshot the complete current product."""
        project_revision = getattr(self, "_workspace_project_revision", 0)
        source = self.current_main_tab, self.current_mode

        def capture(name):
            if (project_revision == getattr(self, "_workspace_project_revision", 0)
                    and source == (self.current_main_tab, self.current_mode)):
                self._capture_workspace_object(name, send_to_texture)

        if self._configured_sample_name():
            def action():
                capture(self._configured_sample_name())
        else:
            name = self._prompt_workspace_object_name()
            if not name.strip():
                return

            def action():
                capture(name)

        if self.current_mode == TOPOLOGY_MODE or self._has_independent_step_product():
            action()
        else:
            self.ensure_product_for_action(action)

    def _prompt_workspace_object_name(self) -> str:
        tr = self.current_language == "TR"
        dialog = QInputDialog(self)
        dialog.setWindowTitle("Nesne ekle" if tr else "Add Object")
        dialog.setLabelText("Nesne adi" if tr else "Object name")
        dialog.setTextValue(f"{self.current_mode} {len(self._object_menu_entries) + 1:02d}")
        # QInputDialog creates its button box when Qt first measures the layout.
        dialog.sizeHint()
        buttons = dialog.findChild(QDialogButtonBox).buttons()
        width = max(STANDARD_ACTION_BUTTON_MIN_WIDTH, *(standard_button_min_width(button) for button in buttons))
        for button in buttons:
            button.setFixedWidth(width)
        try:
            return dialog.textValue() if dialog.exec() == QInputDialog.DialogCode.Accepted else ""
        finally:
            dialog.deleteLater()

    def _capture_workspace_object(self, name: str, send_to_texture: bool) -> None:
        if self.current_mode == TOPOLOGY_MODE:
            workspace = self.topology_workspace
            model = None
            mesh = workspace.output.surface if workspace.output is not None else workspace.source
        else:
            model, mesh = self._current_export_sources()
        # Freeze worker input before navigation or another generation can change it.
        model, mesh = freeze_product_source(model, mesh)
        mode = self.current_mode
        parameters = self._collect_project_input_values()
        project_revision = getattr(self, "_workspace_project_revision", 0)

        def capture_and_store():
            result = snapshot_surface(capture_product_surface(model, mesh), name, mode, parameters)
            if not result.is_success:
                return result
            return Result.ok(self.workspace_objects.add(result.value))

        self._start_background_task(
            "workspace-object-capture", "Storing object...",
            capture_and_store,
            lambda result: self._workspace_object_stored(
                result, send_to_texture and project_revision == getattr(self, "_workspace_project_revision", 0)
            ),
            self._report_workspace_storage_error,
        )

    def _workspace_object_stored(self, result, send_to_texture: bool) -> None:
        if not result.is_success:
            self.status.setText(result.error)
            return
        item = result.value
        self._selected_workspace_object = item.identifier
        self._refresh_workspace_object_menu()
        label = "Nesne kaydedildi" if self.current_language == "TR" else "Object saved"
        self.status.setText(f"{label}: {item.name}")
        if send_to_texture:
            self.open_workspace_object(item.identifier, send_to_texture=True)

    def open_workspace_object(self, identifier: str, *, send_to_texture: bool = False) -> None:
        """Open an independent surface in the workspace where it was selected."""
        project_revision = getattr(self, "_workspace_project_revision", 0)
        destination = (self.current_main_tab, self.current_mode)
        printing = destination[0] == "printing" and not send_to_texture

        def decode():
            item = self.workspace_objects.get(identifier)
            if item is None:
                return None
            result = object_surface(item)
            target = workspace_object_fdm_model(result.value, item.name) if printing and result.is_success else None
            return item, result, target

        self.submit_background(
            "workspace-object-open", decode,
            lambda outcome: self._commit_workspace_object(outcome, project_revision, destination, send_to_texture),
            self.status.setText, status="Nesne aciliyor..." if self.current_language == "TR" else "Opening object...",
        )

    def _commit_workspace_object(self, outcome, project_revision, destination, send_to_texture) -> None:
        if outcome is None or project_revision != getattr(self, "_workspace_project_revision", 0):
            return
        if not send_to_texture and destination != (self.current_main_tab, self.current_mode):
            return
        item, result, target = outcome
        try:
            if not self.workspace_objects.contains(item.identifier):
                return
        except (OSError, sqlite3.Error) as error:
            self._report_workspace_storage_error(error)
            return
        if not result.is_success:
            self.status.setText(result.error)
            return
        if send_to_texture:
            self.switch_main_tab("texture")
            if self.current_mode != TEXTURE_STUDIO_MODE:
                self.switch_sub_tab(TEXTURE_STUDIO_MODE)
        if target is not None:
            if not self._set_workspace_printing_target(target, item.source_mode):
                return
        if self.current_mode in TEXTURE_WORKSPACE_MODES:
            self._replace_texture_surface(result.value)
        elif self.current_mode == TOPOLOGY_MODE:
            if self.topology_workspace.busy or self.topology_workspace.editing:
                return
            self.topology_workspace.set_source(result.value, item.name)
        else:
            self._show_imported_mesh(result.value, reset_camera=True)
        self._selected_workspace_object = item.identifier
        self._refresh_workspace_object_menu()
        label = "Nesne acildi" if self.current_language == "TR" else "Object opened"
        self.status.setText(f"{label}: {item.name}")

    def _set_workspace_printing_target(self, model, source_mode: str) -> bool:
        fdm_tasks = {FDM_APPLY_TASK_ID, GCODE_IMPORT_TASK_ID, GCODE_SOLIDIFY_TASK_ID}
        if fdm_tasks.intersection(self._background_tasks) or any(
            args[0] in fdm_tasks for args in self._background_pending
        ):
            self.status.setText("FDM islemi devam ediyor." if self.current_language == "TR" else "An FDM operation is running.")
            return False
        self.printing_target_model = model
        self.printing_target_source_mode = source_mode
        self.printing_target_fdm_profile = None
        self.printing_gcode_source_path = None
        self.printing_gcode_metrics = None
        for name in ("layer_thickness", "nozzle_diameter"):
            self._set_fdm_field_locked(name, False)
        self._refresh_fdm_auto_mesh_value()
        self._refresh_fdm_target_summary()
        return True
