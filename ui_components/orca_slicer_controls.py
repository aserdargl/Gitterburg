"""FDM printer selection and background OrcaSlicer operation."""

from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import QEvent, QSettings, QSignalBlocker, QTimer
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QVBoxLayout, QWidget

from constants import C_BTN_BEIGE, FILE_DIALOG_SAVE_HISTORY_KEY
from services.app_data_paths import app_data_file
from services.file_dialog_history import remember_file_path, resolve_dialog_start_path
from services.serial_settings_writer import settings_writer
from ui_components.command_bar_constants import COMMAND_SWITCH
from ui_components.command_button import configure_command_button
from ui_components.export_notification import show_export_notification
from ui_components.printing_parameter_profiles import PrintingParameterProfiles
from ui_components.printing_support_controls import PrintingSupportControls
from ui_components.sla_plate_controls import PLATE_ACTION_WIDTH, SlaPlateControls


_FDM_MODEL_PARAMETER_CONTEXT = (None, None, None, None)


class OrcaSlicerControls(QWidget, PrintingSupportControls):
    """Keep the slicing presets independent of the existing FDM geometry settings."""

    def build_steps(self, builder, slice_button, page, printer_group, parameters_layout, supports_layout):
        self.app = builder.app
        self.slice_button = slice_button
        self.page = page
        self.printer_group = printer_group
        self.parameters_group = parameters_layout.parentWidget()
        self.supports_group = supports_layout.parentWidget()
        self.gcode_workflow = False
        self.layer_preview = None
        self.layer_preview_context = None
        self.preview_revision = 0
        self.model_view = False
        self._slice_profile = _FDM_MODEL_PARAMETER_CONTEXT
        self._plate_positions = ()
        self.executable = None
        self.printers = ()
        self.settings_path = app_data_file("orca_slicer.json", create_parent=False)
        self.selection = self._load_selection()
        self.initial_load = True
        self.slice_button.setEnabled(False)
        self.slice_button.clicked.connect(self._slice)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)
        printer_layout = printer_group.layout()
        self.brand = self._add_selector(builder, printer_layout, "Brand")
        self.model = self._add_selector(builder, printer_layout, "Printer Model")
        yield
        self.nozzle = self._add_selector(builder, printer_layout, "Nozzle")
        self.filament = self._add_selector(builder, printer_layout, "Filament")
        yield
        self.brand.currentIndexChanged.connect(self._update_models)
        self.model.currentIndexChanged.connect(self._update_nozzles)
        self.brand.activated.connect(self._remember_brand_use)
        self.model.activated.connect(self._remember_model_use)
        self.nozzle.currentIndexChanged.connect(self._update_filaments)
        self.filament.currentIndexChanged.connect(self._selection_changed)
        actions = QHBoxLayout()
        self.layer_button = builder._make_action_button("Layer Preview", C_BTN_BEIGE)
        configure_command_button(self.layer_button, width=PLATE_ACTION_WIDTH, role=COMMAND_SWITCH)
        self.layer_button.setCheckable(True)
        self.layer_button.setEnabled(False)
        self.layer_button.setToolTip("Show or hide the sliced layers.")
        self.layer_button.toggled.connect(self.sync_layer_preview)
        actions.addWidget(self.layer_button)
        self.plate_button = builder._make_fdm_action_button("Show Plate", C_BTN_BEIGE)
        configure_command_button(self.plate_button, width=PLATE_ACTION_WIDTH)
        self.plate_button.clicked.connect(self.show_plate)
        actions.addWidget(self.plate_button)
        actions.addStretch()
        layout.addLayout(actions)
        yield
        self.groups = SlaPlateControls()
        yield from self.groups.build_steps(builder, page, layout, resin=False)
        spacing_path = app_data_file("fdm_plate.ini", create_parent=False)
        plate_settings = QSettings(str(spacing_path), QSettings.Format.IniFormat)
        spacing_defaults = self.groups.spacing_defaults(plate_settings)
        self.groups.view.bind_resolution_preference(plate_settings)
        yield from self._build_support_control_steps(builder, supports_layout, self.groups, plate_settings)
        self.parameter_inputs = {
            key: self.app.inputs[f"printing_fdm_{key}"]
            for key in ("layer_thickness", "nozzle_diameter", "mesh_size")
        }
        self.auto_mesh = self.app.input_meta["printing_fdm_mesh_size"]["auto"]
        self.parameter_defaults = {
            **spacing_defaults, **{key: field.text() for key, field in self.parameter_inputs.items()},
            "auto_mesh": self.auto_mesh.isChecked(),
            **self._support_defaults(),
        }
        self._parameters_initialized = False
        self.parameter_profiles = PrintingParameterProfiles(
            builder, "FDM", self._restore_parameters, self._capture_parameters,
        )
        parameters_layout.insertWidget(0, self.parameter_profiles)
        yield
        for key, field in self.groups.spacing_fields().items():
            field.valueChanged.connect(lambda value, key=key: self.parameter_profiles.record(key, value))
        for key, field in self.parameter_inputs.items():
            field.textEdited.connect(lambda _text, key=key, field=field: self._save_parameter_input(key, field))
            field.editingFinished.connect(lambda key=key, field=field: self._save_parameter_input(key, field))
        self._bind_support_profile()
        self.auto_mesh.toggled.connect(lambda checked: self.parameter_profiles.record("auto_mesh", checked))
        layout.insertWidget(0, self.groups)
        self.plate = self.groups.view
        self.plate.changed.connect(self._plate_changed)
        self.groups.plan_changed.connect(self._plate_changed)
        page.installEventFilter(self)
        self._set_printers(())

    def _save_parameter_input(self, key, field):
        if field.isEnabled() and not field.isReadOnly() and field.hasAcceptableInput():
            self.parameter_profiles.record(key, field.text())

    def _activate_parameter_profile(self, context):
        if not self._parameters_initialized:
            self._parameters_initialized = True
            self.parameter_defaults.update({
                key: field.text() for key, field in self.parameter_inputs.items()
                if not field.isReadOnly() and field.hasAcceptableInput()
            })
            self.parameter_defaults["auto_mesh"] = self.auto_mesh.isChecked()
        self.parameter_profiles.activate(context)

    def _capture_parameters(self):
        return {
            **self._support_defaults(),
            **{key: field.value() for key, field in self.groups.spacing_fields().items()},
            **{key: field.text() for key, field in self.parameter_inputs.items()
               if field.isEnabled() and not field.isReadOnly() and field.hasAcceptableInput()},
            "auto_mesh": self.auto_mesh.isChecked(),
        }

    def _restore_parameters(self, values):
        settings = {**self.parameter_defaults, **values}
        for key, field in self.groups.spacing_fields().items():
            with QSignalBlocker(field):
                field.setValue(settings[key])
        self.auto_mesh.setChecked(settings["auto_mesh"])
        for key, field in self.parameter_inputs.items():
            if not field.isReadOnly() and (key != "mesh_size" or not self.auto_mesh.isChecked()):
                field.setText(settings[key])
        self._restore_support_profile(settings)
        self.groups._refresh()

    @staticmethod
    def _add_selector(builder, layout, text):
        combo = builder._make_combo([])
        combo.setFixedWidth(190)
        combo.setAccessibleName(text)
        builder._add_printing_form_row(layout, text, combo)
        return combo

    def eventFilter(self, watched, event):
        if watched is self.page and event.type() in (QEvent.Type.Show, QEvent.Type.Hide):
            if event.type() == QEvent.Type.Show:
                QTimer.singleShot(0, self, self._activate_workflow)
                self.model_view = False
                self.plate.reset_camera()
            QTimer.singleShot(0, self, self.sync_layer_preview)
        return super().eventFilter(watched, event)

    def _preview_context(self):
        return (getattr(self.app, "_workspace_project_revision", 0),
                id(self.app.current_model), id(self.app.current_mesh), self.preview_revision)

    def sync_layer_preview(self):
        if self.layer_preview_context is not None and self.layer_preview_context != self._preview_context():
            self._clear_layer_preview()
        stack = self.app.right_preview_stack
        if self.page.isVisible() and self.app.current_mode == "FDM":
            if not self.gcode_workflow:
                stack.setCurrentWidget(self.app.geometry_preview_panel)
            elif self.layer_button.isChecked() and self.layer_preview is not None and self.layer_preview.data is not None:
                stack.setCurrentWidget(self.layer_preview)
            else:
                stack.setCurrentWidget(self.app.geometry_preview_panel if self.model_view else self.plate)
        elif stack.currentWidget() in (self.layer_preview, self.plate):
            stack.setCurrentWidget(self.app.geometry_preview_panel)

    def reset_layer_preview(self):
        self.groups.clear()
        self.model_view = False
        self.preview_revision += 1
        self._clear_layer_preview()
        self.sync_layer_preview()

    def _clear_layer_preview(self):
        if self.layer_preview is not None:
            self.layer_preview.clear()
        self.layer_preview_context = None
        with QSignalBlocker(self.layer_button):
            self.layer_button.setChecked(False)
        self.layer_button.setEnabled(False)

    def show_plate(self, *, reset_camera=True):
        if reset_camera:
            self.plate.reset_camera()
        self.model_view = False
        self.layer_button.setChecked(False)
        self.sync_layer_preview()

    def show_model(self):
        self.model_view = True
        self.layer_button.setChecked(False)
        self.sync_layer_preview()

    def add_library_object(self, identifier):
        self.groups.add_library_object(identifier)

    def open_library_object(self, identifier):
        if self.gcode_workflow:
            self.add_library_object(identifier)
        else:
            self.app.open_workspace_object(identifier)

    def set_workflow(self, gcode):
        if gcode and not self.gcode_workflow:
            self.model_view = False
        self.gcode_workflow = gcode
        self.printer_group.setVisible(gcode)
        self.plate_group.setVisible(gcode)
        self.supports_group.setVisible(gcode)
        for key in ("layer_thickness", "nozzle_diameter"):
            self.app.input_meta[f"printing_fdm_{key}"]["row"].setVisible(not gcode)
        QTimer.singleShot(0, self, self._activate_workflow)
        self.sync_layer_preview()
        commands = getattr(self.app, "workspace_commands", None)
        if commands is not None:
            commands.sync()

    def _activate_workflow(self):
        if not self.page.isVisible():
            return
        profile = self._slice_profile if self.gcode_workflow else _FDM_MODEL_PARAMETER_CONTEXT
        self._activate_parameter_profile(profile)
        if self.gcode_workflow and self.initial_load:
            self.initial_load = False
            self._load_configured_executable()

    def _plate_changed(self):
        positions = tuple((part.specimen.name, id(part.specimen.source), part.x, part.y)
                          for part in self.plate.positions)
        positions += tuple((frame.specimen.name, id(frame.specimen.source), frame.x(), -frame.y())
                           for frame in self.plate.frames)
        if positions != self._plate_positions:
            self._plate_positions = positions
            self.preview_revision += 1
            self.sync_layer_preview()

    def _load_selection(self):
        snapshot = settings_writer.pending_snapshot(str(self.settings_path))
        if snapshot is not None:
            return dict(snapshot)
        try:
            data = json.loads(self.settings_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save_selection(self):
        path = self.settings_path

        def write(snapshot):
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_suffix(".tmp")
            temporary.write_text(json.dumps(snapshot, ensure_ascii=False), encoding="utf-8")
            temporary.replace(path)

        settings_writer.submit(str(path), dict(self.selection), write)

    def _load_configured_executable(self):
        from services.orca_slicer import find_orca_executable

        configured = self.selection.get("executable", "")
        executable = find_orca_executable(configured if isinstance(configured, str) else "")
        if executable:
            self._load_profiles(executable)
        else:
            self.app.status.setText("OrcaSlicer was not found. Reinstall Gitterburg to restore the bundled slicer.")

    def _load_profiles(self, executable):
        from services.orca_slicer import load_orca_printers

        self.app._start_background_task(
            "orca-profiles", "Loading OrcaSlicer profiles...",
            lambda cancel: load_orca_printers(executable, cancel),
            lambda printers: self._profiles_loaded(executable, printers),
            lambda reason: self.app.status.setText(f"Could not load OrcaSlicer profiles: {reason}"),
            (self, self.printer_group), cancellable=True,
        )

    def _profiles_loaded(self, executable, printers):
        self.executable = executable
        self._set_printers(printers)
        self._save_selection()
        self.app.status.setText("OrcaSlicer profiles loaded.")

    @staticmethod
    def _set_items(combo, placeholder, items, selected=None, choose_single=False):
        with QSignalBlocker(combo):
            combo.clear()
            combo.addItem(placeholder)
            for label, data in items:
                combo.addItem(label, data)
            index = combo.findData(selected) if selected is not None else -1
            if index < 0 and choose_single and combo.count() == 2:
                index = 1
            combo.setCurrentIndex(max(index, 0))
            combo.setEnabled(combo.count() > 1)
            combo.setToolTip(combo.currentText())

    def _set_printers(self, printers):
        self.printers = printers
        self._refresh_brand_items(self.selection.get("brand"))
        self._update_models()

    def _refresh_brand_items(self, selected):
        brands = dict.fromkeys(p.brand for p in self.printers)
        self._set_items(self.brand, "Select brand",
                        self._ranked_items(brands, self.selection.get("brand_usage")),
                        selected)

    def _update_models(self):
        self._refresh_model_items(self.selection.get("model"))
        self._update_nozzles()

    def _refresh_model_items(self, selected):
        brand = self.brand.currentData()
        models = dict.fromkeys(p.model for p in self.printers if p.brand == brand)
        history = self.selection.get("model_usage")
        usage = history.get(brand) if isinstance(history, dict) else None
        self._set_items(self.model, "Select model", self._ranked_items(models, usage),
                        selected, choose_single=True)

    @staticmethod
    def _ranked_items(names, usage):
        usage = usage if isinstance(usage, dict) else {}
        return [(name, name) for name in sorted(names, key=lambda name: -OrcaSlicerControls._use_count(usage, name))]

    @staticmethod
    def _use_count(usage, name):
        count = usage.get(name, 0)
        return count if isinstance(count, int) and count > 0 else 0

    def _remember_brand_use(self):
        if brand := self.brand.currentData():
            history = self.selection.get("brand_usage")
            usage = dict(history) if isinstance(history, dict) else {}
            usage[brand] = self._use_count(usage, brand) + 1
            self.selection["brand_usage"] = usage
            self._refresh_brand_items(brand)
            self._save_selection()

    def _remember_model_use(self):
        brand, model = self.brand.currentData(), self.model.currentData()
        if brand and model:
            history = self.selection.get("model_usage")
            history = dict(history) if isinstance(history, dict) else {}
            usage = dict(history[brand]) if isinstance(history.get(brand), dict) else {}
            usage[model] = self._use_count(usage, model) + 1
            history[brand] = usage
            self.selection["model_usage"] = history
            self._refresh_model_items(model)
            self._save_selection()

    def _update_nozzles(self):
        brand, model = self.brand.currentData(), self.model.currentData()
        variants = [p for p in self.printers if p.brand == brand and p.model == model]
        labels = [" + ".join(f"{size:g}" for size in p.nozzles) + " mm" for p in variants]
        self._set_items(
            self.nozzle, "Select nozzle",
            [(f"{label} ({p.machine.name})" if labels.count(label) > 1 else label, p.machine.name)
             for p, label in zip(variants, labels)],
            self.selection.get("printer"), choose_single=True,
        )
        self._update_filaments()

    def _printer(self):
        name = self.nozzle.currentData()
        brand, model = self.brand.currentData(), self.model.currentData()
        return next((p for p in self.printers if p.machine.name == name and p.brand == brand and p.model == model), None)

    def _update_filaments(self):
        printer = self._printer()
        materials = [(p.name, p.name) for p in printer.filaments] if printer else []
        selected = self.selection.get("filament")
        if materials and selected not in dict(materials):
            selected = materials[0][1]
        self._set_items(self.filament, "Select filament", materials, selected)
        self._selection_changed()

    def _selection_changed(self):
        for combo in (self.brand, self.model, self.nozzle, self.filament):
            combo.setToolTip(combo.currentText())
        printer = self._printer()
        brand, model = self.brand.currentData(), self.model.currentData()
        nozzle, filament = self.nozzle.currentData(), self.filament.currentData()
        plate_printer = printer or next((p for p in self.printers if (p.brand, p.model) == (brand, model)), None)
        bed = getattr(plate_printer, "bed", None)
        profile = brand, model, nozzle, filament
        if self.gcode_workflow:
            self._activate_parameter_profile(profile)
        if self._slice_profile != profile or self.plate.bed != bed:
            self._slice_profile = profile
            self.preview_revision += 1
            self.sync_layer_preview()
        self.groups.set_bed(model, bed)
        ready = printer is not None and filament is not None
        self.slice_button.setEnabled(ready)
        if ready:
            self.slice_button.setToolTip(f"Slice with OrcaSlicer ({printer.process.name})")
        elif self.executable is None:
            self.slice_button.setToolTip("OrcaSlicer profiles are not available.")
        else:
            self.slice_button.setToolTip("Select an OrcaSlicer printer and filament.")
        if brand:
            self.selection.update(brand=brand, model=model, printer=nozzle, filament=filament)
            self._save_selection()

    def _slice(self):
        from services.export_stl import export_binary_stl, export_model_stl
        from services.fdm_plate import FdmPlacement
        from services.orca_slicer import slice_with_orca

        printer = self._printer()
        if printer is None or self.executable is None:
            return
        filament = next((p for p in printer.filaments if p.name == self.filament.currentData()), None)
        if filament is None:
            return
        app = self.app
        placements = self.plate.positions
        if self.groups.has_specimens() and self.groups.placements is None:
            app.status.setText(self.groups.summary.text())
            self.show_plate()
            return
        frames = (self.groups.slice_placements or ())[len(placements):]
        placements += tuple(FdmPlacement(frame.specimen, frame.x, frame.y) for frame in frames)
        support_mode = self.support.currentData()
        options = {}
        if placements:
            options["placements"] = placements
        if support_mode != "profile":
            options["enable_support"] = support_mode == "1" and not placements
        model = app.current_model
        mesh = getattr(app, "current_mesh", None)
        if getattr(app, "current_model_is_visual_preview", False):
            model, mesh = None, None
        if not placements and model is None and mesh is None:
            app.status.setText("Import a model before slicing.")
            return
        filename = self._choose_output_path(printer.extension)
        if not filename:
            return
        if not filename.lower().endswith(printer.extension):
            app.status.setText(f"Choose a filename ending in {printer.extension}.")
            return
        executable = self.executable
        destination = Path(filename)
        context = self._preview_context()

        def export(path, cancel):
            if model is not None:
                export_model_stl(str(path), model, cancel)
            else:
                vertices, faces = app._export_mesh_arrays(None, mesh)
                export_binary_stl(str(path), vertices, faces)

        def run_slice(cancel, progress):
            args = executable, printer, filament, destination, export, cancel, progress
            return slice_with_orca(*args, **options)

        app._start_background_task(
            "orca-slice", "Preparing OrcaSlicer...",
            run_slice,
            lambda path: self._slice_finished(path, context),
            lambda reason: app._report_error("Slicing failed: {reason}", "OrcaSlicer", "The model could not be sliced.", reason),
            (self, self.printer_group, self.parameters_group, self.supports_group, self.slice_button),
            cancellable=True, reports_progress=True,
        )

    def _choose_output_path(self, extension):
        start = resolve_dialog_start_path(f"print{extension}", history_key=FILE_DIALOG_SAVE_HISTORY_KEY)
        format_name = "Sliced 3MF" if extension == ".gcode.3mf" else "G-code"
        dialog = QFileDialog(self.app, "Save OrcaSlicer Print File", "", f"{format_name} (*{extension})")
        dialog.setOption(QFileDialog.Option.DontUseNativeDialog)
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dialog.setDefaultSuffix(extension[1:])
        dialog.selectFile(start)
        try:
            if dialog.exec() == QFileDialog.DialogCode.Accepted:
                path = dialog.selectedFiles()[0]
                remember_file_path(path, history_key=FILE_DIALOG_SAVE_HISTORY_KEY)
                return path
            return ""
        finally:
            dialog.deleteLater()

    def _slice_finished(self, path, context):
        from services.fdm_toolpath_preview import load_toolpath_preview

        app = self.app
        app.status.setText(f"Saved sliced print file: {path}")
        show_export_notification(self.app, str(path))
        if context != self._preview_context():
            return
        self._clear_layer_preview()
        self.sync_layer_preview()
        app._start_background_task(
            "orca-layer-preview", "Reading sliced layers...",
            lambda cancel: load_toolpath_preview(path, cancel),
            lambda data: self._show_sliced_layers(path, data, context),
            lambda reason: app.status.setText(f"Print file saved. Layers could not be read: {reason}"),
            (self, self.slice_button), cancellable=True,
        )

    def _show_sliced_layers(self, path, data, context):
        from ui_components.fdm_layer_preview import FdmLayerPreview

        if context != self._preview_context():
            return
        if self.layer_preview is None:
            self.layer_preview = FdmLayerPreview()
            self.app.right_preview_stack.addWidget(self.layer_preview)
        self.layer_preview.set_output(path, data)
        self.layer_preview_context = context
        self.layer_button.setEnabled(True)
        self.layer_button.setChecked(True)
        self.sync_layer_preview()
        self.app.status.setText(f"Saved {len(data.layers)} sliced layers: {path}")
