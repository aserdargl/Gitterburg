from __future__ import annotations

from ui_components.command_button import configure_command_button
from ui_components.command_bar_constants import COMMAND_NEUTRAL, COMMAND_PRIMARY, COMMAND_DESTRUCTIVE

from PySide6.QtCore import QLocale
from PySide6.QtGui import QDoubleValidator
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QPushButton, QSizePolicy, QWidget

from constants import ACTION_BUTTON_HEIGHT, C_BTN_BEIGE, C_BTN_GREEN, C_BTN_RED, STICKY_ACTION_BUTTON_WIDTH
from ui_components.button_styles import ButtonFamily, set_button_family


FDM_MODE = "FDM"
FDM_INPUT_PREFIX = "printing_fdm"
FDM_LABEL_WIDTH = 118
FDM_FIELD_WIDTH = 64
FDM_UNIT_WIDTH = 38
FDM_ROW_SPACING = 5
FDM_DOUBLE_DECIMALS = 3
FDM_MESH_SIZE_INPUT_NAME = "mesh_size"
FDM_AUTO_MESH_BUTTON_TEXT = "Auto Mesh"
FDM_AUTO_MESH_BUTTON_WIDTH = 82
FDM_AUTO_MESH_BUTTON_HEIGHT = 22
FDM_OVERRIDE_INPUT_NAMES = ("layer_thickness", "nozzle_diameter")
FDM_OVERRIDE_BUTTON_TEXT = "Edit"
FDM_OVERRIDE_BUTTON_WIDTH = 48
FDM_OVERRIDE_BUTTON_HEIGHT = 22
FDM_ACTIONS_SPACING = 5
FDM_ACTION_BUTTON_WIDTH = STICKY_ACTION_BUTTON_WIDTH
FDM_ACTION_BUTTON_HEIGHT = ACTION_BUTTON_HEIGHT
FDM_IMPORT_BUTTON_WIDTH = 58
FDM_IMPORT_BUTTON_HEIGHT = 22


class FdmPrintingPageMixin:
    """Builds the dedicated 3D Printing / FDM layer slicing page."""

    def _create_fdm_printing_page(self):
        scroll, _container, layout = self._make_scroll_page()
        scroll.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._add_fdm_header(layout)
        target = self._create_fdm_target_group()
        parameters = self._create_fdm_parameters_group()
        layout.addWidget(target)
        layout.addWidget(parameters)
        self.app.page_meta[FDM_MODE]["inspector_sections"] = {"target": target, "parameters": parameters}
        layout.addStretch()
        self.app.fdm_actions_group = self._create_fdm_actions_group()
        command_layout = self.app.feature_workbench.command_bar.layout()
        command_layout.insertWidget(command_layout.indexOf(self.app.generation_actions_group) + 1, self.app.fdm_actions_group)
        return scroll

    def _add_fdm_header(self, layout) -> None:
        import_button = self._make_fdm_import_button()
        title, subtitle = self._add_mode_page_header(
            layout,
            FDM_MODE,
            self._subtitle_for_mode(FDM_MODE),
            trailing_title_widgets=(import_button,),
        )
        self._keep_fdm_widget_compact(title)
        self._keep_fdm_widget_compact(subtitle)
        self.app.printing_import_gcode_button = import_button
        self.app.page_meta[FDM_MODE] = {"title": title, "subtitle": subtitle, "groups": []}

    def _create_fdm_target_group(self):
        group = self._make_group("Target Model")
        layout = group.layout()
        target = QLabel("Current Target: None")
        target.setWordWrap(True)
        target.setProperty("role", "subtle")
        layout.addWidget(target)
        self.app.printing_target_summary_label = target
        if hasattr(self.app, "_refresh_fdm_target_summary"):
            self.app._refresh_fdm_target_summary()
        return self._register_fdm_group(group)

    def _create_fdm_parameters_group(self):
        group = self._make_group("Printing Parameters")
        self._add_fdm_layer_thickness(group.layout())
        self._add_fdm_number(group.layout(), "nozzle_diameter", "Nozzle Diameter", 0.4, "mm", 0.1, 2.0)
        self._add_fdm_number(group.layout(), FDM_MESH_SIZE_INPUT_NAME, "Mesh Size", 0.5, "mm", 0.05, 5.0)
        return self._register_fdm_group(group)

    def _create_fdm_actions_group(self):
        group = QWidget()
        layout = QHBoxLayout(group)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(FDM_ACTIONS_SPACING)
        # Keep the registered field and toggle (and their persistence bindings).
        meta = self.app.input_meta["printing_fdm_mesh_size"]
        field = self.app.inputs["printing_fdm_mesh_size"]
        meta["row"].hide()
        auto = meta["auto"]
        configure_command_button(auto, width=76)
        layout.addWidget(auto)
        layout.addWidget(field)
        layout.addWidget(meta["unit"])
        self.app.printing_generate_button = self.app.sticky_generate_btn
        # Retain callable compatibility controls without a second visible action row.
        export_button = self._make_fdm_action_button("Export", C_BTN_BEIGE)
        export_button.clicked.connect(self.app.save_current_surface_mesh)
        stop_button = self._make_fdm_action_button("Stop", C_BTN_RED)
        stop_button.clicked.connect(self.app.stop_fdm_printing_operation)
        for button in (export_button, stop_button):
            button.setParent(group)
            button.hide()
        self.app.printing_export_stl_button = export_button
        self.app.printing_stop_button = stop_button
        return self._register_fdm_group(group)

    def _make_fdm_action_button(self, text: str, color: str):
        button = self._make_action_button(text, color)
        role = {C_BTN_GREEN: COMMAND_PRIMARY, C_BTN_RED: COMMAND_DESTRUCTIVE}.get(color, COMMAND_NEUTRAL)
        configure_command_button(button, role=role)
        return button

    def _make_fdm_import_button(self) -> QPushButton:
        """Create the compact G-Code import action beside the FDM title."""
        button = QPushButton("Import")
        button.setFixedSize(FDM_IMPORT_BUTTON_WIDTH, FDM_IMPORT_BUTTON_HEIGHT)
        button.setProperty("_gitterburg_keep_button_size", True)
        button.setToolTip("Import G-Code")
        set_button_family(button, ButtonFamily.NEUTRAL_ACTION)
        from ui_components.workbench_styles import command_button_style
        button.setStyleSheet(command_button_style("neutral"))
        button.clicked.connect(self.app.import_gcode_for_fdm)
        return button

    def _add_fdm_layer_thickness(self, layout) -> None:
        self._add_fdm_number(layout, "layer_thickness", "Layer Thickness", 0.2, "mm", 0.02, 1.0)

    def _add_fdm_number(self, layout, name: str, label: str, default, unit: str, minimum: float, maximum: float) -> None:
        field = self._make_fdm_line_edit(default, minimum, maximum)
        row_widget, row = self._make_fdm_row()
        label_widget = self._make_fdm_label(label)
        unit_widget = self._make_fdm_unit(unit)
        auto_button = self._make_fdm_auto_mesh_button(name)
        override_button = self._make_fdm_override_button(name)
        row.addWidget(label_widget)
        if auto_button is not None:
            row.addWidget(auto_button)
        row.addWidget(field)
        row.addWidget(unit_widget)
        if override_button is not None:
            row.addWidget(override_button)
        row.addStretch()
        layout.addWidget(row_widget)
        self._store_fdm_input(name, field, label_widget, row_widget, unit_widget, auto_button, override_button)
        self._sync_initial_fdm_auto_mesh(name)

    def _make_fdm_row(self) -> tuple[QWidget, QHBoxLayout]:
        row_widget = QWidget()
        row = QHBoxLayout(row_widget)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(FDM_ROW_SPACING)
        return row_widget, row

    def _make_fdm_line_edit(self, default: float, minimum: float, maximum: float) -> QLineEdit:
        field = QLineEdit(str(default))
        field.setFixedWidth(FDM_FIELD_WIDTH)
        validator = QDoubleValidator(minimum, maximum, FDM_DOUBLE_DECIMALS)
        validator.setLocale(QLocale(QLocale.C))
        field.setValidator(validator)
        field.setStyleSheet(self.app._global_line_edit_style())
        return field

    def _make_fdm_label(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setFixedWidth(FDM_LABEL_WIDTH)
        return label

    def _make_fdm_unit(self, text: str) -> QLabel:
        unit = QLabel(text)
        unit.setFixedWidth(FDM_UNIT_WIDTH)
        return unit

    def _make_fdm_auto_mesh_button(self, name: str):
        if name != FDM_MESH_SIZE_INPUT_NAME:
            return None
        button = QPushButton(FDM_AUTO_MESH_BUTTON_TEXT)
        button.setCheckable(True)
        button.setFixedSize(FDM_AUTO_MESH_BUTTON_WIDTH, FDM_AUTO_MESH_BUTTON_HEIGHT)
        button.setToolTip("Use the target model size to choose FDM mesh spacing.")
        button.toggled.connect(self.app._on_fdm_mesh_auto_toggled)
        return button

    def _make_fdm_override_button(self, name: str):
        if name not in FDM_OVERRIDE_INPUT_NAMES:
            return None
        button = QPushButton(FDM_OVERRIDE_BUTTON_TEXT)
        button.setFixedSize(FDM_OVERRIDE_BUTTON_WIDTH, FDM_OVERRIDE_BUTTON_HEIGHT)
        button.setToolTip("Value read from G-code. Click to edit manually.")
        button.setVisible(False)
        button.clicked.connect(lambda _checked=False, target=name: self.app._on_fdm_override_clicked(target))
        return button

    def _store_fdm_input(self, name: str, widget, label, row_widget: QWidget, unit, auto_button=None, override_button=None) -> None:
        key = self._fdm_key(name)
        self.app.inputs[key] = widget
        self.app.input_meta[key] = {"label": label, "unit": unit, "base_text": label.text(), "row": row_widget}
        if auto_button is not None:
            self.app.input_meta[key]["auto"] = auto_button
        if override_button is not None:
            self.app.input_meta[key]["override"] = override_button

    def _sync_initial_fdm_auto_mesh(self, name: str) -> None:
        if name != FDM_MESH_SIZE_INPUT_NAME or not hasattr(self.app, "_on_fdm_mesh_auto_toggled"):
            return
        button = self.app.input_meta[self._fdm_key(name)].get("auto")
        if button is not None:
            button.setChecked(True)

    def _register_fdm_group(self, group):
        self.app.page_meta[FDM_MODE]["groups"].append(group)
        self._keep_fdm_widget_compact(group)
        return group

    @staticmethod
    def _fdm_key(name: str) -> str:
        return f"{FDM_INPUT_PREFIX}_{name}"

    @staticmethod
    def _keep_fdm_widget_compact(widget: QWidget) -> None:
        widget.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
