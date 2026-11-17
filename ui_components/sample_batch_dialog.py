"""Interactive parameter matrix and sequential generation/export controller."""

import csv
import json
import math
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import QAbstractTableModel, QByteArray, QLocale, QModelIndex, Qt, QTimer, Signal, QSortFilterProxyModel
from PySide6.QtGui import QDoubleValidator
from PySide6.QtWidgets import (
    QDialog, QFileDialog, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QProgressBar, QPushButton, QSplitter,
    QTableView, QVBoxLayout, QWidget,
)

from services.app_data_paths import app_data_file
from services.generation_format import GENERATION_FORMATS, STEP_GENERATION_FORMAT
from services.mesh_export_constants import MESH_EXPORT_EXTENSION_BY_FORMAT
from services.sample_batch import SampleAxis, SamplePlan
from services.sample_batch_worker import SampleBatchWorker
from services.sample_naming import load_rules, save_rule
from services.window_size_state import bind_window_size_state
from ui_components.custom_widgets import _NoScrollComboBox
from ui_components.sample_batch_inputs import batch_fields, prepare_sample
from ui_components.sample_batch_parameters import SampleBatchParameters
from ui_components.sample_naming import form_fields, naming_context
from ui_components.sample_naming_styles import naming_stylesheet, compact_naming_widgets
from ui_components.sample_table_filter import SampleTableFilter


class SampleMatrixModel(QAbstractTableModel):
    def __init__(self, plan, labels, parent=None, turkish=False):
        super().__init__(parent)
        self.plan = plan
        selected = [field["key"] for field in plan.rule["fields"]]
        self.keys = list(dict.fromkeys(selected + [axis.key for axis in plan.axes if len(axis.values) > 1]))
        self.keys = list(dict.fromkeys(getattr(plan, "display_keys", []) + self.keys))
        self.labels = labels
        self.turkish = turkish
        self.statuses = ["Pending"] * plan.count

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else self.plan.count

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.keys) + 3

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or role not in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            return None
        column, row = index.column(), index.row()
        if column < len(self.keys):
            return str(self.plan.values(row).get(self.keys[column], ""))
        if column == len(self.keys):
            return self.plan.filenames[row]
        if column == len(self.keys) + 1:
            status = self.statuses[row]
            return {"Pending": "Bekliyor", "Generating": "Uretiliyor", "Saved": "Kaydedildi",
                    "Failed": "Hata", "Cancelled": "Iptal"}.get(status, status) if self.turkish else status
        return ""

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        if orientation == Qt.Orientation.Vertical:
            return section + 1
        ending = ["Dosya adi", "Durum", ""] if self.turkish else ["Filename", "Status", ""]
        return ([self.labels.get(key, key) for key in self.keys] + ending)[section]

    def set_status(self, row, status):
        self.statuses[row] = status
        index = self.index(row, len(self.keys) + 1)
        self.dataChanged.emit(index, index)


class SampleBatchDialog(QDialog):
    settings_filename = "sample_batch_settings.json"
    window_state_key = "SampleBatchDialog"
    runningChanged = Signal(bool)
    readyToClose = Signal()

    def __init__(self, owner, rule, parent=None, embedded=False):
        super().__init__(parent or owner)
        self.embedded = embedded
        if embedded:
            self.setWindowFlags(Qt.WindowType.Widget)
        self.owner, self.rule = owner, rule
        self.context = naming_context(owner)
        self.tr_mode = owner.current_language == "TR"
        self.fields = batch_fields(owner, rule)
        self.plan, self.matrix_model, self.worker = None, None, None
        self._running, self._stopping, self._close_after_stop = False, False, False
        self._journal = None
        self._settings_path = app_data_file(self.settings_filename)
        settings = load_rules(self._settings_path).get(self.context, {})
        self._matrix_widths = settings.get("matrix_widths", {})
        self.setObjectName("SampleNamingDialog")
        self.setWindowTitle(self.t("Kombinasyon matrisi", "Combination matrix"))
        self.resize(960, 780)
        self.setMinimumSize(0, 0) if embedded else self.setMinimumSize(480, 440)
        self.setStyleSheet(naming_stylesheet())
        layout = QVBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
        title = QLabel(self.windowTitle() + " - " + self.context)
        title.setObjectName("NamingTitle")
        title.setWordWrap(True)
        if not embedded:
            layout.addWidget(title)
        else:
            title.hide()
        hint = QLabel(self.t("Sabitleri ustte girin. Degiskenlere her hucrede bir deger verin; bos hucreler kullanilmaz.",
                             "Enter fixed properties above. Use one cell per variable value; blank cells are ignored."))
        hint.setWordWrap(True)
        self.hint = hint
        hint.setObjectName("NamingHint")
        layout.addWidget(hint)
        self.splitter = QSplitter(Qt.Orientation.Vertical)
        self.splitter.setChildrenCollapsible(False)
        self.parameter_editor = self._make_parameter_editor(settings)
        self.parameters = self.parameter_editor.fixed
        self.splitter.addWidget(self.parameter_editor)
        matrix_panel = QWidget()
        matrix_layout = QVBoxLayout(matrix_panel)
        matrix_layout.setContentsMargins(0, 0, 0, 0)
        matrix_heading = QLabel(self.t("3  Acik kombinasyon matrisi", "3  Expanded combination matrix"))
        matrix_heading.setObjectName("NamingSection")
        self.matrix_heading = matrix_heading
        matrix_layout.addWidget(matrix_heading)
        self.matrix_filter = SampleTableFilter([], self.tr_mode)
        matrix_layout.addWidget(self.matrix_filter)
        self.matrix_filter.changed.connect(self._filter_matrix)
        self.matrix_proxy = QSortFilterProxyModel(self)
        self.matrix_proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.matrix_proxy.setFilterKeyColumn(-1)
        self.matrix = QTableView()
        self.matrix.setObjectName("SampleMatrix")
        self.matrix.setAlternatingRowColors(True)
        self.matrix.setMinimumHeight(120)
        self.matrix.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        matrix_layout.addWidget(self.matrix)
        self.splitter.addWidget(matrix_panel)
        self.splitter.setSizes([360, 180])
        if settings.get("splitter"):
            self.splitter.restoreState(QByteArray.fromBase64(settings["splitter"].encode("ascii")))
        layout.addWidget(self.splitter, 1)
        output = QHBoxLayout()
        output.addWidget(QLabel("Mesh (mm)"))
        self._last_mesh_value = float(settings.get("mesh", 0.1))
        self.mesh = QLineEdit(format(self._last_mesh_value, ".12g"))
        self.mesh.setFixedWidth(90)
        validator = QDoubleValidator(0.000001, 1000, 6, self.mesh)
        validator.setLocale(QLocale.c())
        self.mesh.setValidator(validator)
        output.addWidget(self.mesh)
        self.format = _NoScrollComboBox()
        self.format.addItems(GENERATION_FORMATS)
        self.format.setCurrentText(settings.get("format", owner.generation_format))
        output.addWidget(self.format)
        from services.streamed_generation_settings import streamed_generation_enabled
        self.chunked = streamed_generation_enabled()
        output.addWidget(QLabel(self.t("Parcali Mod: ", "Chunked Mode: ") +
                                (self.t("Acik", "On") if self.chunked else self.t("Kapali", "Off"))))
        output.addStretch()
        layout.addLayout(output)
        folder = QHBoxLayout()
        self.directory = QLineEdit(settings.get("directory", ""))
        self.directory.setPlaceholderText(self.t("Cikti klasoru", "Output folder"))
        folder.addWidget(self.directory)
        self.browse = QPushButton(self.t("Klasor sec...", "Choose folder..."))
        self.browse.clicked.connect(self.choose_directory)
        folder.addWidget(self.browse)
        layout.addLayout(folder)
        self.action_bar = QWidget()
        actions = QHBoxLayout(self.action_bar)
        actions.setContentsMargins(0, 0, 0, 0)
        self.build_button = QPushButton(self.t("Matrisi olustur", "Build matrix"))
        self.build_button.clicked.connect(self.build_matrix)
        self.start_button = QPushButton(self.t("Uret ve kaydet", "Generate and save"))
        self.start_button.setObjectName("NamingPrimary")
        self.start_button.setEnabled(False)
        self.start_button.clicked.connect(self.start_batch)
        self.stop_button = QPushButton(self.t("Durdur", "Stop"))
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(self.stop_batch)
        self.close_button = QPushButton(self.t("Kapat", "Close"))
        self.close_button.clicked.connect(self.reject)
        for button in (self.build_button, self.start_button, self.stop_button, self.close_button):
            button.setProperty("sampleBatchAction", True)
            actions.addWidget(button)
        layout.addWidget(self.action_bar)
        if embedded:
            self.close_button.hide()
        actions.addStretch()
        self.progress = QProgressBar()
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        layout.addWidget(self.progress)
        self.status = QLabel(self.t("Parametreleri girip matrisi olusturun.", "Enter parameters and build the matrix."))
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.parameter_editor.changed.connect(self.invalidate)
        self.mesh.textChanged.connect(self.invalidate)
        self.format.currentTextChanged.connect(self.invalidate)
        self.directory.textChanged.connect(self.invalidate)
        self._configure_dialog()
        compact_naming_widgets(self)
        minimum = layout.minimumSize()
        if embedded:
            self.setMinimumSize(minimum)
        else:
            self.setMinimumSize(max(480, minimum.width()), max(440, minimum.height()))
            bind_window_size_state(self, self.window_state_key)

    def _configure_dialog(self):
        """Finalize specialized controls before calculating and restoring geometry."""

    def set_naming_rule(self, rule):
        if rule == self.rule or self._running:
            return
        self.rule = rule
        original_labels = {key: label for key, label, _ in form_fields(self.owner)}
        labels = {field["key"]: field.get("label") for field in rule.get("fields", [])}
        order = {field["key"]: index for index, field in enumerate(rule.get("fields", []))}
        self.fields = [(key, labels.get(key) or original_labels.get(key, label), value, widget)
                       for key, label, value, widget in self.fields]
        self.fields.sort(key=lambda field: order.get(field[0], len(order)))
        self.parameter_editor.set_labels({key: label for key, label, _, _ in self.fields})
        self.invalidate()

    def _make_parameter_editor(self, settings):
        return SampleBatchParameters(self.fields, settings, self.tr_mode)

    def _build_plan(self, axes, extension, existing):
        return SamplePlan(axes, self.rule, extension, existing)

    def t(self, turkish, english):
        return turkish if self.tr_mode else english

    def filter_rows(self, text):
        self.parameter_editor.fixed_filter.search.setText(text)

    def _filter_matrix(self):
        self.matrix_proxy.setFilterKeyColumn(self.matrix_filter.column.currentData() or 0)
        self.matrix_proxy.setFilterFixedString(self.matrix_filter.search.text())

    def invalidate(self, *args):
        if not hasattr(self, "start_button") or self._running:
            return
        self.plan = None
        self.start_button.setEnabled(False)
        self.status.setText(self.t("Ayarlar degisti; matrisi yeniden olusturun.", "Settings changed; rebuild the matrix."))

    def choose_directory(self):
        directory = QFileDialog.getExistingDirectory(self, self.browse.text(), self.directory.text())
        if directory:
            self.directory.setText(directory)

    def _mesh_value(self):
        try:
            value = float(self.mesh.text().strip())
        except ValueError:
            value = float("nan")
        if not math.isfinite(value) or not 0.000001 <= value <= 1000:
            raise ValueError(self.t("Mesh degeri 0.000001 ile 1000 mm arasinda olmali.",
                                    "Mesh must be a number between 0.000001 and 1000 mm."))
        self._last_mesh_value = value
        return value

    def build_matrix(self):
        try:
            self._mesh_value()
            from mode_catalog import NON_GENERATIVE_MODES
            if self.owner.current_mode in NON_GENERATIVE_MODES or self.owner.current_mode in self.owner.placeholder_modes:
                raise ValueError("This workspace does not provide parametric model generation.")
            axes = []
            for key, label, _, widget in self.fields:
                try:
                    values = self.parameter_editor.values(key)
                except ValueError as error:
                    raise ValueError(f"{label}: {error}") from error
                axes.append(SampleAxis(key, label, values))
            present = {axis.key for axis in axes}
            raw_fields = {key: (label, value) for key, label, value in form_fields(self.owner)}
            for field in self.rule.get("fields", []):
                key = field["key"]
                if key not in present and key in raw_fields:
                    label, value = raw_fields[key]
                    axes.append(SampleAxis(key, label, (self._mesh_value() if key.endswith("_mesh") else value,)))
            extension = ".step" if self.format.currentText() == STEP_GENERATION_FORMAT else MESH_EXPORT_EXTENSION_BY_FORMAT[self.format.currentText()]
            directory = Path(self.directory.text()) if self.directory.text().strip() else None
            existing = [path.name for path in directory.iterdir()] if directory and directory.is_dir() else []
            self.plan = self._build_plan(axes, extension, existing)
            labels = {axis.key: axis.label for axis in axes}
            self.matrix_model = SampleMatrixModel(self.plan, labels, self.matrix, self.tr_mode)
            previous = self.matrix_proxy.sourceModel()
            self.matrix_proxy.setSourceModel(self.matrix_model)
            self.matrix.setModel(self.matrix_proxy)
            self.matrix.horizontalHeader().setSectionResizeMode(self.matrix_model.columnCount() - 1,
                                                                QHeaderView.ResizeMode.Stretch)
            if previous is not None and previous is not self.matrix_model:
                previous.deleteLater()
            self.matrix_filter.set_columns([self.matrix_model.headerData(column, Qt.Orientation.Horizontal)
                                            for column in range(self.matrix_model.columnCount() - 1)])
            self._filter_matrix()
            for column, key in enumerate(self.matrix_model.keys + ["_filename", "_status"]):
                width = self._matrix_widths.get(key, 260 if key == "_filename" else 120)
                if isinstance(width, int):
                    self.matrix.setColumnWidth(column, max(60, min(2000, width)))
            self.progress.setRange(0, self.plan.count)
            self.progress.setValue(0)
            self.status.setText(self.t(f"{self.plan.count} kombinasyon. Dosya adlari matriste gosteriliyor.",
                                      f"{self.plan.count} combinations. Filenames are shown in the matrix."))
            self.start_button.setEnabled(True)
            return True
        except (ValueError, OSError) as error:
            self.plan = None
            self.start_button.setEnabled(False)
            self.status.setText(str(error))
            return False

    def _save_settings(self):
        try:
            mesh_value = self._mesh_value()
        except ValueError:
            mesh_value = self._last_mesh_value
        if self.matrix_model is not None:
            self._matrix_widths = {key: self.matrix.columnWidth(column) for column, key in
                                   enumerate(self.matrix_model.keys + ["_filename", "_status"])}
        save_rule(self.context, {**self.parameter_editor.settings(), "mesh": mesh_value, "format": self.format.currentText(),
                                "directory": self.directory.text(),
                                "splitter": bytes(self.splitter.saveState().toBase64()).decode("ascii"),
                                "matrix_widths": self._matrix_widths,
                                "widths": [self.parameters.columnWidth(column) for column in range(2)]},
                  self._settings_path)

    def start_batch(self):
        if self._running:
            return
        if self.owner.generation_lifecycle.has_active_thread() or self.owner.generation_lifecycle.has_pending_request():
            self.status.setText(self.t("Once devam eden uretimin bitmesini bekleyin.", "Wait for the current generation to finish first."))
            return
        try:
            if not self.directory.text().strip():
                raise ValueError(self.t("Cikti klasoru secin.", "Choose an output folder."))
            self.output_directory = Path(self.directory.text()).expanduser().resolve()
            self.output_directory.mkdir(parents=True, exist_ok=True)
            if not self.build_matrix():
                return
            self._save_settings()
            self.manifest_path = self.output_directory / f"batch_{uuid4().hex[:12]}.csv"
            self._journal = self.manifest_path.open("x", encoding="utf-8-sig", newline="")
            self._csv = csv.writer(self._journal)
            self._csv.writerow(["Sample", "Filename", "Status", "Mesh_mm", "Format", "Parameters", "Files", "Error"])
            self._journal.flush()
        except (OSError, ValueError) as error:
            self.status.setText(str(error))
            return
        self._running, self._stopping, self._close_after_stop = True, False, False
        self._index, self._saved = 0, 0
        self._paused_previews = []
        timers = [getattr(self.owner, name, None) for name in ("live_preview_timer", "slider_preview_timer")]
        scheduler = getattr(self.owner, "region_live_preview_scheduler", None)
        timers.extend(getattr(scheduler, "_timers", {}).values())
        for timer in timers:
            if timer is not None and timer.isActive():
                self._paused_previews.append((timer, max(1, timer.remainingTime())))
                timer.stop()
        self._set_running_controls(True)
        self.runningChanged.emit(True)
        QTimer.singleShot(0, self._next_sample)

    def _set_running_controls(self, running):
        for widget in (self.parameter_editor, self.mesh, self.format, self.directory, self.browse,
                       self.build_button, self.start_button, self.close_button):
            widget.setEnabled(not running)
        self.stop_button.setEnabled(running)

    def _export(self, filename, model, cancel_check):
        if self._output_format == STEP_GENERATION_FORMAT:
            outcome = self.owner._export_current_step_solid(filename, model, None, cancel_check,
                                                           require_native=True)
            return [str(outcome)]
        return self.owner._export_current_mesh_files(filename, model, None, self._output_format)

    def _next_sample(self):
        if getattr(self.owner, "_sample_batch_close_pending", False):
            self._stopping = True
        if self._stopping or self._index >= self.plan.count:
            self._finish()
            return
        try:
            from services.streamed_generation_settings import streamed_generation_enabled
            if streamed_generation_enabled() != self.chunked:
                raise ValueError("Chunked Mode changed. Reopen the batch window to use the new selection.")
            request, project = self._sample_inputs(self._index)
            self._output_format = self.format.currentText()
            path = self.output_directory / self.plan.filenames[self._index]
            self.status.setText(f"{self._index + 1}/{self.plan.count} - {path.name}")
            self.matrix_model.set_status(self._index, "Generating")
            index = self.matrix_proxy.mapFromSource(self.matrix_model.index(self._index, 0))
            if index.isValid():
                self.matrix.scrollTo(index)
            self.worker = SampleBatchWorker(self.owner.worker_factory, request, path, self._export, self,
                                            region_project=project)
            self.owner._sample_batch_worker = self.worker
            self.worker.finished.connect(self._sample_finished)
            self.worker.start()
        except Exception as error:
            self.matrix_model.set_status(self._index, "Failed")
            try:
                self._record("Failed", [], str(error))
            except OSError:
                pass
            self._finish(str(error))

    def _sample_inputs(self, index):
        return prepare_sample(self.owner, self.fields, self.plan.values(index),
                              self._mesh_value(), self.format.currentText())

    def _record(self, status, paths, error=""):
        self._csv.writerow([self._index + 1, self.plan.filenames[self._index], status, self._mesh_value(),
                            self.format.currentText(), json.dumps(self.plan.values(self._index), ensure_ascii=False),
                            json.dumps(paths), error])
        self._journal.flush()

    def _sample_finished(self):
        worker, self.worker = self.worker, None
        self.owner._sample_batch_worker = None
        self._stopping = self._stopping or worker.cancelled.is_set()
        worker.deleteLater()
        try:
            if worker.paths:
                self.matrix_model.set_status(self._index, "Saved")
                self._record("Saved", worker.paths)
                self._saved += 1
                self.progress.setValue(self._saved)
                self._index += 1
                QTimer.singleShot(0, self._next_sample)
            elif worker.error:
                self.matrix_model.set_status(self._index, "Failed")
                self._record("Failed", [], worker.error)
                self._finish(worker.error)
            else:
                self.matrix_model.set_status(self._index, "Cancelled")
                self._record("Cancelled", [])
                self._stopping = True
                self._finish()
        except OSError as error:
            self._finish(str(error))

    def stop_batch(self):
        self._stopping = True
        self.stop_button.setEnabled(False)
        self.status.setText(self.t("Durduruluyor...", "Stopping..."))
        if self.worker is not None:
            self.worker.cancel()

    def _finish(self, error=""):
        if self._journal is not None:
            try:
                self._journal.close()
            except OSError as close_error:
                error = error or str(close_error)
            self._journal = None
        self._running = False
        if not self._close_after_stop and not getattr(self.owner, "_sample_batch_close_pending", False):
            for timer, remaining in getattr(self, "_paused_previews", []):
                timer.start(remaining)
        self._paused_previews = []
        self._set_running_controls(False)
        self.runningChanged.emit(False)
        self.stop_button.setEnabled(False)
        state = self.t("Durduruldu", "Stopped") if self._stopping else self.t("Tamamlandi", "Completed")
        if error:
            state = self.t("Hata", "Error") + ": " + error
        self.status.setText(f"{state} - {self._saved}/{self.plan.count}\n{self.manifest_path}")
        if self._close_after_stop:
            if self.embedded:
                self.readyToClose.emit()
            else:
                self.reject()

    def done(self, result):
        if self._running:
            self._close_after_stop = True
            self.stop_batch()
            return
        try:
            self._save_settings()
        except OSError:
            import logging
            logging.getLogger(__name__).warning("Could not save batch settings", exc_info=True)
        if not self.embedded:
            super().done(result)
