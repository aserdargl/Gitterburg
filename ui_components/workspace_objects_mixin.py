"""Main-window commands for the shared object library."""

from PySide6.QtWidgets import QInputDialog, QPushButton
from PySide6.QtCore import QPoint, QSize

from services.workspace_objects import capture_product_surface, freeze_product_source, object_surface, snapshot_surface
from ui_components.message_dialogs import show_info_box
from ui_components.command_button import configure_command_button
from ui_components.command_bar_constants import COMMAND_BUTTON_HEIGHT
from ui_components.icon_catalog import load_icon
from ui_components.icon_button_constants import HEADER_ICON_SIZE, IconName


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
            labels = ("Nesnelere ekle...", "Texture'a gonder...", "Kayitli nesneyi ac...") if tr else (
                "Add current to Objects...", "Send current to Texture...", "Open saved in Texture...",
            )
            for action, label in zip(menu.actions(), labels):
                action.setText(label)
        for button in self.findChildren(QPushButton, "workspaceObjectsButton"):
            button.setText("Nesneler" if tr else "Objects")
            button.setToolTip("Kayitli nesneyi Texture'da ac" if tr else "Open a saved object in Texture")

    def add_workspace_object(self, send_to_texture: bool = False) -> None:
        """Ask for a name, then snapshot the complete current product."""
        if self._configured_sample_name():
            def automatic_capture():
                from services.sample_naming import unique_name
                name = unique_name(self._configured_sample_name(),
                                   [item.name for item in self.workspace_objects.objects()])
                self._capture_workspace_object(name, send_to_texture)
            if self._has_independent_step_product():
                automatic_capture()
            else:
                self.ensure_product_for_action(automatic_capture)
            return
        tr = self.current_language == "TR"
        name, accepted = QInputDialog.getText(
            self, "Nesnelere ekle" if tr else "Add to Objects",
            "Nesne adi" if tr else "Object name",
            text=f"{self.current_mode} {len(self.workspace_objects.objects()) + 1:02d}",
        )
        if accepted and name.strip():
            def action():
                self._capture_workspace_object(name, send_to_texture)
            if self._has_independent_step_product():
                action()
            else:
                self.ensure_product_for_action(action)

    def _capture_workspace_object(self, name: str, send_to_texture: bool) -> None:
        model, mesh = self._current_export_sources()
        # Freeze worker input before navigation or another generation can change it.
        model, mesh = freeze_product_source(model, mesh)
        mode = self.current_mode
        parameters = self._collect_project_input_values()
        library = self.workspace_objects.generation
        self._start_background_task(
            "workspace-object-capture", "Storing object...",
            lambda: snapshot_surface(capture_product_surface(model, mesh), name, mode, parameters),
            lambda result: self._store_workspace_object(result, send_to_texture, library),
            self.status.setText,
        )

    def _store_workspace_object(self, result, send_to_texture: bool, library) -> None:
        if library != self.workspace_objects.generation:
            return
        if not result.is_success:
            self.status.setText(result.error)
            return
        self.workspace_objects.add(result.value)
        self.status.setText(f"Object saved: {result.value.name}")
        if send_to_texture:
            self.send_workspace_object_to_texture(result.value)

    def choose_workspace_object(self) -> None:
        """Select a stored object and open an independent copy in Texture."""
        objects = self.workspace_objects.objects()
        if not objects:
            self._show_empty_workspace_objects()
            return
        labels = [f"{index + 1}. {item.name} ({item.source_mode})" for index, item in enumerate(objects)]
        label, accepted = QInputDialog.getItem(
            self, "Texture", "Nesne" if self.current_language == "TR" else "Object", labels, 0, False,
        )
        if accepted:
            self.send_workspace_object_to_texture(objects[labels.index(label)])

    def _show_empty_workspace_objects(self) -> None:
        tr = self.current_language == "TR"
        message = "Henuz kayitli nesne yok." if tr else "No saved objects yet."
        self.status.setText(message)
        instructions = (
            "Modelinizi urettikten sonra Nesneler > Nesnelere ekle... secin.\n"
            "Dogrudan aktarmak icin Nesneler > Texture'a gonder... secin."
        ) if tr else (
            "After generating your model, choose Objects > Add current to Objects...\n"
            "To transfer it directly, choose Objects > Send current to Texture..."
        )
        show_info_box(self, "Nesneler" if tr else "Objects", message, instructions)

    def send_workspace_object_to_texture(self, item) -> None:
        """Decode a stored surface without exposing the source to Texture edits."""
        library = self.workspace_objects.generation
        self._start_background_task(
            "workspace-object-open", "Opening object...", lambda: object_surface(item),
            lambda result: self._open_workspace_object(result, item.name, library), self.status.setText,
        )

    def _open_workspace_object(self, result, name: str, library) -> None:
        if library != self.workspace_objects.generation:
            return
        if not result.is_success:
            self.status.setText(result.error)
            return
        self.switch_main_tab("texture")
        self.switch_sub_tab("Texture Studio")
        self._reset_texture_history()
        self.texture_preview_source_mesh = None
        self._texture_apply_selected_faces = set()
        self._clear_texture_preview_cache()
        self._show_imported_mesh(result.value, reset_camera=True)
        self._bind_imported_texture_selection()
        self.status.setText(f"Texture: {name}")
