"""Shared support toggle, persistent settings and reversible model updates."""

from dataclasses import asdict

from PySide6.QtCore import QObject, QTimer, Qt
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QLabel,
    QPushButton, QVBoxLayout,
)

from services.conical_supports import SUPPORTS_KEY, SupportSettings, add_conical_supports, support_source
from services.window_size_state import bind_window_size_state
from ui_components.command_button import configure_command_button
from ui_components.command_bar_constants import COMMAND_SWITCH
from ui_components.datenburg_theme import datenburg_stylesheet


class ConicalSupportControls(QObject):
    def __init__(self, window, layout):
        super().__init__(window)
        self.window = window
        self.busy = False
        self.waiting_exports = []
        self.button = QPushButton("Supports")
        self.button.setObjectName("ConicalSupportsToggle")
        self.button.setCheckable(True)
        configure_command_button(self.button, 78, role=COMMAND_SWITCH)
        self.button.setToolTip("Automatic conical supports. Right-click to reopen settings.")
        self.button.setAccessibleName("Conical print supports")
        self.button.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.button.customContextMenuRequested.connect(lambda _: self.show_settings())
        layout.addWidget(self.button)
        self.dialog = QDialog(window)
        self.dialog.setWindowTitle("Conical supports")
        self.dialog.setStyleSheet(datenburg_stylesheet())
        self.dialog.setMinimumSize(340, 300)
        self.dialog.resize(370, 310)
        bind_window_size_state(self.dialog, "conical_support_settings")
        body = QVBoxLayout(self.dialog)
        # A plain form shares the application's numeric control styles.
        form = QFormLayout()
        body.addLayout(form)
        self.fields = {}
        labels = {"height": "Lift height", "base_diameter": "Base diameter",
                  "tip_diameter": "Contact diameter", "spacing": "Support spacing",
                  "embed": "Contact depth"}
        for key, default in asdict(SupportSettings()).items():
            field = QDoubleSpinBox()
            field.setRange(0.01, 1000.)
            field.setDecimals(2)
            field.setSingleStep(0.1)
            field.setSuffix(" mm")
            field.setValue(default)
            field.setAccessibleName(labels[key])
            field.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            field.installEventFilter(self)
            form.addRow(labels[key], field)
            self.fields[key] = field
            self._bind(f"{SUPPORTS_KEY}_{key}", field)
            field.valueChanged.connect(self.schedule)
        note = QLabel("Supports are applied automatically. Export as STL or 3MF.\n"
                      "Density and porosity describe the original specimen.")
        note.setWordWrap(True)
        body.addWidget(note)
        self.message = QLabel()
        self.message.setWordWrap(True)
        body.addWidget(self.message)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Apply | QDialogButtonBox.StandardButton.Close)
        buttons.button(QDialogButtonBox.StandardButton.Apply).clicked.connect(self.sync_model)
        buttons.rejected.connect(self.dialog.hide)
        body.addWidget(buttons)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(350)
        self.timer.timeout.connect(self.sync_model)
        self._bind(f"{SUPPORTS_KEY}_enabled", self.button)
        self.button.toggled.connect(self._toggle)
        self.button.clicked.connect(lambda checked: self.show_settings() if checked else None)
        self._toggle(False)

    def eventFilter(self, obj, event):
        from PySide6.QtCore import QEvent

        if event.type() == QEvent.Type.Wheel and not obj.hasFocus():
            event.ignore()
            return True
        return super().eventFilter(obj, event)

    def _bind(self, key, widget):
        self.window.inputs[key] = widget
        self.window._bind_left_panel_state_save_widget(widget)

    def options(self):
        return {key: widget.value() for key, widget in self.fields.items()} if self.button.isChecked() else None

    def _toggle(self, enabled):
        for field in self.fields.values():
            field.setEnabled(enabled)
        if not enabled:
            self.dialog.hide()
        self.schedule()

    def show_settings(self):
        self.dialog.show()
        self.dialog.raise_()
        self.dialog.activateWindow()

    def schedule(self, *_):
        self.timer.start()

    def _matches(self, model):
        return (model.profile.get(SUPPORTS_KEY) if model is not None else None) == self.options()

    def defer_export(self, action):
        """Keep export callbacks waiting for the latest support geometry."""
        if self._matches(self.window.current_model):
            return False
        self.waiting_exports.append(action)
        self.sync_model()
        return True

    def sync_model(self):
        model = self.window.current_model
        if model is None:
            if self.waiting_exports:
                self._failed("Generate a surface model before adding supports.")
            elif self.button.isChecked():
                self.message.setText("Generate a model to add supports.")
            return
        if self.busy:
            return
        if self._matches(model):
            if self.button.isChecked():
                self.message.setText(f"{model.profile['support_count']} supports applied.")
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
        try:
            SupportSettings(**options).validate()
        except ValueError as error:
            self._failed(str(error))
            return
        self.busy = True
        self.message.setText("Building supports...")

        def done(result):
            self.busy = False
            if self.window.current_model is not model or self.options() != options:
                self.schedule()
                return
            self._commit(result)
            self.message.setText(f"{result.profile['support_count']} supports applied.")
            self._flush_exports()

        started = self.window._start_background_task(
            "conical_supports", "Building conical supports...",
            lambda: add_conical_supports(model, options), done, self._failed,
        )
        if not started:
            self.busy = False

    def _commit(self, model):
        self.window.current_model = model
        self.window.current_solid_mesh = None
        self.window.current_step_native_source = None
        self.window._render_current_model(self.window.current_mode,
                                          self.window.current_model_is_visual_preview)

    def _failed(self, reason):
        self.busy = False
        self.waiting_exports.clear()
        self.message.setText(reason)
        self.window.status.setText("Conical supports: " + reason)

    def _flush_exports(self):
        actions, self.waiting_exports = self.waiting_exports, []
        for action in actions:
            action()
