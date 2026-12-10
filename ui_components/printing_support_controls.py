"""Support editing controls shared by the FDM and SLA build plates."""

from PySide6.QtCore import QSignalBlocker
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import QCheckBox, QColorDialog, QHBoxLayout, QVBoxLayout, QWidget

from constants import C_BTN_BEIGE
from services.conical_supports import MAX_SUPPORT_SITES, SupportSettings
from ui_components.command_bar_constants import COMMAND_SWITCH
from ui_components.command_button import configure_command_button
from ui_components.form_controls import with_stepper_unit
from ui_components.numeric_stepper import NumericStepper


class PrintingSupportControls:
    def _build_support_control_steps(self, builder, layout, plate, settings):
        self.support_plate = plate
        content = QWidget()
        layout.addWidget(content)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)
        self.support = builder._make_combo([])
        self.support.setFixedWidth(190)
        self.support.setAccessibleName("Support")
        self.support.setToolTip("On builds visible supports for each plate specimen. Use profile keeps the slicer's support settings.")
        for label, value in (("Use profile", "profile"), ("On", "1"), ("Off", "0")):
            self.support.addItem(label, value)
        self.support.setCurrentIndex(max(0, self.support.findData(settings.value("supports", "0", str))))
        builder._add_printing_form_row(layout, "Support", self.support)
        yield
        self.support_fields = {}
        self.support_parameters = QWidget()
        form = QVBoxLayout(self.support_parameters)
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(5)
        orbit = plate.view.orbit
        self.support_look = builder._make_action_button("Look", C_BTN_BEIGE)
        configure_command_button(self.support_look, width=68, role=COMMAND_SWITCH)
        self.support_look.setCheckable(True)
        self.support_look.setToolTip("Look at the build plate from below. Moving the camera ends this view.")
        self.support_look.toggled.connect(plate.set_support_look)
        orbit.support_look_changed.connect(self.support_look.setChecked)
        defaults = SupportSettings()
        for key, label in (("count", "Support Count"), ("height", "Lift Height"), ("spacing", "Support Spacing")):
            if key == "count":
                field = NumericStepper(0, MAX_SUPPORT_SITES, 0, 1)
                field.setSpecialValueText("Auto")
                field.setToolTip("Choose the number per specimen. Auto uses the preferred spacing.")
                control = QWidget()
                count_row = QHBoxLayout(control)
                count_row.setContentsMargins(0, 0, 0, 0)
                count_row.setSpacing(5)
                count_row.addWidget(field)
                count_row.addWidget(self.support_look)
            else:
                field = NumericStepper(0.01, 1000, 2, 0.1)
                control = with_stepper_unit(field, "mm")
            field.setFixedWidth(76)
            field.setAccessibleName(label)
            field.setValue(settings.value(f"support_{key}", getattr(defaults, key), float))
            field.valueChanged.connect(self._support_changed)
            self.support_fields[key] = field
            builder._add_printing_form_row(form, label, field, control=control)
            yield
        self.pick_support = builder._make_action_button("Pick Support", C_BTN_BEIGE)
        configure_command_button(self.pick_support, width=110, role=COMMAND_SWITCH)
        self.pick_support.setCheckable(True)
        self.pick_support.setToolTip("From below, click the surface to add a support or a marker to remove it. Left-drag to orbit.")
        self.pick_support.toggled.connect(self.support_plate.set_support_picking)
        support_actions = QHBoxLayout()
        island_supports = builder._make_action_button("Auto Support", C_BTN_BEIGE)
        configure_command_button(island_supports, width=116)
        island_supports.setToolTip(
            "Add a center support to each surface in the selection band. "
            "Long, narrow surfaces get extra supports at the Support Spacing interval."
        )
        island_supports.clicked.connect(self._add_island_supports)
        support_actions.addWidget(island_supports)
        support_actions.addWidget(self.pick_support)
        self.support_color = builder._make_action_button("Color", C_BTN_BEIGE)
        configure_command_button(self.support_color, width=82)
        self.support_color.setToolTip("Set the 3D preview color of all plate supports.")
        self.support_color.clicked.connect(self._choose_support_color)
        support_actions.addWidget(self.support_color)
        support_actions.addStretch()
        form.addLayout(support_actions)
        yield
        self.lowest_surface_only = QCheckBox("Lowest Surface Only")
        self.lowest_surface_only.setToolTip(
            "Limit support picking to a 0.1 mm band measured from each model's lowest material surface."
        )
        self.lowest_surface_only.setChecked(settings.value("lowest_support_surface_only", False, bool))
        island_supports.setEnabled(self.lowest_surface_only.isChecked())
        self.lowest_surface_only.toggled.connect(island_supports.setEnabled)
        orbit.set_lowest_surface_only(self.lowest_surface_only.isChecked())
        self.lowest_surface_only.toggled.connect(orbit.set_lowest_surface_only)
        self.lowest_surface_only.toggled.connect(lambda enabled: settings.setValue("lowest_support_surface_only", enabled))
        self.support_surface_offset = NumericStepper(0, 2000, 2, 0.1)
        self.support_surface_offset.setFixedWidth(76)
        self.support_surface_offset.setAccessibleName("Support surface offset (mm)")
        self.support_surface_offset.setToolTip("Raise the support selection band above each model's lowest material surface.")
        self.support_surface_offset.setValue(settings.value("support_surface_offset", 0.0, float))
        self.support_surface_offset.setEnabled(self.lowest_surface_only.isChecked())
        orbit.set_support_surface_offset(self.support_surface_offset.value())
        self.support_surface_offset.valueChanged.connect(orbit.set_support_surface_offset)
        self.support_surface_offset.valueChanged.connect(lambda offset: settings.setValue("support_surface_offset", offset))
        self.lowest_surface_only.toggled.connect(self.support_surface_offset.setEnabled)
        surface_row = QHBoxLayout()
        surface_row.setSpacing(5)
        surface_row.addWidget(self.lowest_surface_only)
        surface_row.addWidget(with_stepper_unit(self.support_surface_offset, "mm"))
        surface_row.addStretch()
        form.addLayout(surface_row)
        color = QColor(settings.value("support_color", self.support_plate.view.orbit.support_color.name(), str))
        if color.isValid():
            self._set_support_color(color)
        layout.addWidget(self.support_parameters)
        self.support.currentIndexChanged.connect(self._support_changed)

    def _add_island_supports(self):
        self.pick_support.setChecked(True)
        self.support_plate.add_supports_to_surface_islands()

    def _support_defaults(self):
        return {
            "supports": self.support.currentData(),
            "support_color": self.support_plate.view.orbit.support_color.name(),
            **{f"support_{key}": field.value() for key, field in self.support_fields.items()},
        }

    def _bind_support_profile(self):
        for key, field in self.support_fields.items():
            field.valueChanged.connect(lambda value, key=key: self.parameter_profiles.record(f"support_{key}", value))
        self.support.currentIndexChanged.connect(
            lambda: self.parameter_profiles.record("supports", self.support.currentData())
        )

    def _restore_support_profile(self, values):
        for key, field in self.support_fields.items():
            with QSignalBlocker(field):
                field.setValue(values[f"support_{key}"])
        with QSignalBlocker(self.support):
            self.support.setCurrentIndex(max(0, self.support.findData(values["supports"])))
        self._set_support_color(QColor(values["support_color"]))
        self._apply_support_settings()

    def _choose_support_color(self):
        orbit = self.support_plate.view.orbit
        color = QColorDialog.getColor(orbit.support_color, self, "Support Color", QColorDialog.ColorDialogOption.DontUseNativeDialog)
        if color.isValid():
            self.parameter_profiles.record("support_color", color.name())
            self._set_support_color(color)

    def _set_support_color(self, color):
        orbit = self.support_plate.view.orbit
        orbit.support_color = color
        swatch = QPixmap(12, 12)
        swatch.fill(color)
        self.support_color.setIcon(QIcon(swatch))
        orbit.update()

    def _apply_support_settings(self):
        enabled = self.support.currentData() == "1"
        count = int(self.support_fields["count"].value())
        if not enabled:
            self.pick_support.setChecked(False)
            self.support_look.setChecked(False)
        self.support_parameters.setVisible(enabled)
        self.support_fields["spacing"].setEnabled(count == 0)
        settings = SupportSettings(
            count=count,
            height=self.support_fields["height"].value(),
            spacing=self.support_fields["spacing"].value(),
        )
        self.support_plate.set_support_settings(settings if enabled else None)

    def _support_changed(self):
        self._apply_support_settings()
        if self.support_plate.has_specimens():
            self.support_plate.show_plate(reset_camera=False)
