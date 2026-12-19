"""Interactive parameter matrix and sequential generation/export controller."""

import csv
import json
import logging
import math
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import QAbstractTableModel, QByteArray, QLocale, QModelIndex, QSignalBlocker, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QDoubleValidator, QIcon
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QProgressBar, QPushButton, QSizePolicy, QSplitter,
    QTableView, QVBoxLayout, QWidget,
)

from ui_components.form_controls import KEEP_FORM_WIDTH

from constants import STICKY_AUTO_MESH_BUTTON_TEXT
from services.app_data_paths import app_data_file
from services.generation_format import GENERATION_FORMATS, STEP_GENERATION_FORMAT
from services.mesh_auto_spacing_constants import (
    AUTO_MESH_DEFAULT_QUALITY, AUTO_MESH_QUALITY_ITEMS, AUTO_MESH_QUALITY_KEY,
)
from services.mesh_export_constants import MESH_EXPORT_EXTENSION_BY_FORMAT, MESH_EXPORT_FORMAT_STL
from services.sample_batch import SampleAxis, SamplePlan
from services.sample_batch_worker import SampleBatchWorker
from services.tpms_morph_field import MORPH_MODE
from services.tpms_morphology import TPMS_MORPHOLOGY_KEY
from services.sample_naming import load_rules, save_rule
from services.window_size_state import bind_window_size_state
from ui_components.command_button import configure_command_button
from ui_components.custom_widgets import _NoScrollComboBox
from ui_components.density_thickness_pair_constants import THICKNESS_SOURCE
from ui_components.native_workbench import create_mode_stack
from ui_components.sample_batch_density import dependent_density_values
from ui_components.sample_batch_inputs import MORPH_MESH_KEY, batch_fields, prepare_sample, sample_auto_mesh_spacing
from ui_components.sample_batch_parameters import SampleBatchParameters
from ui_components.sample_naming import form_fields, naming_context
from ui_components.sample_naming_styles import doe_stylesheet
from ui_components.sandwich_dimension_controls import legacy_morph_sandwich_values


class SampleMatrixModel(QAbstractTableModel):
    def __init__(self, plan, labels, parent=None, turkish=False, *, variable_keys=None):
        super().__init__(parent)
        self.plan = plan
        self.keys = [axis.key for axis in sorted(plan.axes, key=lambda axis: len(axis.values) <= 1)] if plan else []
        if variable_keys is not None:
            self.keys = [key for key in self.keys if key in variable_keys]
        self.labels = labels
        self.turkish = turkish
        self.statuses = ["Ready"] * self.rowCount()

    @property
    def column_keys(self):
        return ["_status", "_filename", *self.keys]

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() or self.plan is None else self.plan.count

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.keys) + 2

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or role not in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            return None
        key, row = self.column_keys[index.column()], index.row()
        if key == "_filename":
            filename = self.plan.filenames[row]
            return Path(filename).stem if role == Qt.ItemDataRole.DisplayRole else filename
        if key != "_status":
            derived_keys = self.plan.derived_keys
            return str(self.plan.values(row, derive=derived_keys is None or key in derived_keys).get(key, ""))
        status = self.statuses[row]
        return {"Ready": "Hazır", "Generating": "Üretiliyor", "Saved": "Kaydedildi",
                "Failed": "Hata", "Cancelled": "İptal"}.get(status, status) if self.turkish else status

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if role not in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            return None
        if orientation == Qt.Orientation.Vertical:
            return f"EXP-{section + 1:04d}"
        key = self.column_keys[section]
        if key == "_status":
            return "Durum" if self.turkish else "Status"
        if key == "_filename":
            return "Ad" if self.turkish else "Name"
        return self.labels[key]

    def set_status(self, row, status):
        self.statuses[row] = status
        index = self.index(row, 0)
        self.dataChanged.emit(index, index)


class SampleBatchDialog(QDialog):
    settings_filename = "sample_batch_settings.json"
    window_state_key = "SampleBatchDialog"
    integrated_caption_height = 25
    runningChanged = Signal(bool)
    readyToClose = Signal()
    matrixReady = Signal(bool)

    def __init__(self, owner, rule, parent=None, embedded=False):
        super().__init__(parent or owner)
        self.embedded = embedded
        if embedded:
            self.setWindowFlags(Qt.WindowType.Widget)
        self.owner, self.rule = owner, rule
        self.context = naming_context(owner)
        self._morph = owner.current_mode == MORPH_MODE
        self._mesh_key = f"{owner.current_mode}_mesh"
        self.tr_mode = owner.current_language == "TR"
        self.fields = batch_fields(owner, rule)
        self.plan, self.matrix_model, self.worker = None, None, None
        self._running, self._stopping, self._close_after_stop = False, False, False
        self._journal = None
        self._settings_path = app_data_file(self.settings_filename)
        settings = load_rules(self._settings_path).get(self.context, {})
        if self._morph:
            axes = settings.get("axes", {})
            migrated = legacy_morph_sandwich_values({key: axis.get("fixed", axis.get("text")) for key, axis in axes.items()})
            if migrated:
                settings = {**settings, "axes": {**axes, **{key: {"fixed": str(value)} for key, value in migrated.items()}}}
        self._matrix_widths = settings.get("matrix_widths", {})
        self._restoring_matrix_widths = False
        self.setObjectName("DoePage")
        self.setWindowTitle(self.t("Kombinasyon matrisi", "Combination matrix"))
        if not embedded:
            self.setWindowFlag(Qt.WindowType.WindowMinMaxButtonsHint)
            self.resize(1120, 700)
        self.setStyleSheet(doe_stylesheet())
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 4)
        layout.setSpacing(4)
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        self.parameter_editor = SampleBatchParameters(owner, self.fields, settings, self.tr_mode)
        self._density_pair = ()
        self._density_source = None
        self.splitter.addWidget(self.parameter_editor)
        matrix_panel = QWidget()
        matrix_layout = QVBoxLayout(matrix_panel)
        matrix_layout.setContentsMargins(0, 0, 0, 0)
        matrix_layout.setSpacing(4)
        matrix_title = self.t("Deney matrisi", "Experiment matrix")
        self.matrix_count = QLabel()
        self.matrix_count.setObjectName("DoeMatrixCount")
        self.matrix_heading = self._pane_heading(matrix_title, self.matrix_count)
        matrix_layout.addWidget(self.matrix_heading)
        self.matrix = QTableView()
        self.matrix.setObjectName("DoeMatrix")
        self.matrix.setAccessibleName(matrix_title)
        self.matrix.setAlternatingRowColors(True)
        self.matrix.setMinimumHeight(120)
        self.matrix.setMinimumWidth(220)
        self.matrix.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignCenter)
        self.matrix.verticalHeader().setDefaultSectionSize(26)
        self.matrix.horizontalHeader().setFixedHeight(25)
        self.matrix.horizontalHeader().sectionResized.connect(self._matrix_column_resized)
        self._set_matrix(None, {})
        self.matrix.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        matrix_layout.addWidget(self.matrix, 1)
        layout.addWidget(self.splitter, 1)
        self._last_mesh_value = float(settings.get("mesh", 0.1))
        if self._morph and "mesh" not in settings:
            spacing = owner.get_val(MORPH_MESH_KEY)
            if 0.000001 <= spacing <= 1000:
                self._last_mesh_value = spacing
        self.mesh = QLineEdit(format(self._last_mesh_value, ".12g"))
        self.mesh.setFixedSize(140, 25)
        validator = QDoubleValidator(0.000001, 1000, 6, self.mesh)
        validator.setLocale(QLocale.c())
        self.mesh.setValidator(validator)
        self.format = _NoScrollComboBox()
        self.format.setAccessibleName(self.t("Çıktı biçimi", "Output format"))
        self.format.addItems(GENERATION_FORMATS)
        self.format.setCurrentText(settings.get("format", owner.generation_format))
        from services.streamed_generation_settings import streamed_generation_enabled
        self.chunked = streamed_generation_enabled()
        self.chunked_label = QLabel(self.t("Parçalı Mod: ", "Chunked Mode: ") +
                                    (self.t("Açık", "On") if self.chunked else self.t("Kapalı", "Off")))
        self.directory = QLineEdit(settings.get("directory", ""))
        self.directory.setAccessibleName(self.t("Çıktı klasörü", "Output folder"))
        self.directory.setProperty(KEEP_FORM_WIDTH, True)
        self.directory.setPlaceholderText(self.t("Çıktı klasörü", "Output folder"))
        self.browse = QPushButton(self.t("Klasör seç...", "Choose folder..."))
        self.browse.clicked.connect(self.choose_directory)
        self.action_bar = QWidget()
        actions = QHBoxLayout(self.action_bar)
        actions.setContentsMargins(0, 0, 0, 0)
        self.build_button = self._apply_button(primary=True)
        self.variables_apply_button = self._apply_button(primary=True)
        self.start_button = QPushButton(self.t("Üret", "Generate"))
        self.start_button.setObjectName("DoeGenerate")
        self.start_button.setToolTip(self.t("Numuneleri üret ve kaydet", "Generate and save the samples"))
        self.start_button.setEnabled(False)
        self.start_button.clicked.connect(self._confirm_run)
        self.stop_button = QPushButton(self.t("Durdur", "Stop"))
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(self.stop_batch)
        self.results_button = QPushButton(self.t("Sonuçlar", "Results"))
        self.results_button.setToolTip(self.t("Sonuç klasörünü aç", "Open the results folder"))
        self.results_button.setEnabled(False)
        self.results_button.clicked.connect(self.open_results)
        self.slicer_button = QPushButton(self.t("Slicer'a aktar", "Send Slicer"))
        self.slicer_button.setToolTip(self.t("DoE sonuçlarından çerçeveli bir baskı tablası hazırla",
                                             "Prepare a framed build plate from DoE results"))
        self.slicer_button.clicked.connect(self.open_slicer_export)
        buttons = (self.stop_button, self.results_button, self.slicer_button, self.start_button)
        actions.addStretch()
        for button in buttons:
            actions.addWidget(button)
        self.progress = QProgressBar()
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.hide()
        self._build_doe_layout(settings, matrix_panel, actions)
        if settings.get("doe_splitter"):
            self.splitter.restoreState(QByteArray.fromBase64(settings["doe_splitter"].encode("ascii")))
        self.parameter_editor.changed.connect(self.invalidate)
        self._configure_density_pair(settings)
        self.mesh.textChanged.connect(self.invalidate)
        self.format.currentTextChanged.connect(self.invalidate)
        for button in (self.browse, *buttons):
            button.setAutoDefault(False)
        minimum = layout.minimumSize()
        if embedded:
            self.setMinimumSize(minimum)
        else:
            self.setMinimumSize(max(480, minimum.width()), max(440, minimum.height()))
            bind_window_size_state(self, self.window_state_key)

    def _configure_density_pair(self, settings):
        keys = self.parameter_editor.density_keys
        factors = self.parameter_editor.factors
        if not keys:
            return
        self._density_pair = keys
        saved_source = settings.get("density_source")
        selected = [key for key in keys if factors[key].variable.isChecked()]
        if saved_source not in keys:
            density = self.owner.inputs[keys[0]]
            if self._morph:
                previous = settings.get("axes", {}).get("morph_match_density", {})
                by_density = str(previous.get("fixed", previous.get("text", self.owner.inputs["morph_match_density"].isChecked()))).lower() != "false"
            else:
                by_density = self.owner._density_thickness_generation_source(density) != THICKNESS_SOURCE
            saved_source = selected[0] if len(selected) == 1 else keys[int(not by_density)]
        self._set_density_source(saved_source)
        self.parameter_editor.fixedEdited.connect(self._set_density_source)
        self.parameter_editor.variableEdited.connect(self._density_variable_edited)
        self._density_timer = QTimer(self, singleShot=True, interval=180)
        self._density_timer.timeout.connect(self._refresh_density_pair)
        self.parameter_editor.changed.connect(self._density_timer.start)
        self._density_timer.start()
        if self._morph:
            toggle = self.parameter_editor.inspector.copies[self.owner.inputs["morph_match_density"]]
            toggle.toggled.connect(self._morph_density_toggled)

    def _morph_density_toggled(self, by_density):
        self._set_density_source(self._density_pair[int(not by_density)])
        self._density_timer.start()
        self.invalidate()

    def _density_variable_edited(self, key, checked):
        if checked:
            self._set_density_source(key)

    def _set_density_source(self, key):
        if key not in self._density_pair:
            return
        self._density_source = key
        self.parameter_editor.set_density_source(self._density_pair, key)
        if self._morph:
            toggle = self.parameter_editor.inspector.copies[self.owner.inputs["morph_match_density"]]
            with QSignalBlocker(toggle):
                toggle.setChecked(key == self._density_pair[0])
            hint = self.parameter_editor.inspector.findChild(QLabel, "morph_density_hint")
            if hint is not None:
                hint.setText(self.t("Hedef yoğunluktan hesaplanan kalınlık.", "Estimated thickness from target density.")
                             if toggle.isChecked() else
                             self.t("Sac kalınlığından hesaplanan yoğunluk.", "Estimated density from sheet thickness."))
        for other in self._density_pair:
            if other != key:
                self.parameter_editor.factors[other].variable.setChecked(False)

    def _density_deriver(self):
        if self._density_source is None:
            return None
        return dependent_density_values(self.owner, self.fields, *self._density_pair, self._density_source,
                                        self.format.currentText())

    def _refresh_density_pair(self):
        if self._running or naming_context(self.owner) != self.context:
            return
        try:
            values = {key: factor.values()[0] for key, factor in self.parameter_editor.factors.items()
                      if key not in self._density_pair or key == self._density_source}
            for key, value in self._density_deriver()(values).items():
                self.parameter_editor.show_derived_value(key, value)
        except (ValueError, KeyError):
            # An incomplete edit cannot supply an estimate yet. Matrix validation
            # will report invalid inputs if the user tries to apply them.
            logging.getLogger(__name__).debug("Density estimate skipped for incomplete edit", exc_info=True)

    def _build_doe_layout(self, settings, matrix_panel, actions):
        from resources import image_asset_path

        mesh_group = self.parameter_editor.add_section(self.t("Ağ", "Mesh"))
        mesh_row = QHBoxLayout()
        self.mesh_label = QLabel()
        self.mesh_label.setBuddy(self.mesh)
        mesh_row.addWidget(self.mesh_label, 1)
        self.auto_mesh = QPushButton(STICKY_AUTO_MESH_BUTTON_TEXT, self)
        self.auto_mesh.setObjectName("DoeAutoMesh")
        self.auto_mesh.setAutoDefault(False)
        self.auto_mesh.setToolTip(self.t("Aralığı her numune için otomatik hesapla.",
                                         "Calculate the spacing automatically for each sample."))
        self.auto_mesh.setCheckable(True)
        self.auto_mesh.setChecked(settings.get("auto_mesh", True))
        configure_command_button(self.auto_mesh, 80, height=25)
        self.mesh_quality = _NoScrollComboBox(self.parameter_editor)
        self.mesh_quality.setAccessibleName(self.t("Otomatik ağ kalitesi", "Auto Mesh quality"))
        self.mesh_quality.setToolTip(self.t("Fine daha ayrıntılı, Coarse daha seyrek örnekleme yapar.",
                                           "Fine samples more densely. Coarse uses fewer mesh points."))
        for label, quality in AUTO_MESH_QUALITY_ITEMS:
            self.mesh_quality.addItem(label, quality)
        quality = settings.get(AUTO_MESH_QUALITY_KEY, self.owner._auto_mesh_quality())
        index = self.mesh_quality.findData(quality)
        self.mesh_quality.setCurrentIndex(index if index >= 0 else self.mesh_quality.findData(AUTO_MESH_DEFAULT_QUALITY))
        self.mesh_quality.currentIndexChanged.connect(self.invalidate)
        self.mesh_values = create_mode_stack(self, 0)
        self.mesh_values.setFixedWidth(self.mesh.width())
        self.mesh_values.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.mesh_values.addWidget(self.mesh)
        self.mesh_values.addWidget(QLabel(self.t("Numuneye göre", "Per sample")))
        mesh_row.addWidget(self.mesh_values)
        self.auto_mesh.toggled.connect(self._update_mesh_controls)
        self.auto_mesh.toggled.connect(self.invalidate)
        mesh_group.body.addLayout(mesh_row)
        inspector_actions = QHBoxLayout()
        inspector_actions.setSpacing(4)
        inspector_actions.addStretch()
        self.format.setFixedSize(104, 25)
        self.format.setToolTip(self.format.accessibleName())
        inspector_actions.addWidget(self.format)
        inspector_actions.addWidget(self.auto_mesh)
        inspector_actions.addWidget(self.mesh_quality)
        inspector_actions.addWidget(self.build_button)
        self.parameter_editor.layout().addLayout(inspector_actions)
        self.parameter_editor.layout().setContentsMargins(0, 0, 0, 0)
        self.parameter_editor.layout().setSpacing(4)
        self.parameter_editor.setMinimumWidth(395)
        self._update_mesh_controls()
        self.format.currentTextChanged.connect(self._update_mesh_controls)

        right = QWidget()
        layout = QVBoxLayout(right)
        layout.setContentsMargins(0, 0, 0, 0)
        self.variables_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.variables_splitter.setChildrenCollapsible(False)
        self.variables_splitter.setHandleWidth(9)
        variables_panel = QWidget()
        variables_layout = QVBoxLayout(variables_panel)
        variables_layout.setContentsMargins(0, 0, 0, 0)
        variables_layout.setSpacing(4)
        variables_title = self.t("Değişkenler", "Variables")
        self.parameter_editor.variables.setAccessibleName(variables_title)
        variables_layout.addWidget(self._pane_heading(variables_title))
        variables_layout.addWidget(self.parameter_editor.variables, 1)
        variables_layout.addWidget(self.variables_apply_button, alignment=Qt.AlignmentFlag.AlignRight)
        self.variables_splitter.addWidget(variables_panel)
        self.variables_splitter.addWidget(matrix_panel)
        self.variables_splitter.setStretchFactor(1, 1)
        self.variables_splitter.setSizes([370, 480])
        inner_state = settings.get("doe_variables_splitter")
        if inner_state:
            self.variables_splitter.restoreState(QByteArray.fromBase64(inner_state.encode("ascii")))
        layout.addWidget(self.variables_splitter, 1)
        matrix_panel.layout().addWidget(self.status)
        matrix_panel.layout().addWidget(self.action_bar)
        self.splitter.setHandleWidth(9)
        self.splitter.addWidget(right)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([410, 760])
        actions.setSpacing(4)
        self.run_settings = QPushButton(QIcon(str(image_asset_path("doe_run_settings.svg"))), "")
        label = self.t("Üretim ayarları", "Generation settings")
        self.run_settings.setAccessibleName(label)
        self.run_settings.setToolTip(label)
        self.run_settings.setAutoDefault(False)
        self.run_settings.setFixedSize(25, 25)
        self.run_settings.clicked.connect(self._edit_run_settings)
        actions.insertWidget(1, self.run_settings)
        for button in (self.stop_button, self.results_button):
            button.setFixedSize(64, 25)
        self.start_button.setFixedSize(122, 25)
        self.slicer_button.setMinimumWidth(92)
        self.slicer_button.setFixedHeight(25)
        self.progress.setParent(self.action_bar)
        self.progress.hide()

        self.run_options = QDialog(self)
        self.run_options.setObjectName("DoeRunSettings")
        self.run_options.setWindowTitle(label)
        self.run_options.setMinimumWidth(450)
        self.run_options.setStyleSheet(doe_stylesheet())
        run_layout = QVBoxLayout(self.run_options)
        run_layout.setContentsMargins(8, 8, 8, 8)
        run_layout.setSpacing(6)
        form = QFormLayout()
        form.setVerticalSpacing(3)
        folder = QHBoxLayout()
        folder.addWidget(self.directory, 1)
        self.browse.setAutoDefault(False)
        folder.addWidget(self.browse)
        folder_label = QLabel(self.directory.accessibleName())
        folder_label.setBuddy(self.directory)
        form.addRow(folder_label, folder)
        form.addRow(self.chunked_label)
        run_layout.addLayout(form)
        run_layout.addStretch()
        self.run_buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.run_buttons.accepted.connect(self._accept_run_options)
        self.run_buttons.rejected.connect(self.run_options.reject)
        confirm = self.run_buttons.button(QDialogButtonBox.StandardButton.Ok)
        confirm.setObjectName("DoePrimary")
        cancel = self.run_buttons.button(QDialogButtonBox.StandardButton.Cancel)
        cancel.setText(self.t("Vazgeç", "Cancel"))
        for button in (confirm, cancel):
            button.setAutoDefault(False)
            button.setFixedSize(80, 25)
        self.options_error = QLabel()
        run_layout.addWidget(self.options_error)
        run_layout.addWidget(self.run_buttons)

    @staticmethod
    def _pane_heading(title, detail=None):
        heading = QWidget()
        heading.setObjectName("DoePaneHeading")
        heading.setFixedHeight(28)
        layout = QHBoxLayout(heading)
        layout.setContentsMargins(8, 0, 8, 0)
        label = QLabel(title)
        label.setObjectName("DoePaneTitle")
        layout.addWidget(label)
        layout.addStretch()
        if detail is not None:
            layout.addWidget(detail)
        return heading

    def _update_mesh_controls(self):
        label = self.t("Ağ boyutu (mm)", "Mesh size (mm)")
        tooltip = ""
        if self._morph and self.format.currentText() == MESH_EXPORT_FORMAT_STL:
            label = self.t("STL çözünürlüğü (mm)", "STL resolution (mm)")
            tooltip = self.t("Örnekleme aralığı. Küçük değerler daha ayrıntılı STL üretir.",
                             "Sampling spacing. Smaller values produce a finer STL.")
        supports_auto = self.format.currentText() != STEP_GENERATION_FORMAT
        automatic = self._uses_auto_mesh()
        self.auto_mesh.setVisible(supports_auto)
        self.mesh_quality.setVisible(supports_auto)
        self.mesh_quality.setEnabled(automatic)
        self.mesh_values.setCurrentIndex(int(automatic))
        self.mesh_label.setText(label)
        self.mesh_label.setToolTip(tooltip)
        self.mesh.setAccessibleName(label)
        self.mesh.setToolTip(tooltip)

    def _uses_auto_mesh(self):
        return self.format.currentText() != STEP_GENERATION_FORMAT and self.auto_mesh.isChecked()

    def _apply_button(self, primary=False):
        button = QPushButton(self.t("Uygula", "Apply"))
        if primary:
            button.setObjectName("DoePrimary")
        button.setToolTip(self.t("Deney matrisini oluştur", "Build the experiment matrix"))
        button.setAutoDefault(False)
        button.setFixedHeight(25)
        button.clicked.connect(self.build_matrix)
        return button

    def _set_status(self, message):
        self.status.setText(message)
        self.status.setVisible(bool(message))

    def _edit_run_settings(self):
        self._show_run_options(False)

    def _confirm_run(self):
        self._show_run_options(True)

    def _show_run_options(self, run):
        previous = self.directory.text()
        self._run_requested = run
        self.options_error.clear()
        self.run_buttons.button(QDialogButtonBox.StandardButton.Ok).setText(
            self.start_button.text() if run else self.t("Kaydet", "Save"))
        if self.run_options.exec() == QDialog.DialogCode.Accepted:
            if run:
                self.start_batch()
            elif self.plan is not None:
                self.build_matrix()
        else:
            self.directory.setText(previous)

    def _accept_run_options(self):
        if self._run_requested and not self.directory.text().strip():
            self.options_error.setText(self.t("Çıktı klasörünü seçin.", "Choose an output folder."))
        else:
            self.run_options.accept()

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

    def t(self, turkish, english):
        return turkish if self.tr_mode else english

    def invalidate(self, *args):
        if not hasattr(self, "start_button") or self._running:
            return
        self.plan = None
        self.start_button.setEnabled(False)
        self._set_matrix(None, {})
        self.matrixReady.emit(False)
        self._set_status(self.t("Ayarlar değişti. Matrisi yeniden oluşturun.", "Settings changed. Rebuild the matrix."))

    def choose_directory(self):
        directory = QFileDialog.getExistingDirectory(
            self, self.browse.text(), self.directory.text(),
            QFileDialog.Option.ShowDirsOnly | QFileDialog.Option.DontUseNativeDialog,
        )
        if directory:
            self.directory.setText(directory)

    def open_results(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._results_directory)))

    def open_slicer_export(self):
        from services.doe_slicer_plate import export_doe_plate, load_doe_samples
        from services.file_dialog_history import get_open_file_name
        from ui_components.doe_slicer_dialog import DoeSlicerDialog

        manifest = getattr(self, "manifest_path", None) if getattr(self, "_saved", 0) else None
        if manifest is None:
            filename = get_open_file_name(
                self, self.t("DoE sonuçlarını seç", "Choose DoE results"),
                str(Path(self.directory.text().strip()).expanduser() / "batch.csv"), "DoE (*.csv)",
            )
            if not filename:
                return
            manifest = Path(filename)
        try:
            samples = load_doe_samples(manifest)
        except (OSError, ValueError) as error:
            self._set_status(str(error))
            return
        if not samples:
            self._set_status(self.t("Kaydedilmiş numune yok.", "There are no saved samples."))
            return
        dialog = DoeSlicerDialog(self, manifest, samples)
        try:
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
            destination, copies, open_in_slicer = dialog.selection
        finally:
            dialog.deleteLater()
        app = self.owner
        translate = self.t
        preparing = self.t("DoE baskı tablası hazırlanıyor...", "Preparing DoE build plate...")

        def finished(path):
            from shiboken6 import isValid
            from ui_components.doe_slicer_dialog import open_doe_plate

            message = translate(f"Tabla kaydedildi: {path}", f"Build plate saved: {path}")
            if open_in_slicer and not open_doe_plate(app, path):
                message = translate(f"Slicer açılamadı. Tabla kaydedildi: {path}",
                                    f"Could not open the slicer. Build plate saved: {path}")
            app.status.setText(message)
            if isValid(self) and not self._running:
                self._set_status(message)

        def failed(reason):
            from shiboken6 import isValid

            message = translate(f"Tabla hazırlanamadı: {reason}", f"Build plate export failed: {reason}")
            app.status.setText(message)
            if isValid(self) and not self._running:
                self._set_status(message)

        if app._start_background_task(
            "doe-slicer-plate", preparing, lambda cancel: export_doe_plate(destination, copies, cancel),
            finished, failed, cancellable=True,
        ):
            self._set_status(preparing)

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
            self._check_workspace()
            automatic = self._uses_auto_mesh()
            mesh_value = None if automatic else self._mesh_value()
            from mode_catalog import NON_GENERATIVE_MODES
            if self.owner.current_mode in NON_GENERATIVE_MODES or self.owner.current_mode in self.owner.placeholder_modes:
                raise ValueError("This workspace does not provide parametric model generation.")
            axes = []
            for key, label, _, widget in self.fields:
                try:
                    values = ((None,) if key in self._density_pair and key != self._density_source
                              else self.parameter_editor.values(key))
                except ValueError as error:
                    raise ValueError(f"{label}: {error}") from error
                axes.append(SampleAxis(key, label, values))
            present = {axis.key for axis in axes}
            axes.append(SampleAxis(self._mesh_key, self.mesh_label.text(), (mesh_value,)))
            present.add(self._mesh_key)
            mesh_keys = {self._mesh_key}
            raw_fields = {key: (label, value) for key, label, value in form_fields(self.owner)}
            for field in self.rule.get("fields", []):
                key = field["key"]
                if key not in present and key in raw_fields:
                    label, value = raw_fields[key]
                    if key.endswith("_mesh"):
                        mesh_keys.add(key)
                        value = mesh_value
                    axes.append(SampleAxis(key, label, (value,)))
            extension = ".step" if self.format.currentText() == STEP_GENERATION_FORMAT else MESH_EXPORT_EXTENSION_BY_FORMAT[self.format.currentText()]
            directory = Path(self.directory.text().strip()).expanduser() if self.directory.text().strip() else None
            existing = [path.name for path in directory.iterdir()] if directory and directory.is_dir() else []
            density_deriver = self._density_deriver()
            quality = self.mesh_quality.currentData() if automatic else None
            derived_keys = set(self._density_pair) - {self._density_source}
            density_control = self._density_control()
            output_format = self.format.currentText()
            if automatic:
                derived_keys.update(mesh_keys)

            def derive_values(values):
                derived = density_deriver(values) if density_deriver else {}
                if automatic:
                    spacing = sample_auto_mesh_spacing(
                        self.owner, self.fields, {**values, **derived}, output_format, quality,
                        density_control=density_control,
                    )
                    derived.update(dict.fromkeys(mesh_keys, spacing))
                return derived

            self.plan = SamplePlan(axes, self.rule, extension, existing, default_names=True,
                                   derive_values=derive_values if derived_keys else None, derived_keys=derived_keys)
            self.plan.values(0)
            labels = {axis.key: axis.label for axis in axes}
            self._set_matrix(self.plan, labels)
            self.progress.setRange(0, self.plan.count)
            self.progress.setValue(0)
            self._set_status("")
            self.start_button.setEnabled(True)
            self.matrixReady.emit(True)
            return True
        except (ValueError, OSError) as error:
            self.plan = None
            self.start_button.setEnabled(False)
            self._set_matrix(None, {})
            self.matrixReady.emit(False)
            self._set_status(str(error))
            return False

    def _set_matrix(self, plan, labels):
        self._restoring_matrix_widths = True
        try:
            text = ""
            if plan is not None:
                count = self.locale().toString(plan.count)
                text = self.t(f"{count} deney", f"{count} experiment" if plan.count == 1 else f"{count} experiments")
            self.matrix_count.setText(text)
            previous = self.matrix_model
            variable_keys = None
            if self._morph:
                variable_keys = {key for key, factor in self.parameter_editor.factors.items()
                                 if factor.variable.isChecked()}
            elif not any(field["key"] == self._mesh_key for field in self.rule.get("fields", [])):
                variable_keys = labels.keys() - {self._mesh_key}
            self.matrix_model = SampleMatrixModel(plan, labels, self.matrix, self.tr_mode, variable_keys=variable_keys)
            self.matrix.setModel(self.matrix_model)
            self.matrix.verticalHeader().setVisible(plan is not None)
            if previous is not None:
                previous.deleteLater()
            header = self.matrix.horizontalHeader()
            header.setMinimumSectionSize(45)
            for column, key in enumerate(self.matrix_model.column_keys):
                label = self.matrix_model.headerData(column, Qt.Orientation.Horizontal)
                needed = header.fontMetrics().horizontalAdvance(label) + 16
                if key == TPMS_MORPHOLOGY_KEY:
                    choices = self.parameter_editor.factors[key].choices
                    metrics = self.matrix.fontMetrics()
                    needed = max(needed, max(map(metrics.horizontalAdvance, choices)) + 16)
                default = {"_filename": 90 if plan else 48, "_status": 51}.get(key, 88)
                width = self._matrix_widths.get(key, max(default, needed))
                self.matrix.setColumnWidth(column, max(45, min(2000, width)))
        finally:
            self._restoring_matrix_widths = False

    def _matrix_column_resized(self, column, _old_width, width):
        if not self._restoring_matrix_widths and self.matrix_model is not None and width > 0:
            self._matrix_widths[self.matrix_model.column_keys[column]] = width

    def _save_settings(self):
        try:
            mesh_value = self._mesh_value()
        except ValueError:
            mesh_value = self._last_mesh_value
        settings = self.parameter_editor.settings()
        if self._density_source is not None:
            settings["density_source"] = self._density_source
        settings["auto_mesh"] = self.auto_mesh.isChecked()
        settings[AUTO_MESH_QUALITY_KEY] = self.mesh_quality.currentData()
        save_rule(self.context, {**settings, "mesh": mesh_value, "format": self.format.currentText(),
                                "directory": self.directory.text(), "matrix_widths": self._matrix_widths,
                                "doe_splitter": bytes(self.splitter.saveState().toBase64()).decode("ascii"),
                                "doe_variables_splitter": bytes(self.variables_splitter.saveState().toBase64()).decode("ascii")},
                  self._settings_path)

    def start_batch(self):
        if self._running:
            return
        if self.owner.generation_lifecycle.has_active_thread() or self.owner.generation_lifecycle.has_pending_request():
            self._set_status(self.t("Once devam eden uretimin bitmesini bekleyin.", "Wait for the current generation to finish first."))
            return
        try:
            if not self.directory.text().strip():
                raise ValueError(self.t("Cikti klasoru secin.", "Choose an output folder."))
            self.output_directory = Path(self.directory.text().strip()).expanduser().resolve()
            self.output_directory.mkdir(parents=True, exist_ok=True)
            if not self.build_matrix():
                return
            self._save_settings()
            self.manifest_path = self.output_directory / f"batch_{uuid4().hex[:12]}.csv"
            self._journal = self.manifest_path.open("x", encoding="utf-8-sig", newline="")
            self._csv = csv.writer(self._journal)
            self._csv.writerow(["Sample", "Filename", "Status", "Mesh_mm", "Format", "Parameters", "Files", "Error"])
            self._journal.flush()
            self._results_directory = self.output_directory
            self.results_button.setEnabled(True)
        except (OSError, ValueError) as error:
            self._set_status(str(error))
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
                       self.build_button, self.variables_apply_button, self.start_button,
                       self.run_settings, self.parameter_editor.variables,
                       self.slicer_button):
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
            self._set_status(f"{self._index + 1}/{self.plan.count} - {path.name}")
            self.matrix_model.set_status(self._index, "Generating")
            first_column = self.matrix.horizontalHeader().logicalIndex(0)
            index = self.matrix_model.index(self._index, first_column)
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
                logging.getLogger(__name__).warning("Could not remove incomplete batch output", exc_info=True)
            self._finish(str(error))

    def _check_workspace(self):
        if naming_context(self.owner) != self.context:
            raise ValueError(self.t("Üretim sekmesi değişti. DoE penceresini yeniden açın.",
                                    "The generation tab changed. Reopen the DoE window."))

    def _density_control(self):
        if self._density_source is not None:
            density = self._density_pair[0]
            return density, density == self._density_source
        return None

    def _sample_inputs(self, index, *, preview=False):
        self._check_workspace()
        values = self.plan.values(index)
        quality = self.mesh_quality.currentData() if self._uses_auto_mesh() else None
        return prepare_sample(self.owner, self.fields, values, values[self._mesh_key], self.format.currentText(),
                              preview=preview, density_control=self._density_control(), auto_mesh_quality=quality)

    def _record(self, status, paths, error=""):
        values = self.plan.values(self._index)
        mesh_value = values[self._mesh_key]
        self._csv.writerow([self._index + 1, self.plan.filenames[self._index], status, mesh_value,
                            self.format.currentText(), json.dumps(values, ensure_ascii=False),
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
        self._set_status(self.t("Durduruluyor...", "Stopping..."))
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
        self._set_status(f"{state} - {self._saved}/{self.plan.count}\n{self.manifest_path}")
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
        if self._density_pair:
            self._density_timer.stop()
        try:
            self._save_settings()
        except OSError:
            logging.getLogger(__name__).warning("Could not save batch settings", exc_info=True)
        if not self.embedded:
            super().done(result)
