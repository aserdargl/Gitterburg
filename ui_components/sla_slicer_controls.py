"""Printer profile selection and background slicing for the SLA page."""

from dataclasses import asdict, replace
import json
from pathlib import Path
import re

from PySide6.QtCore import QSettings, QSignalBlocker
from PySide6.QtWidgets import QFileDialog, QLineEdit, QWidget

from constants import FILE_DIALOG_SAVE_HISTORY_KEY
from services.app_data_paths import app_data_file
from services.file_dialog_history import remember_file_path, resolve_dialog_start_path
from services.sla_slicer import (
    SlaProfile, find_prusa_executable, find_uvtools_executable, load_bundled_sla_profiles, load_sla_profile,
    slice_plate_with_prusa, slice_with_prusa,
)
from ui_components.export_notification import show_export_notification
from ui_components.form_controls import with_stepper_unit
from ui_components.numeric_stepper import NumericStepper
from ui_components.printing_parameter_profiles import PrintingParameterProfiles
from ui_components.printing_support_controls import PrintingSupportControls


class _PrintValueStepper(NumericStepper):
    display_decimals = -1

    def set_display_decimals(self, places):
        self.display_decimals = places
        self.setValue(self.value())

    def textFromValue(self, value):
        if self.display_decimals < 0:
            return super().textFromValue(value)
        return f"{value:.{self.display_decimals}f}"

    def valueFromText(self, text):
        # An unchanged rounded display must not replace the stored value on focus loss.
        if self.display_decimals >= 0 and text.strip() == self.textFromValue(self.value()):
            return self.value()
        return super().valueFromText(text)


class SlaSlicerControls(QWidget, PrintingSupportControls):
    def build_steps(self, builder, plate, printer_layout, parameters_layout, supports_layout, prepared_printers=None):
        self.hide()
        self.app = builder.app
        self.plate = plate
        self.plate_group = plate.parentWidget()
        self.settings = QSettings(str(app_data_file("sla_slicer.ini", create_parent=False)), QSettings.Format.IniFormat)
        spacing_defaults = self.plate.spacing_defaults(self.settings)
        self.plate.view.bind_resolution_preference(self.settings)
        if prepared_printers is None:
            self.executable = find_prusa_executable(self.settings.value("executable", "", str))
            bundled_profiles = None
        else:
            self.executable, bundled_profiles = prepared_printers
        self.profile_path = None
        self.profile = None
        self.bundled_profiles = {}
        self.printer = builder._make_combo([])
        self.printer.setFixedWidth(190)
        self.printer.setProperty("popupTextPadding", 52)
        self.printer.setAccessibleName("Printer Model")
        self.printer_group = printer_layout.parentWidget()
        self.parameters_group = parameters_layout.parentWidget()
        self.supports_group = supports_layout.parentWidget()
        builder._add_printing_form_row(printer_layout, "Printer Model", self.printer)
        self.printer.currentIndexChanged.connect(self._printer_changed)
        self.printer.currentIndexChanged.connect(self._remember_printer)

        self.profile_field = self._add_path_row(builder, printer_layout, "Output Format")
        self.profile_field.setPlaceholderText(
            "Select a printer above" if self.executable else "SLA engine unavailable",
        )
        yield
        self.print_fields = {}
        self._profile_values = {}
        for key, label, unit, maximum, decimals, step in (
            ("layer_height", "Layer Thickness", "mm", 10, 4, 0.01),
            ("exposure_time", "Exposure Time", "s", 10000, 3, 0.1),
            ("initial_exposure_time", "Initial Exposure", "s", 10000, 3, 0.1),
        ):
            field = _PrintValueStepper(0, maximum, decimals, step)
            field.setFixedWidth(76)
            field.setAccessibleName(label)
            field.setSpecialValueText("Profile")
            field.setToolTip("Use Profile to apply the selected SLA profile's value.")
            self.print_fields[key] = field
            builder._add_printing_form_row(parameters_layout, label, field, control=with_stepper_unit(field, unit))
            yield
        self.decimal = NumericStepper(-1, 4, 0, 1)
        self.decimal.setFixedWidth(76)
        self.decimal.setAccessibleName("Decimal")
        self.decimal.setSpecialValueText("Default")
        self.decimal.setToolTip("Decimal places displayed in the printing fields. Default uses each field's original format.")
        self.decimal.setValue(self.settings.value("printing_decimal_places", -1, int))
        self._apply_decimal_places(int(self.decimal.value()))
        self.decimal.valueChanged.connect(self._save_decimal_places)
        builder._add_printing_form_row(parameters_layout, "Decimal", self.decimal)
        yield
        yield from self._build_support_control_steps(builder, supports_layout, self.plate, self.settings)
        self.parameter_profiles = PrintingParameterProfiles(
            builder, "SLA", self._restore_parameters, self._capture_parameters,
        )
        parameters_layout.insertWidget(0, self.parameter_profiles)
        yield
        self.parameter_numbers = {
            **self.print_fields, **self.plate.spacing_fields(),
        }
        self.parameter_defaults = {**spacing_defaults, **self._support_defaults()}
        for key, field in self.parameter_numbers.items():
            field.valueChanged.connect(lambda value, key=key: self.parameter_profiles.record(key, value))
        self._bind_support_profile()
        self._apply_support_settings()
        self._load_printers(bundled_profiles)

    def _activate_parameters(self):
        if self.profile_path is not None:
            context = ("imported", self.profile_path.resolve().as_uri())
        else:
            context = ("bundled", self.printer.currentData())
        self.parameter_profiles.activate(context)

    def _capture_parameters(self):
        return {**self._support_defaults(), **{key: field.value() for key, field in self.parameter_numbers.items()}}

    def _apply_decimal_places(self, places):
        for field in self.print_fields.values():
            field.set_display_decimals(places)

    def _save_decimal_places(self, value):
        places = int(value)
        self._apply_decimal_places(places)
        self.settings.setValue("printing_decimal_places", places)

    def _restore_parameters(self, values):
        self._load_print_values()
        settings = {**self.parameter_defaults, **values}
        for key, field in self.parameter_numbers.items():
            if key in settings:
                with QSignalBlocker(field):
                    field.setValue(settings[key])
        self._restore_support_profile(settings)
        self.plate._refresh()

    def _load_print_values(self):
        for key, field in self.print_fields.items():
            value = 0.0
            if self.profile is not None:
                match = re.search(rf"(?im)^[ \t]*{key}[ \t]*[:=]([^\r\n]*)", self.profile.config)
                if match:
                    try:
                        value = float(match[1])
                    except ValueError:
                        value = 0.0
            with QSignalBlocker(field):
                field.setValue(value if 0 < value <= field.maximum() else 0)
            field.setEnabled(self.profile is not None)
            self._profile_values[key] = field.value()

    def _load_printers(self, bundled_profiles=None):
        if bundled_profiles is None:
            bundled_profiles = load_bundled_sla_profiles(self.executable) if self.executable else {}
        self.bundled_profiles = bundled_profiles
        default = "custom" if self.settings.value("profile", "", str) else ""
        self._refresh_printers(self.settings.value("printer", default, str))

    def _refresh_printers(self, selected):
        saved = self.settings.value("profile", "", str)
        imported = self.settings.value("imported_profiles", [], list)
        paths = dict.fromkeys([*imported, *([saved] if saved else [])])
        if selected == "custom" and saved:
            selected = f"imported:{saved}"
        with QSignalBlocker(self.printer):
            self.printer.clear()
            self.printer.addItem("Select printer", "")
            for name in sorted(self.bundled_profiles):
                self.printer.addItem(name, name)
            for filename in paths:
                self.printer.addItem(f"{Path(filename).stem} (Imported)", f"imported:{filename}")
            self.printer.setCurrentIndex(max(0, self.printer.findData(selected)))
        self._printer_changed()

    def _printer_changed(self):
        selected = self.printer.currentData()
        self.printer.setToolTip(self.printer.currentText())
        self.profile_path = None
        self.profile_field.clear()
        self.profile_field.setToolTip("")
        self.profile = self.bundled_profiles.get(selected)
        if selected and selected.startswith("imported:"):
            path = Path(selected.removeprefix("imported:"))
            if self._set_profile(path, show_error=False, load_print_values=False) is None:
                self.profile_field.setText("SLA profile unavailable")
        elif self.profile is not None:
            self.profile_field.setText(self.profile.extension)
            self.profile_field.setCursorPosition(0)
            if self.profile.png_zip:
                self.profile_field.setToolTip(
                    "Upload the ZIP to the printer's NanoDLP interface. "
                    "Select a resin profile with the same layer height on the printer."
                )
            elif self.profile.requires_uvtools:
                self.profile_field.setToolTip(
                    f"{selected} ({self.profile.extension}). "
                    "Adjust the values for your resin in Printing Parameters."
                )
        self.plate.set_profile(self.profile)
        self._activate_parameters()
        self.app.workspace_commands.sync()

    def _remember_printer(self):
        self.settings.setValue("printer", self.printer.currentData())

    def _add_path_row(self, builder, layout, text):
        field = QLineEdit()
        field.setAccessibleName(text)
        field.setReadOnly(True)
        field.setFixedWidth(190)
        field.setStyleSheet(self.app._global_line_edit_style())
        builder._add_printing_form_row(layout, text, field)
        return field

    def ready(self):
        return (self.executable is not None and self.profile is not None
                and (not self.plate.has_specimens() or self.plate.placements is not None))

    def _set_profile(self, path, *, show_error=True, load_print_values=True):
        # Migrate existing imported presets once so they can reopen without the original file.
        filename = str(path)
        try:
            snapshots = json.loads(self.settings.value("imported_profile_snapshots", "{}", str))
            if filename in snapshots:
                profile = SlaProfile(**snapshots[filename])
            else:
                profile = load_sla_profile(path)
                snapshots[filename] = asdict(profile)
                self.settings.setValue("imported_profile_snapshots", json.dumps(snapshots, ensure_ascii=False))
        except (OSError, TypeError, ValueError) as error:
            if show_error:
                self.app._report_error("SLA profile error: {reason}", "PrusaSlicer", "Could not load the SLA profile.", error)
            return None
        self.profile_path = path
        self.profile = profile
        self.profile_field.setText(profile.extension)
        self.profile_field.setCursorPosition(0)
        self.plate.set_profile(profile)
        if load_print_values:
            self._activate_parameters()
        return profile

    def slice_model(self):
        from services.export_stl import export_binary_stl, export_model_stl

        app = self.app
        executable = self.executable
        if executable is None:
            return
        profile = self.profile
        if profile is None:
            return
        has_plate = self.plate.has_specimens()
        supports = self.support.currentData()
        if has_plate and supports == "1":
            supports = "0"  # The staged specimens already include their supports.
        overrides = {}
        for key, field in self.print_fields.items():
            value = field.value()
            if value and value != self._profile_values[key]:
                overrides[key] = f"{value:g}"
        if supports != "profile":
            overrides["supports_enable"] = supports
        config = profile.config
        for key, value in overrides.items():
            option = f"{key} = {value}"
            config, count = re.subn(rf"(?im)^[ \t]*{key}[ \t]*[:=][^\r\n]*", option, config)
            if not count:
                config = f"{config.rstrip()}\n{option}\n"
        profile = replace(profile, config=config)
        placements = self.plate.slice_placements
        model, mesh = app.current_model, app.current_mesh
        if has_plate and not placements:
            app.status.setText(self.plate.summary.text())
            return
        if not has_plate and (getattr(app, "current_model_is_visual_preview", False) or (model is None and mesh is None)):
            app.status.setText("Generate a full model or open a mesh before slicing.")
            return
        uvtools = self._resolve_uvtools() if profile.requires_uvtools else None
        if profile.requires_uvtools and uvtools is None:
            return
        if (destination := self._choose_output(profile.extension)) is None:
            return

        def export(path, cancel):
            if model is not None:
                export_model_stl(str(path), model, cancel)
            else:
                vertices, faces = app._export_mesh_arrays(None, mesh)
                export_binary_stl(str(path), vertices, faces)

        def slice_job(cancel, progress):
            if has_plate:
                return slice_plate_with_prusa(executable, profile, destination, placements, cancel, progress, uvtools=uvtools)
            return slice_with_prusa(executable, profile, destination, export, cancel, progress, uvtools=uvtools)

        app._start_background_task(
            "sla-slice", "Preparing PrusaSlicer...",
            slice_job,
            self._slice_finished,
            lambda reason: app._report_error("SLA slicing failed: {reason}", "PrusaSlicer", "The model could not be sliced.", reason),
            (self, self.parameters_group, self.printer_group, self.supports_group, self.plate_group),
            cancellable=True, reports_progress=True,
        )

    def _resolve_uvtools(self):
        executable = find_uvtools_executable(self.settings.value("uvtools", "", str))
        if executable is None:
            self.app.status.setText("The SLA format converter is missing. Reinstall Gitterburg to restore it.")
        return executable

    def _choose_output(self, extension):
        start = resolve_dialog_start_path(f"print{extension}", history_key=FILE_DIALOG_SAVE_HISTORY_KEY)
        dialog = QFileDialog(self.app, "Save SLA Print File", "", f"SLA print archive (*{extension})")
        dialog.setOption(QFileDialog.Option.DontUseNativeDialog)
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dialog.setDefaultSuffix(extension[1:])
        dialog.selectFile(start)
        try:
            if dialog.exec() != QFileDialog.DialogCode.Accepted:
                return None
            path = Path(dialog.selectedFiles()[0])
            if not path.name.lower().endswith(extension):
                self.app.status.setText(f"Choose a filename ending in {extension}.")
                return None
            remember_file_path(str(path), history_key=FILE_DIALOG_SAVE_HISTORY_KEY)
            return path
        finally:
            dialog.deleteLater()

    def _slice_finished(self, path):
        self.app.status.setText(f"Saved SLA print file: {path}")
        show_export_notification(self.app, str(path))
