"""Main-window commands for the shared object library."""

import sqlite3

from PySide6.QtCore import QEvent, QPoint, QSignalBlocker, QSize, Qt, QTimer
from PySide6.QtGui import QIcon, QTransform
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QFrame, QHBoxLayout, QLineEdit, QListWidget,
    QListWidgetItem, QPushButton, QSizePolicy, QStyledItemDelegate, QVBoxLayout, QWidget,
)

from modules.printing.catalog import TAB_BY_MODE as PRINTING_TAB_BY_MODE
from resources import image_asset_path
from services.responsiveness_constants import FDM_APPLY_TASK_ID, GCODE_IMPORT_TASK_ID, GCODE_SOLIDIFY_TASK_ID
from services.result import Result
from services.rustmesh_launch import launch_rustmesh
from services.texture.surface_style_catalog import TEXTURE_STUDIO_MODE, TEXTURE_WORKSPACE_MODES
from services.workspace_objects import (
    capture_product_surface, freeze_product_source, object_surface, snapshot_surface,
)
from ui_components.command_button import configure_command_button
from ui_components.command_bar_constants import COMMAND_MENU_ICON
from ui_components.collapsible_group_box import CollapsibleGroupBox
from ui_components.printing_objects_list import PrintingObjectsList

_OBJECT_NAME_ROLE = Qt.ItemDataRole.UserRole + 1
_PRINTING_OBJECTS_GROUP = "printingObjectsGroup"
_OBJECT_ADDED_FEEDBACK_MS = 1200


class _WorkspaceObjectsPopup(QFrame):
    def __init__(self, parent, anchor):
        super().__init__(parent, Qt.WindowType.Popup)
        self.anchor = anchor
        self.setObjectName("WorkspaceObjectsPopup")

    def hideEvent(self, event):
        QApplication.instance().removeEventFilter(self)
        self.anchor.setChecked(False)
        super().hideEvent(event)

    def showEvent(self, event):
        QApplication.instance().installEventFilter(self)
        super().showEvent(event)

    def eventFilter(self, watched, event):
        if (event.type() == QEvent.Type.MouseButtonPress and isinstance(watched, QWidget)
                and watched is not self and not self.isAncestorOf(watched)):
            self.close()
            return watched is self.anchor
        return super().eventFilter(watched, event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.close()
            self.anchor.setFocus()
            event.accept()
        else:
            super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if self.anchor.rect().contains(self.anchor.mapFromGlobal(event.globalPosition().toPoint())):
            self.setAttribute(Qt.WidgetAttribute.WA_NoMouseReplay)
        super().mousePressEvent(event)


class _ObjectNameDelegate(QStyledItemDelegate):
    def createEditor(self, parent, option, index):
        editor = QLineEdit(parent)
        editor.setFrame(False)
        editor.setStyleSheet(
            "QLineEdit { background: palette(base); border: none; border-radius: 0; "
            "margin: 0; padding: 0; min-height: 0; }"
        )
        editor.setFont(option.font)
        return editor


class WorkspaceObjectsMixin:
    """Connect complete product generation to reusable, independent surfaces."""

    def open_sample_settings(self):
        if getattr(self, "_navigation_page_building", False):
            # Wait until the selected page's input widgets have been installed.
            self.btn_doe.setEnabled(False)
            QTimer.singleShot(25, self, self.open_sample_settings)
            return
        self.btn_doe.setEnabled(True)
        from ui_components.sample_naming import SampleNamingDialog
        dialog = SampleNamingDialog(self)
        try:
            dialog.open_batch()
            dialog.exec()
        finally:
            dialog.deleteLater()

    def _configured_sample_name(self):
        from ui_components.sample_naming import configured_name
        snapshot = getattr(self, "_sample_naming_product", None)
        if snapshot and snapshot[0] == id(getattr(self, "current_model", None)):
            return configured_name(self, snapshot[1])
        return configured_name(self)

    def build_workspace_objects_button(self) -> QWidget:
        """Join the capture and list actions in one bottom-bar control."""
        control = QWidget()
        control.setObjectName("workspaceObjectsControl")
        row = QHBoxLayout(control)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        add = QPushButton("+", control)
        add.setObjectName("workspaceObjectsPlusButton")
        add.setIconSize(QSize(14, 14))
        add.clicked.connect(self._add_current_workspace_object)
        button = QPushButton(control)
        button.setObjectName("workspaceObjectsActionsButton")
        chevron = QIcon(str(image_asset_path(COMMAND_MENU_ICON))).pixmap(12, 12)
        button.setIcon(QIcon(chevron.transformed(QTransform().rotate(180))))
        button.setIconSize(QSize(12, 12))
        button.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        button.setCheckable(True)
        button.clicked.connect(self._toggle_workspace_objects)
        for segment, width in ((add, 24), (button, 68)):
            segment.setProperty("commandFixedSlot", True)
            segment.setProperty("_custom_ui_3d_enabled", False)
            configure_command_button(segment, width, bottom=True)
            row.addWidget(segment)
        self.workspace_objects_control = control
        self.workspace_object_add_button = add
        self.workspace_objects_button = button
        self._workspace_object_feedback = QTimer(add)
        self._workspace_object_feedback.setSingleShot(True)
        self._workspace_object_feedback.timeout.connect(self._reset_workspace_object_feedback)
        self.refresh_workspace_object_labels()
        return control

    def build_printing_objects_group(self, parent, add_object) -> CollapsibleGroupBox:
        label = "Nesneler" if self.current_language == "TR" else "Objects"
        group = CollapsibleGroupBox(label, parent)
        group.setObjectName(_PRINTING_OBJECTS_GROUP)
        group.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        group.use_compact_header()
        entries = PrintingObjectsList(group, add_object)
        entries.set_language(self.current_language)
        group.layout().addWidget(entries)
        group.setChecked(False)
        group.toggled.connect(lambda expanded: expanded and self._refresh_workspace_object_list(refresh_dialog=False))
        return group

    def _toggle_workspace_objects(self) -> None:
        dialog = getattr(self, "workspace_objects_window", None)
        if dialog is not None and dialog.isVisible():
            dialog.close()
        else:
            self.show_workspace_objects()

    def show_workspace_objects(self) -> None:
        dialog = getattr(self, "workspace_objects_window", None)
        if dialog is None:
            dialog = _WorkspaceObjectsPopup(self, self.workspace_objects_button)
            self.workspace_objects_window = dialog

            layout = QVBoxLayout(dialog)
            layout.setContentsMargins(6, 6, 6, 6)
            self.workspace_object_list = QListWidget(dialog)
            self.workspace_object_list.setItemDelegate(_ObjectNameDelegate(self.workspace_object_list))
            self.workspace_object_list.currentItemChanged.connect(self._workspace_object_selection_changed)
            self.workspace_object_list.setEditTriggers(
                QAbstractItemView.EditTrigger.DoubleClicked | QAbstractItemView.EditTrigger.EditKeyPressed
            )
            self.workspace_object_list.itemChanged.connect(self._rename_workspace_object)
            layout.addWidget(self.workspace_object_list, stretch=1)
            actions = QHBoxLayout()
            actions.setSpacing(4)
            button_height = 22
            self.workspace_object_open_button = QPushButton(dialog)
            self.workspace_object_open_button.clicked.connect(self._open_selected_workspace_object)
            self.workspace_object_rustmesh_button = QPushButton("RustMesh", dialog)
            self.workspace_object_rustmesh_button.clicked.connect(self._send_selected_object_to_rustmesh)
            self.workspace_object_delete_button = QPushButton(dialog)
            self.workspace_object_delete_button.clicked.connect(self.delete_selected_workspace_object)
            for button, width in (
                (self.workspace_object_open_button, 46),
                (self.workspace_object_delete_button, 50),
                (self.workspace_object_rustmesh_button, 78),
            ):
                button.setProperty("commandFixedSlot", True)
                configure_command_button(button, width, height=button_height)
                actions.addWidget(button)
            actions.addStretch()
            layout.addLayout(actions)

            self.refresh_workspace_object_labels()
        self._refresh_workspace_object_list()
        self._position_workspace_objects(dialog)
        dialog.show()
        self.workspace_objects_button.setChecked(True)
        self.workspace_object_list.setFocus()

    def _position_workspace_objects(self, dialog) -> None:
        controls = self.workspace_objects_control
        top_left = controls.mapToGlobal(QPoint())
        available = controls.screen().availableGeometry()
        popup_bottom = top_left.y() - 3
        dialog.resize(200, min(220, max(dialog.minimumSizeHint().height(), popup_bottom - available.top())))
        x = max(available.left(), min(top_left.x(), available.right() - dialog.width() + 1))
        dialog.move(x, max(available.top(), popup_bottom - dialog.height()))

    def _open_selected_workspace_object(self) -> None:
        if self._selected_workspace_object is not None:
            self.open_workspace_object(self._selected_workspace_object)

    def open_rustmesh(self) -> None:
        self._launch_rustmesh()

    def _send_selected_object_to_rustmesh(self) -> None:
        identifier = self._selected_workspace_object
        if identifier is not None:
            self.workspace_objects_window.close()
            self._launch_rustmesh(identifier)

    def _launch_rustmesh(self, identifier=None) -> None:
        library = self.workspace_objects
        tr = self.current_language == "TR"
        self.submit_background(
            "rustmesh-launch", lambda: launch_rustmesh(library, identifier),
            lambda _: self.status.setText("RustMesh a\u00e7\u0131ld\u0131." if tr else "RustMesh opened."),
            lambda reason: self.status.setText(f"RustMesh: {reason}"),
            status="RustMesh a\u00e7\u0131l\u0131yor..." if tr else "Opening RustMesh...",
            latest=False, lane="rustmesh-launch",
        )

    def _workspace_object_selection_changed(self, item, previous) -> None:
        self._selected_workspace_object = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        self.workspace_object_open_button.setEnabled(item is not None)
        self.workspace_object_rustmesh_button.setEnabled(item is not None)
        self.workspace_object_delete_button.setEnabled(item is not None)

    def refresh_workspace_object_labels(self) -> None:
        """Keep shared commands synchronized with the application language."""
        tr = self.current_language == "TR"
        for group in self.findChildren(CollapsibleGroupBox, _PRINTING_OBJECTS_GROUP):
            label = "Nesneler" if tr else "Objects"
            group.setTitle(label)
            group.findChild(PrintingObjectsList).set_language(self.current_language)
        button = getattr(self, "workspace_objects_button", None)
        if button is not None:
            label = "Nesneler" if tr else "Objects"
            button.setText(label)
            button.setToolTip(label)
            button.setAccessibleName(label)
            add_label = "G\u00f6r\u00fcnen modeli Nesneler'e ekle" if tr else "Add the current model to Objects"
            self.workspace_object_add_button.setToolTip(add_label)
            self.workspace_object_add_button.setAccessibleName(add_label)
        dialog = getattr(self, "workspace_objects_window", None)
        if dialog is not None:
            dialog.setWindowTitle("Nesneler" if tr else "Objects")
            self.workspace_object_list.setAccessibleName(dialog.windowTitle())
            self.workspace_object_open_button.setText("A\u00e7" if tr else "Open")
            self.workspace_object_open_button.setToolTip(
                "Se\u00e7ili nesneyi etkin sekmede a\u00e7" if tr else "Open the selected object in the active workspace"
            )
            self.workspace_object_delete_button.setText("Sil" if tr else "Delete")
            send_label = "Se\u00e7ili nesneyi RustMesh'e g\u00f6nder" if tr else "Send the selected object to RustMesh"
            self.workspace_object_rustmesh_button.setToolTip(send_label)
            self.workspace_object_rustmesh_button.setAccessibleName(send_label)

    def _refresh_workspace_object_list(self, *, refresh_dialog=True) -> None:
        printing_lists = [listing for listing in self.findChildren(PrintingObjectsList) if not listing.isHidden()]
        dialog_list = getattr(self, "workspace_object_list", None) if refresh_dialog else None
        if not printing_lists and dialog_list is None:
            return
        try:
            entries = self.workspace_objects.entries()
        except (OSError, sqlite3.Error) as error:
            self._report_workspace_storage_error(error)
            return

        for printing_list in printing_lists:
            printing_list.set_entries(entries)

        if dialog_list is None:
            return
        selected = getattr(self, "_selected_workspace_object", None)
        self.workspace_object_list.clear()
        for identifier, name in reversed(entries):
            item = QListWidgetItem(name)
            item.setData(Qt.ItemDataRole.UserRole, identifier)
            item.setData(_OBJECT_NAME_ROLE, name)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
            self.workspace_object_list.addItem(item)
            if identifier == selected:
                self.workspace_object_list.setCurrentItem(item)
        self._workspace_object_selection_changed(self.workspace_object_list.currentItem(), None)

    def _rename_workspace_object(self, item: QListWidgetItem) -> None:
        previous = item.data(_OBJECT_NAME_ROLE)
        requested = item.text().strip()
        name = previous
        if requested and requested != previous:
            try:
                name = self.workspace_objects.rename(item.data(Qt.ItemDataRole.UserRole), requested) or previous
            except (OSError, sqlite3.Error) as error:
                self._report_workspace_storage_error(error)
        with QSignalBlocker(self.workspace_object_list):
            item.setText(name)
            item.setData(_OBJECT_NAME_ROLE, name)
        if name != previous:
            identifier = item.data(Qt.ItemDataRole.UserRole)
            for printing_list in self.findChildren(PrintingObjectsList):
                printing_list.rename_entry(identifier, name)

    def prepare_library_plate_specimen(self, identifier, commit):
        from services.sla_plate import capture_specimen

        library = self.workspace_objects
        revision = getattr(self, "_workspace_project_revision", 0)

        def prepare(cancel):
            item = library.get(identifier)
            if item is None:
                raise ValueError("The object is no longer in the library.")
            result = object_surface(item)
            if not result.is_success:
                raise ValueError(result.error)
            return capture_specimen(item.name, None, result.value, cancel)

        def complete(specimen):
            if revision == getattr(self, "_workspace_project_revision", 0):
                commit(specimen)

        self.submit_background(
            "printing-library-object", prepare, complete, self.status.setText,
            status="Adding object to the build plate...", cancellable=True,
            latest=False, lane="printing-library-object",
        )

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
        self._refresh_workspace_object_list()
        if name is not None:
            label = "Nesne silindi" if self.current_language == "TR" else "Object deleted"
            self.status.setText(f"{label}: {name}")

    def _report_workspace_storage_error(self, error) -> None:
        status = getattr(self, "status", None)
        if status is not None:
            label = "Nesne havuzuna erisilemedi" if self.current_language == "TR" else "Could not access Objects"
            status.setText(f"{label}: {error}")

    def _add_current_workspace_object(self) -> None:
        self._workspace_object_feedback.stop()
        self._reset_workspace_object_feedback()
        self.add_workspace_object(current_view=True)

    def _reset_workspace_object_feedback(self) -> None:
        self.workspace_object_add_button.setIcon(QIcon())
        self.workspace_object_add_button.setText("+")

    def add_workspace_object(self, send_to_texture: bool = False, *, current_view: bool = False) -> None:
        """Snapshot the current surface or obtain the complete product on request."""
        project_revision = getattr(self, "_workspace_project_revision", 0)
        source = self.current_main_tab, self.current_mode

        def action():
            if (project_revision == getattr(self, "_workspace_project_revision", 0)
                    and source == (self.current_main_tab, self.current_mode)):
                self._capture_workspace_object(self._configured_sample_name(), send_to_texture)

        if current_view or self._has_independent_step_product():
            action()
        else:
            self.ensure_product_for_action(action)

    def _capture_workspace_object(self, name: str, send_to_texture: bool) -> None:
        model, mesh = self._current_export_sources()
        # Freeze worker input before navigation or another generation can change it.
        model, mesh = freeze_product_source(model, mesh)
        mode = self.current_mode
        parameters = self._collect_project_input_values()
        project_revision = getattr(self, "_workspace_project_revision", 0)

        def capture_and_store():
            label = name or f"{mode} {len(self.workspace_objects.entries()) + 1:02d}"
            result = snapshot_surface(capture_product_surface(model, mesh), label, mode, parameters)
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
            (self.workspace_object_add_button,),
        )

    def _workspace_object_stored(self, result, send_to_texture: bool) -> None:
        if not result.is_success:
            self.status.setText(result.error)
            return
        item = result.value
        self.workspace_object_add_button.setText("")
        self.workspace_object_add_button.setIcon(QIcon(str(image_asset_path("objects_saved.svg"))))
        self._workspace_object_feedback.start(_OBJECT_ADDED_FEEDBACK_MS)
        self._selected_workspace_object = item.identifier
        self._refresh_workspace_object_list()
        label = "Nesne kaydedildi" if self.current_language == "TR" else "Object saved"
        self.status.setText(f"{label}: {item.name}")
        if send_to_texture:
            self.open_workspace_object(item.identifier, send_to_texture=True)

    def open_workspace_object(self, identifier: str, *, send_to_texture: bool = False) -> None:
        """Open an independent surface in the workspace where it was selected."""
        project_revision = getattr(self, "_workspace_project_revision", 0)
        destination = (self.current_main_tab, self.current_mode)

        def decode():
            item = self.workspace_objects.get(identifier)
            if item is None:
                return None
            result = object_surface(item)
            return item, result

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
        item, result = outcome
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
        if self.current_mode == "FDM" and not self._reset_fdm_input():
            return
        if self.current_mode in TEXTURE_WORKSPACE_MODES:
            self._replace_texture_surface(result.value)
        else:
            self._show_imported_mesh(result.value, reset_camera=True)
            if self.current_mode == "FDM":
                self._refresh_fdm_auto_mesh_value()
                self._sync_fdm_layer_preview()
        self._selected_workspace_object = item.identifier
        self._refresh_workspace_object_list()
        label = "Nesne acildi" if self.current_language == "TR" else "Object opened"
        self.status.setText(f"{label}: {item.name}")
        if self.current_mode == "SLA":
            self.sla_slicer_controls.plate.add_current_model()

    def _reset_fdm_input(self) -> bool:
        fdm_tasks = {FDM_APPLY_TASK_ID, GCODE_IMPORT_TASK_ID, GCODE_SOLIDIFY_TASK_ID}
        if fdm_tasks.intersection(self._background_tasks) or any(
            args[0] in fdm_tasks for args in self._background_pending
        ):
            self.status.setText("FDM islemi devam ediyor." if self.current_language == "TR" else "An FDM operation is running.")
            return False
        self.printing_gcode_source_path = None
        self.printing_gcode_metrics = None
        for name in ("layer_thickness", "nozzle_diameter"):
            self._set_fdm_field_locked(name, False)
        return True

    def send_current_model_to_3d_printing(self, mode: str) -> None:
        """Open the requested printing workspace with the current committed geometry."""
        tab = PRINTING_TAB_BY_MODE.get(mode)
        if tab not in self.sub_tabs_by_main or mode == self.current_mode:
            return
        if self.feature_workbench.pending_solid_spec is not None:
            self.status.setText("Once kati model taslagini uygulayin veya iptal edin." if self.current_language == "TR"
                                else "Apply or cancel the Solid draft before sending it to 3D Printing.")
            return
        source_mode = self.current_mode
        model, mesh = self._current_export_sources()
        if self.current_model_is_visual_preview and source_mode not in TEXTURE_WORKSPACE_MODES:
            model, mesh = None, None

        has_surface = (len(model.faces) or model.mesh_chunks) if model is not None else getattr(mesh, "n_cells", 0)
        if not has_surface:
            self.status.setText("Baski icin bir model olusturun veya acin." if self.current_language == "TR"
                                else "Generate or open a model before sending it to 3D Printing.")
            return

        render = self._feature_render_snapshot() if model is not None else None
        native_source = getattr(self, "current_step_native_source", None) if mesh is self.current_mesh else None
        self._open_printing_transfer(mode, source_mode, render, mesh, native_source)

    def _printing_transfer_context(self):
        return (getattr(self, "_workspace_project_revision", 0), self.current_main_tab, self.current_mode,
                id(self.current_model), id(self.current_mesh))

    def _open_printing_transfer(self, mode, source_mode, render, surface, native_source):
        if mode == "FDM" and not self._reset_fdm_input():
            return
        if source_mode in TEXTURE_WORKSPACE_MODES:
            self._restore_texture_preview_mesh()
        self.feature_workbench.open_workspace(PRINTING_TAB_BY_MODE[mode], mode)
        if render is not None:
            self._apply_feature_render_snapshot(render)
            self._restore_feature_viewport(mode)
        elif surface is not None:
            self._set_imported_mesh(surface, native_source=native_source)
            self._apply_current_render_settings(reset_camera=True)
        if mode == "FDM":
            self._refresh_fdm_auto_mesh_value()
            self._sync_fdm_layer_preview()
        self.status.setText(f"Model 3D Baski ({mode}) sayfasina aktarildi." if self.current_language == "TR"
                            else f"Model sent to 3D Printing ({mode}).")
        if mode == "SLA":
            self.sla_slicer_controls.plate.add_current_model()
