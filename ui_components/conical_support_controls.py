"""Shared support toggle, persistent settings and reversible model updates."""

from dataclasses import asdict

from PySide6.QtCore import QEvent, QObject, QTimer, Qt
from PySide6.QtWidgets import (
    QApplication, QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea,
    QSpinBox, QVBoxLayout, QWidget,
)

from localization import UI_LABELS
from services.conical_supports import (
    DELETED_SUPPORT_COUNT_KEY, MAX_SUPPORT_SITES, SUPPORT_REQUEST_KEY, SUPPORTS_KEY, SupportSettings,
    add_conical_supports, editable_supports, remove_conical_support, support_at_triangle, support_source,
)
from ui_components.command_button import configure_command_button
from ui_components.command_bar_constants import COMMAND_DESTRUCTIVE
from ui_components.collapsible_group_box import CollapsibleGroupBox
from ui_components.compact_button_tooltips import set_button_purpose
from ui_components.inspector_typography import enforce_inspector_font


DELETE_SUPPORT_HINT = "Ctrl+click a support in the viewport to delete it."
DELETE_SUPPORT_PREVIEW_HINT = "Generate the full model to edit its supports."
SUPPORT_ENABLED_KEY = f"{SUPPORTS_KEY}_enabled"


class ConicalSupportControls(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.busy = False
        self.waiting_exports = []
        self._deleting_model = None
        self._delete_press = None
        self._page_mounts = {}
        self.section = CollapsibleGroupBox("Support", window.left_panel, collapsed=True)
        self.section.setObjectName("ConicalSupportSection")
        self.section.use_compact_header()
        self.section.setToolTip("Open to enable conical print supports. Close to remove them.")
        self.section.hide()
        body = self.section.layout()
        actions = QHBoxLayout()
        self.delete_button = QPushButton("Delete")
        self.delete_button.setCheckable(True)
        configure_command_button(self.delete_button, 72, role=COMMAND_DESTRUCTIVE)
        set_button_purpose(self.delete_button, DELETE_SUPPORT_HINT)
        self.delete_button.toggled.connect(self._toggle_delete)
        actions.addWidget(self.delete_button)
        actions.addStretch()
        body.addLayout(actions)
        # A plain form shares the application's numeric control styles.
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.FieldsStayAtSizeHint)
        body.addLayout(form)
        self.fields = {}
        defaults = asdict(SupportSettings())
        labels = {"count": "Support count", "height": "Lift height", "base_diameter": "Base diameter",
                  "tip_diameter": "Contact diameter", "spacing": "Support spacing"}
        for key, label in labels.items():
            field = self._create_field(key)
            field.setValue(defaults[key])
            field.setMinimumHeight(27)
            field.setAccessibleName(label)
            field.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            field.installEventFilter(self)
            form.addRow(label, field)
            self.fields[key] = field
            self._bind(f"{SUPPORTS_KEY}_{key}", field)
            field.valueChanged.connect(self.schedule)
        note = QLabel("Auto-sized for specimen / STL, 3MF")
        note.setToolTip("On flat-bottomed TPMS specimens, supports follow the material at the nominal base. "
                        "Density and porosity describe the original specimen.")
        note.setWordWrap(True)
        body.addWidget(note)
        self.message = QLabel()
        self.message.setWordWrap(True)
        self.message.setFixedHeight(38)
        body.addWidget(self.message)
        for widget in (self.section, *self.section.findChildren(QWidget)):
            enforce_inspector_font(widget)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(350)
        self.timer.timeout.connect(self.sync_model)
        self._bind(SUPPORT_ENABLED_KEY, self.section)
        self.fields["count"].valueChanged.connect(self._sync_spacing_field)
        self.section.sync_collapsed_state()
        self.section.toggled.connect(self._section_toggled)
        self._section_toggled(False)
        self.section.installEventFilter(self)
        window.stacked_widget.currentChanged.connect(self.attach_to_current_page)

    def attach_to_current_page(self, *_):
        mode = self.window.current_mode
        stack = self.window.stacked_widget
        if mode not in self.window._created_mode_pages or stack.currentIndex() != self.window.page_index_by_mode[mode]:
            return
        page = stack.currentWidget()
        if page not in self._page_mounts:
            self._page_mounts[page] = self._make_page_mount(mode, page)
        mount = self._page_mounts[page]
        if self.section.parentWidget() is not mount:
            mount.layout().addWidget(self.section)
            self.section.show()

    def _make_page_mount(self, mode, page):
        meta = self.window.page_meta.setdefault(mode, {})
        advanced = meta.get("advanced_group")
        inspector = self.window._grouped_inspectors.get(mode)
        if advanced is None and inspector is not None:
            panel = inspector.advanced_panel_layout()
            if panel is not None:
                return self._add_mount(panel)
        if advanced is None:
            content = page.widget() if isinstance(page, QScrollArea) else page
            layout = content.layout() or QVBoxLayout(content)
            title = UI_LABELS[self.window.current_language]["inspector_advanced"]
            advanced = CollapsibleGroupBox(title, content, collapsed=True)
            if inspector is not None:
                advanced.use_compact_header()
            enforce_inspector_font(advanced)
            index = layout.count()
            if index and layout.itemAt(index - 1).spacerItem() is not None:
                index -= 1
            layout.insertWidget(index, advanced)
            meta["advanced_group"] = advanced
        # The parent disclosure owns the mount's visibility. The Support
        # section can move between mounts without changing its checked state.
        mount = self._add_mount(advanced.layout())
        advanced.sync_collapsed_state()
        return mount

    @staticmethod
    def _add_mount(parent_layout):
        mount = QWidget()
        layout = QVBoxLayout(mount)
        layout.setContentsMargins(0, 0, 0, 0)
        parent_layout.addWidget(mount)
        return mount

    @staticmethod
    def _create_field(key):
        if key == "count":
            field = QSpinBox()
            field.setRange(0, MAX_SUPPORT_SITES)
            field.setSpecialValueText("Auto")
            field.setToolTip("Choose the number of supports. Auto uses the preferred spacing.")
            return field
        field = QDoubleSpinBox()
        field.setRange(0.01, 1000.)
        field.setDecimals(2)
        field.setSingleStep(0.1)
        field.setSuffix(" mm")
        field.setToolTip("Preferred value. The applied value is fitted to the specimen.")
        return field

    def eventFilter(self, obj, event):
        if obj is self.section:
            if event.type() == QEvent.Type.Hide:
                self.delete_button.setChecked(False)
                self._delete_press = None
            return False
        if obj is getattr(self.window, "preview_vtk_widget", None):
            return self._handle_viewport_event(obj, event)
        if event.type() == QEvent.Type.Wheel and not obj.hasFocus():
            event.ignore()
            return True
        return super().eventFilter(obj, event)

    def _handle_viewport_event(self, viewport, event):
        kind = event.type()
        if kind in (QEvent.Type.Hide, QEvent.Type.UngrabMouse):
            self._delete_press = None
        if kind == QEvent.Type.MouseMove:
            if self._delete_press is None:
                return False
            start, model = self._delete_press
            if start is not None and (event.position() - start).manhattanLength() >= QApplication.startDragDistance():
                self._delete_press = (None, model)
            return True
        if kind not in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease, QEvent.Type.MouseButtonDblClick):
            return False
        if event.button() != Qt.MouseButton.LeftButton:
            return False
        ctrl = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
        if kind != QEvent.Type.MouseButtonRelease:
            if self.delete_button.isChecked() and ctrl:
                self._delete_press = (event.position(), self.window.current_model)
                return True
            return False
        press, self._delete_press = self._delete_press, None
        if press is None:
            return False
        start, model = press
        if (start is not None and ctrl and self.delete_button.isChecked() and self.delete_button.isEnabled()
                and model is self.window.current_model
                and (event.position() - start).manhattanLength() < QApplication.startDragDistance()):
            self._delete_at(model, viewport._vtk_position(event))
        return True

    def _delete_at(self, model, position):
        from vtkmodules.vtkRenderingCore import vtkCellPicker

        renderer = self.window.plotter.renderer
        picker = vtkCellPicker()
        picker.SetTolerance(0.0005)
        if not picker.Pick(*position, 0, renderer):
            return
        actors = [getattr(self.window, "current_mesh_actor", None),
                  *(getattr(self.window, "current_region_mesh_actors", None) or ())]
        actor = picker.GetActor()
        if actor is None or actor not in actors or picker.GetCellId() < 0:
            return
        cell = picker.GetDataSet().GetCell(picker.GetCellId())
        points = cell.GetPoints()
        index = support_at_triangle(model, [points.GetPoint(i) for i in range(points.GetNumberOfPoints())])
        if index is not None:
            self._build_model(model, self.options(), lambda: remove_conical_support(model, index), deleting=True)

    def _section_toggled(self, expanded):
        if not expanded:
            self.delete_button.setChecked(False)
            self.message.clear()
            self.message.setToolTip("")
        self._sync_spacing_field()
        self.schedule()

    def _toggle_delete(self, enabled):
        if enabled:
            self.window.status.setText(self.delete_button.toolTip())

    def _sync_delete_button(self):
        model = self.window.current_model
        placement = editable_supports(model)
        preview = self.window.current_model_is_visual_preview
        available = self.section.isChecked() and not preview and placement is not None and len(placement.sites) > 0
        hint = DELETE_SUPPORT_PREVIEW_HINT if preview else DELETE_SUPPORT_HINT
        if hint != self.delete_button.toolTip():
            set_button_purpose(self.delete_button, hint)
        if not available:
            self.delete_button.setChecked(False)
        self.delete_button.setEnabled(available and not self.busy and self._matches(model))

    def _bind(self, key, widget):
        self.window.inputs[key] = widget
        self.window._bind_left_panel_state_save_widget(widget)

    def options(self):
        return {key: widget.value() for key, widget in self.fields.items()} if self.section.isChecked() else None

    def _sync_spacing_field(self):
        self.fields["spacing"].setEnabled(self.fields["count"].value() == 0)

    def schedule(self, *_):
        self._sync_delete_button()
        self.timer.start()

    def _matches(self, model):
        options = self.options()
        if model is None:
            return options is None
        if options is None:
            return SUPPORTS_KEY not in model.profile
        return model.profile.get(SUPPORT_REQUEST_KEY) == options

    def defer_export(self, action):
        """Keep export callbacks waiting for the latest support geometry."""
        if not self.busy and self._matches(self.window.current_model):
            return False
        self.waiting_exports.append(action)
        self.sync_model()
        return True

    def exports_edited_model(self):
        model = self.window.current_model
        return bool(model is not None and not self.window.current_model_is_visual_preview
                    and self.section.isChecked() and self._matches(model)
                    and (self._deleting_model is model or model.profile.get(DELETED_SUPPORT_COUNT_KEY)))

    def sync_model(self):
        model = self.window.current_model
        if model is None:
            if self.waiting_exports:
                self._failed("Generate a surface model before adding supports.")
            elif self.section.isChecked():
                self.message.setText("Generate a model to add supports.")
                self.message.setToolTip("")
            return
        if self.busy:
            return
        if self._matches(model):
            if self.section.isChecked():
                self._show_applied(model)
            self._flush_exports()
            return
        options = self.options()
        if not options:
            self._commit(support_source(model))
            self._flush_exports()
            return
        if (getattr(model, "beam_preview_geometry", None) is not None
                or getattr(model, "beam_lattice_geometry", None) is not None):
            # A beam-instance preview has no triangle surface to ray-test.
            self.window.run_generator(self.window.current_mode,
                                      preview=self.window.current_model_is_visual_preview)
            return
        self._build_model(model, options, lambda: add_conical_supports(model, options))

    def _build_model(self, model, options, task, *, deleting=False):
        self.busy = True
        self._deleting_model = model if deleting else None
        self._sync_delete_button()
        status = "Deleting support..." if deleting else "Building conical supports..."
        self.message.setText(status)
        self.message.setToolTip("")

        def done(result):
            if self.window.current_model is not model or self.options() != options:
                self._finish_task()
                self.schedule()
                return
            try:
                self._commit(result, preserve_camera=deleting)
            finally:
                self._finish_task()
            self._show_applied(result)
            self._flush_exports()

        started = self.window._start_background_task(
            "conical_supports", status, task, done, self._failed,
        )
        if not started:
            self._finish_task()

    def _commit(self, model, *, preserve_camera=False):
        self.window.current_model = model
        self.window.current_solid_mesh = None
        self.window.current_step_native_source = None
        self.window._render_current_model(self.window.current_mode,
                                          self.window.current_model_is_visual_preview,
                                          preserve_camera=preserve_camera)

    def _show_applied(self, model):
        actual = model.profile["support_count"]
        requested = model.profile[SUPPORT_REQUEST_KEY]["count"]
        deleted = model.profile.get(DELETED_SUPPORT_COUNT_KEY, 0)
        if deleted:
            self.message.setText(f"{actual} supports remaining. {deleted} deleted.")
        elif requested > actual:
            self.message.setText(f"{actual} of {requested} supports fit on the contact plane.")
        else:
            self.message.setText(f"{actual} supports applied.")
        applied = model.profile[SUPPORTS_KEY]
        self.message.setToolTip("\n".join(
            f"{field.accessibleName()}: {applied[key]:.4g} mm"
            for key, field in self.fields.items()
            if key != "count" and (key != "spacing" or actual > 1)
        ))

    def _failed(self, reason):
        self._finish_task()
        self.waiting_exports.clear()
        self.message.setText(reason)
        self.window.status.setText("Conical supports: " + reason)

    def _finish_task(self):
        self.busy = False
        self._deleting_model = None
        self._sync_delete_button()

    def _flush_exports(self):
        actions, self.waiting_exports = self.waiting_exports, []
        for action in actions:
            action()
