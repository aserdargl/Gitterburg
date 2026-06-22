from __future__ import annotations

from PySide6.QtCore import QLocale, Qt
from PySide6.QtGui import QDoubleValidator
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QSizePolicy, QWidget

from constants import C_BTN_BEIGE, C_BTN_GREEN


FDM_MODE = "FDM"
FDM_INPUT_PREFIX = "printing_fdm"
FDM_LABEL_WIDTH = 118
FDM_FIELD_WIDTH = 64
FDM_UNIT_WIDTH = 38
FDM_ROW_SPACING = 5
FDM_DOUBLE_DECIMALS = 3
FDM_ACTIONS_TOP_STRETCH = 1


class FdmPrintingPageMixin:
    """Builds the dedicated 3D Printing / FDM layer slicing page."""

    def _create_fdm_printing_page(self):
        scroll, _container, layout = self._make_scroll_page()
        scroll.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._add_fdm_header(layout)
        layout.addWidget(self._create_fdm_target_group())
        layout.addWidget(self._create_fdm_parameters_group())
        layout.addStretch(FDM_ACTIONS_TOP_STRETCH)
        layout.addWidget(self._create_fdm_actions_group())
        return scroll

    def _add_fdm_header(self, layout) -> None:
        title = QLabel(self.app.mode_titles[FDM_MODE])
        title.setProperty("role", "heading")
        self._keep_fdm_widget_compact(title)
        subtitle = QLabel(self._subtitle_for_mode(FDM_MODE))
        subtitle.setProperty("role", "subtle")
        subtitle.setWordWrap(True)
        self._keep_fdm_widget_compact(subtitle)
        layout.addWidget(title)
        layout.addWidget(subtitle)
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
        self._add_fdm_number(group.layout(), "mesh_size", "Mesh Size", 0.5, "mm", 0.05, 5.0)
        return self._register_fdm_group(group)

    def _create_fdm_actions_group(self):
        group = self._make_group("Actions")
        layout = group.layout()
        import_button = self._make_action_button("Import G-Code", C_BTN_GREEN)
        import_button.setFixedSize(112, 24)
        import_button.clicked.connect(self.app.import_gcode_for_fdm)
        solid_button = self._make_action_button("Solidify Layers", C_BTN_GREEN)
        solid_button.setFixedSize(112, 24)
        solid_button.clicked.connect(self.app.solidify_gcode_layers_for_fdm)
        apply_button = self._make_action_button("Apply", C_BTN_GREEN)
        apply_button.setFixedSize(112, 24)
        apply_button.clicked.connect(self.app.apply_fdm_printing_settings)
        export_button = self._make_action_button("Export STL", C_BTN_BEIGE)
        export_button.setFixedSize(112, 24)
        export_button.clicked.connect(self.app.save_current_stl)
        layout.addWidget(import_button, 0, Qt.AlignLeft)
        layout.addWidget(solid_button, 0, Qt.AlignLeft)
        layout.addWidget(apply_button, 0, Qt.AlignLeft)
        layout.addWidget(export_button, 0, Qt.AlignLeft)
        self.app.printing_import_gcode_button = import_button
        self.app.printing_solidify_gcode_button = solid_button
        self.app.printing_apply_button = apply_button
        self.app.printing_export_stl_button = export_button
        return self._register_fdm_group(group)

    def _add_fdm_layer_thickness(self, layout) -> None:
        self._add_fdm_number(layout, "layer_thickness", "Layer Thickness", 0.2, "mm", 0.02, 1.0)

    def _add_fdm_number(self, layout, name: str, label: str, default, unit: str, minimum: float, maximum: float) -> None:
        field = self._make_fdm_line_edit(default, minimum, maximum)
        row_widget, row = self._make_fdm_row()
        label_widget = self._make_fdm_label(label)
        unit_widget = self._make_fdm_unit(unit)
        row.addWidget(label_widget)
        row.addWidget(field)
        row.addWidget(unit_widget)
        row.addStretch()
        layout.addWidget(row_widget)
        self._store_fdm_input(name, field, label_widget, row_widget, unit_widget)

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

    def _store_fdm_input(self, name: str, widget, label, row_widget: QWidget, unit) -> None:
        key = self._fdm_key(name)
        self.app.inputs[key] = widget
        self.app.input_meta[key] = {"label": label, "unit": unit, "base_text": label.text(), "row": row_widget}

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
