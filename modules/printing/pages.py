from __future__ import annotations

from ui_components.command_button import configure_command_button
from ui_components.command_bar_constants import (
    COMMAND_BAR_SPACING, COMMAND_BUTTON_HEIGHT, COMMAND_DESTRUCTIVE, COMMAND_NEUTRAL, COMMAND_PRIMARY,
)
from ui_components.gui_slices import drain_slices
from ui_components.printing_section_resize import enable_printing_section_resize_steps
from modules.printing.catalog import FDM_GCODE_WORKFLOW

from PySide6.QtCore import QLocale, Qt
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
FDM_OVERRIDE_INPUT_NAMES = ("layer_thickness", "nozzle_diameter")
FDM_OVERRIDE_BUTTON_TEXT = "Edit"
FDM_OVERRIDE_BUTTON_WIDTH = 48
FDM_OVERRIDE_BUTTON_HEIGHT = 22
FDM_ACTION_BUTTON_WIDTH = STICKY_ACTION_BUTTON_WIDTH
FDM_ACTION_BUTTON_HEIGHT = ACTION_BUTTON_HEIGHT
FDM_IMPORT_BUTTON_WIDTH = 58
FDM_IMPORT_BUTTON_HEIGHT = 22


class FdmPrintingPageMixin:
    """Builds the FDM and SLA printing pages."""

    def _create_sla_printing_page(self, prepared_printers=None):
        return drain_slices(self._create_sla_printing_page_steps(prepared_printers))

    def _create_sla_printing_page_steps(self, prepared_printers=None):
        from ui_components.sla_plate_controls import SlaPlateControls
        from ui_components.sla_slicer_controls import SlaSlicerControls

        scroll, _container, layout = self._make_scroll_page()
        scroll.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        parameters = self._make_group("Printing Parameters")
        printer = self._make_group("Printer")
        plate = self._make_group("Build Plate")
        supports = self._make_group("Supports")
        yield
        yield from enable_printing_section_resize_steps("SLA", {"plate": plate})
        plate_layout = plate.content_layout()
        plate_controls = SlaPlateControls(plate_layout.parentWidget())
        import_button = self._make_printing_import_button(
            plate_controls._add_files, "Import specimen meshes to the SLA plate."
        )
        import_button.setAccessibleName("Import specimens to the SLA plate")
        title, subtitle = self._add_printing_header(layout, "SLA", import_button)
        sections = {"printer": printer, "plate": plate, "parameters": parameters, "supports": supports}
        self.app.page_meta["SLA"] = {
            "title": title, "subtitle": subtitle, "groups": list(sections.values()),
            "inspector_sections": sections,
        }
        yield from self._place_printing_sections(scroll, layout, "SLA", sections)
        yield from plate_controls.build_steps(self, scroll, plate_layout)
        plate_layout.insertWidget(0, plate_controls)
        yield
        controls = SlaSlicerControls(parameters)
        yield from controls.build_steps(
            self, plate_controls, printer.layout(), parameters.layout(), supports.layout(), prepared_printers,
        )
        self.app.sla_slicer_controls = controls
        for group in (parameters, supports):
            group.setChecked(False)
            yield
        objects = self.app.build_printing_objects_group(scroll.widget(), plate_controls.add_library_object)
        layout.addWidget(objects)
        layout.addStretch()
        yield from enable_printing_section_resize_steps("SLA", {
            "printer": printer, "parameters": parameters, "supports": supports, "objects": objects,
        })
        self.app.page_meta["SLA"]["inspector_footer"] = objects
        return scroll

    def _create_fdm_printing_page(self):
        return drain_slices(self._create_fdm_printing_page_steps())

    def _create_fdm_printing_page_steps(self):
        scroll, _container, layout = self._make_scroll_page()
        scroll.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._add_fdm_header(layout)
        yield
        parameters = self._create_fdm_parameters_group()
        printer = self._register_fdm_group(self._make_group("Printer"))
        plate = self._register_fdm_group(self._make_group("Build Plate"))
        supports = self._register_fdm_group(self._make_group("Supports"))
        self.app.fdm_actions_group = self._create_fdm_actions_group()
        yield
        sections = {"printer": printer, "plate": plate, "parameters": parameters, "supports": supports}
        self.app.page_meta[FDM_MODE]["inspector_sections"] = sections
        yield from enable_printing_section_resize_steps(FDM_MODE, {"plate": plate})
        yield from self._place_printing_sections(scroll, layout, FDM_MODE, sections)
        controls = yield from self._create_fdm_slicer_control_steps(scroll, printer, plate, parameters, supports)
        plate.content_layout().addWidget(controls)
        controls.plate_group = plate
        supports.setChecked(False)
        controls.set_workflow(self.app.navigation_builder.fdm_workflow == FDM_GCODE_WORKFLOW)
        yield
        objects = self.app.build_printing_objects_group(
            scroll.widget(), controls.open_library_object,
        )
        layout.addWidget(objects)
        layout.addStretch()
        yield from enable_printing_section_resize_steps(FDM_MODE, {
            "printer": printer, "parameters": parameters, "supports": supports, "objects": objects,
        })
        self.app.page_meta[FDM_MODE]["inspector_footer"] = objects
        self.app.mesh_command_slot.addWidget(self.app.fdm_actions_group, 0, 0, Qt.AlignmentFlag.AlignLeft)
        return scroll

    def _place_printing_sections(self, page, layout, mode, sections):
        for group in sections.values():
            if mode == "SLA":
                self._keep_printing_widget_compact(group)
            layout.addWidget(group)
            yield
        if getattr(self, "_incremental_page_build", False):
            yield from self.group_empty_inspector_steps(mode, page)

    def _add_fdm_header(self, layout) -> None:
        import_button = self._make_printing_import_button(
            self.app.import_file_for_fdm, "Import a model for slicing or open existing G-code."
        )
        title, subtitle = self._add_printing_header(layout, FDM_MODE, import_button)
        self.app.printing_import_button = import_button
        self.app.page_meta[FDM_MODE] = {"title": title, "subtitle": subtitle, "groups": []}

    def _add_printing_header(self, layout, mode, import_button):
        title, subtitle = self._add_mode_page_header(
            layout,
            mode,
            self._subtitle_for_mode(mode),
            trailing_title_widgets=(import_button,),
        )
        self._keep_printing_widget_compact(title)
        self._keep_printing_widget_compact(subtitle)
        return title, subtitle

    def _create_fdm_parameters_group(self):
        group = self._make_group("Printing Parameters")
        self._add_fdm_layer_thickness(group.layout())
        self._add_fdm_number(group.layout(), "nozzle_diameter", "Nozzle Diameter", 0.4, "mm", 0.1, 2.0)
        self._add_fdm_number(group.layout(), FDM_MESH_SIZE_INPUT_NAME, "Mesh Size", 0.5, "mm", 0.05, 5.0)
        return self._register_fdm_group(group)

    def _create_fdm_slicer_control_steps(self, page, printer, plate, parameters, supports):
        from ui_components.orca_slicer_controls import OrcaSlicerControls

        yield
        slice_button = self._make_action_button("Slice", C_BTN_GREEN)
        configure_command_button(slice_button, role=COMMAND_PRIMARY, bottom=True)
        slice_button.setParent(self.app.fdm_actions_group)
        slice_button.hide()
        controls = OrcaSlicerControls(plate.content_layout().parentWidget())
        yield from controls.build_steps(self, slice_button, page, printer, parameters.layout(), supports.layout())
        self.app.orca_slicer_controls = controls
        return controls

    def _create_fdm_actions_group(self):
        # Keep the command group a child widget while the FDM page is being built.
        group = QWidget(self.app.mesh_command_slot.parentWidget())
        group.hide()
        layout = QHBoxLayout(group)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(COMMAND_BAR_SPACING)
        # Keep the registered field and toggle (and their persistence bindings).
        meta = self.app.input_meta["printing_fdm_mesh_size"]
        field = self.app.inputs["printing_fdm_mesh_size"]
        meta["row"].hide()
        auto = meta["auto"]
        field.setFixedHeight(COMMAND_BUTTON_HEIGHT)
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

    def _make_printing_import_button(self, callback, tooltip) -> QPushButton:
        """Create the compact import action beside the printing mode title."""
        button = QPushButton("Import")
        button.setFixedSize(FDM_IMPORT_BUTTON_WIDTH, FDM_IMPORT_BUTTON_HEIGHT)
        button.setProperty("_gitterburg_keep_button_size", True)
        button.setToolTip(tooltip)
        set_button_family(button, ButtonFamily.NEUTRAL_ACTION)
        from ui_components.workbench_styles import command_button_style
        button.setStyleSheet(command_button_style("neutral"))
        button.clicked.connect(callback)
        return button

    def _add_printing_form_row(self, layout, text, field, *, control=None):
        row = QHBoxLayout()
        row.setSpacing(FDM_ROW_SPACING)
        label = self._make_fdm_label(text)
        label.setBuddy(field)
        row.addWidget(label)
        row.addWidget(field if control is None else control)
        row.addStretch()
        layout.addLayout(row)

    def _add_fdm_layer_thickness(self, layout) -> None:
        self._add_fdm_number(layout, "layer_thickness", "Layer Thickness", 0.2, "mm", 0.02, 1.0)

    def _add_fdm_number(self, layout, name: str, label: str, default, unit: str, minimum: float, maximum: float) -> None:
        field = self._make_fdm_line_edit(default, minimum, maximum)
        row_widget, row = self._make_fdm_row()
        label_widget = self._make_fdm_label(label)
        unit_widget = QLabel(unit) if name == FDM_MESH_SIZE_INPUT_NAME else self._make_fdm_unit(unit)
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
        button.setToolTip("Use the current model size to choose FDM mesh spacing.")
        configure_command_button(button, width=76, bottom=True)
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
        self._keep_printing_widget_compact(group)
        return group

    @staticmethod
    def _fdm_key(name: str) -> str:
        return f"{FDM_INPUT_PREFIX}_{name}"

    @staticmethod
    def _keep_printing_widget_compact(widget: QWidget) -> None:
        widget.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
