"""Inspect current form fields and edit their persistent naming order."""

import re

from PySide6.QtCore import QByteArray, QEvent, QRect, QSignalBlocker, Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
    QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QScrollArea,
    QSpinBox, QDoubleSpinBox, QVBoxLayout, QWidget, QTabWidget, QSplitter,
    QStyledItemDelegate, QStyle, QStyleOptionViewItem, QStackedWidget,
)

from ui_components.form_controls import KEEP_FORM_WIDTH

from ui_components.custom_widgets import _NoScrollComboBox
from ui_components.navigation_constants import MAIN_MODE_TAB_HEIGHT
from ui_components.navigation_styles import mode_selector_style

from services.sample_naming import load_rules, sample_name, save_rule
from services.app_data_paths import app_data_file
from services.window_size_state import bind_window_size_state


_FIELD_LABELS = {"tpms": "Material", "family": "Family", "name": "Name",
                 "cell": "Cell Size", "density": "Density", "eq": "Equation",
                 "lattice_variant": "Form", "density_mode": "Density / Thickness"}


def naming_context(owner):
    return f"{getattr(owner, 'current_main_tab', '')}/{getattr(owner, 'current_mode', '')}"


def _walk(widget):
    yield widget
    if isinstance(widget, (QTabWidget, QStackedWidget)):
        if widget.currentWidget() is not None:
            yield from _walk(widget.currentWidget())
        return
    if isinstance(widget, QScrollArea):
        if widget.widget():
            yield from _walk(widget.widget())
        return
    if widget.layout():
        yield from _walk_layout(widget.layout())
    else:
        for child in widget.findChildren(QWidget, options=Qt.FindChildOption.FindDirectChildrenOnly):
            yield from _walk(child)


def _walk_layout(layout):
    for index in range(layout.count()):
        item = layout.itemAt(index)
        if item.widget():
            yield from _walk(item.widget())
        elif item.layout():
            yield from _walk_layout(item.layout())


def active_mode_form(owner):
    if not hasattr(owner, "stacked_widget"):
        return None
    index = getattr(owner, "page_index_by_mode", {}).get(owner.current_mode)
    return (owner.stacked_widget.widget(index) if index is not None
            else owner.stacked_widget.currentWidget())


def form_fields(owner, include_widgets=False, *, include_inactive=False):
    """List editable parameters of the active mode, including collapsed groups."""
    if not hasattr(owner, "stacked_widget"):
        return []
    known = {id(widget): key for key, widget in getattr(owner, "inputs", {}).items()}
    state = getattr(owner, "sequential_pages", {}).get(owner.current_mode)
    if state:
        for group in ("structures", "merges"):
            for index, region in enumerate(getattr(state, group)):
                for key, widget in region.items():
                    if isinstance(widget, QWidget):
                        known[id(widget)] = f"{group}.{index}.{key}"
    result, seen, counts = [], set(), {}
    root = active_mode_form(owner)
    if root is None:
        return []
    for widget in _walk(root):
        if id(widget) in seen:
            continue
        seen.add(id(widget))
        if not isinstance(widget, (QLineEdit, QComboBox, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QCheckBox)):
            continue
        # A spinbox/combo owns an internal editor which is not another parameter.
        if isinstance(widget, QLineEdit) and isinstance(widget.parentWidget(), (QComboBox, QSpinBox, QDoubleSpinBox)):
            continue
        key = known.get(id(widget))
        if key and key.endswith("_live_preview"):
            continue
        if not include_inactive and (
            not widget.isEnabled() or (hasattr(widget, "isReadOnly") and widget.isReadOnly())
        ):
            continue
        if isinstance(widget, QComboBox) and not widget.isEditable() and widget.count() < 2:
            continue
        meta = getattr(owner, "input_meta", {}).get(key, {})
        label_widget = meta.get("label")
        label = label_widget.text() if label_widget is not None else meta.get("base_text", "")
        if key and key.startswith(("structures.", "merges.")):
            field_key = key.split(".", 2)[2]
            label = _FIELD_LABELS.get(field_key, field_key.replace("_", " ").title())
        if not label and isinstance(widget, QCheckBox):
            label = widget.text()
        if not label:
            parent = widget.parentWidget()
            labels = parent.findChildren(QLabel, options=Qt.FindChildOption.FindDirectChildrenOnly) if parent else []
            # Labels next to a field take priority over section titles and units.
            labels = [item for item in labels if item.text().strip() not in {"", "mm", "%", "deg"}]
            preceding = [item for item in labels if item.y() <= widget.y() and item.x() < widget.x()]
            label = max(preceding, key=lambda item: (item.y(), item.x())).text() if preceding else ""
        if not label and key:
            label = key.removeprefix(owner.current_mode + "_").replace("_", " ").title()
        label = re.sub(r"<[^>]*>", "", label).strip(" :") or (key or widget.objectName()).replace("_", " ")
        if not label:
            continue
        if not key:
            base = widget.objectName() or label
            counts[base] = counts.get(base, 0) + 1
            key = f"form.{base}.{counts[base]}"
        if key.startswith(("structures.", "merges.")):
            group, index, _ = key.split(".", 2)
            label = f"{group.title()} {int(index) + 1}: {label}"
        value = owner._serialize_widget_value(widget)
        if value is not None:
            result.append((key, label, value, widget) if include_widgets else (key, label, value))
    return result


def naming_snapshot(owner):
    return {"context": naming_context(owner), "values": {key: value for key, _, value in form_fields(owner)}}


def configured_name(owner, snapshot=None):
    snapshot = snapshot or naming_snapshot(owner)
    rule = load_rules().get(snapshot["context"], {})
    return sample_name(rule, snapshot["values"])


class _NamingCheckDelegate(QStyledItemDelegate):
    """Center the indicator without the standard item text spacing."""

    def paint(self, painter, option, index):
        check_option = QStyleOptionViewItem(option)
        self.initStyleOption(check_option, index)
        background = QStyleOptionViewItem(check_option)
        background.features &= ~QStyleOptionViewItem.ViewItemFeature.HasCheckIndicator
        style = option.widget.style()
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, background, painter, option.widget)
        width = style.pixelMetric(QStyle.PixelMetric.PM_IndicatorWidth, check_option, option.widget)
        height = style.pixelMetric(QStyle.PixelMetric.PM_IndicatorHeight, check_option, option.widget)
        check_option.rect = QRect(option.rect.x() + (option.rect.width() - width) // 2,
                                  option.rect.y() + (option.rect.height() - height) // 2, width, height)
        check_option.state &= ~(QStyle.StateFlag.State_On | QStyle.StateFlag.State_Off)
        check_option.state |= (QStyle.StateFlag.State_On if index.data(Qt.ItemDataRole.CheckStateRole) in (Qt.CheckState.Checked, Qt.CheckState.Checked.value)
                               else QStyle.StateFlag.State_Off)
        style.drawPrimitive(QStyle.PrimitiveElement.PE_IndicatorItemViewItemCheck,
                            check_option, painter, option.widget)

    def editorEvent(self, event, model, option, index):
        if not index.flags() & Qt.ItemFlag.ItemIsEnabled:
            return False
        if event.type() == QEvent.Type.MouseButtonRelease:
            if event.button() != Qt.MouseButton.LeftButton or not option.rect.contains(event.position().toPoint()):
                return False
        elif event.type() == QEvent.Type.KeyPress:
            if event.key() not in (Qt.Key.Key_Space, Qt.Key.Key_Select):
                return False
        else:
            return False
        checked = index.data(Qt.ItemDataRole.CheckStateRole) in (Qt.CheckState.Checked, Qt.CheckState.Checked.value)
        return model.setData(index, Qt.CheckState.Unchecked if checked else Qt.CheckState.Checked,
                             Qt.ItemDataRole.CheckStateRole)


class SampleNamingDialog(QDialog):
    def __init__(self, owner):
        from PySide6.QtWidgets import QHeaderView, QTableWidget, QTableWidgetItem, QLayout
        from ui_components.sample_naming_blocks import NamingBlocks
        from ui_components.sample_naming_styles import naming_stylesheet, compact_naming_widgets
        super().__init__(owner)
        self.owner = owner
        self.setObjectName("SampleNamingDialog")
        self.setWindowFlag(Qt.WindowType.WindowMinMaxButtonsHint)
        self.context = naming_context(owner)
        self.fields = form_fields(owner)
        self.values = {key: value for key, _, value in self.fields}
        self.field_labels = {key: label for key, label, _ in self.fields}
        tr = owner.current_language == "TR"
        self.tr_mode = tr
        self.setWindowTitle(("Deney Tasarımı" if tr else "Experimental Design") + " · Gitterburg")
        self.resize(1180, 780)
        self.setMinimumSize(480, 400)
        self.setStyleSheet(naming_stylesheet())
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(2, 1, 2, 1)
        root_layout.setSpacing(2)
        self.studio_header = QWidget()
        self.studio_header.setObjectName("DoeHeader")
        self.studio_header.hide()
        self.studio_header_layout = QHBoxLayout(self.studio_header)
        self.studio_header_layout.setContentsMargins(8, 0, 3, 0)
        self.studio_header_layout.setSpacing(4)
        self.rename_button = QPushButton("Yeniden adlandır" if tr else "Rename")
        self.rename_button.setAutoDefault(False)
        self.studio_header_layout.addStretch()
        self.studio_header_layout.addWidget(self.rename_button)
        self.rename_button.clicked.connect(self._open_rename)
        self.rename_button.setEnabled(False)
        root_layout.addWidget(self.studio_header)
        self.tabs = QTabWidget()
        self.tabs.setObjectName("SampleSettingsTabs")
        self.tabs.setDocumentMode(True)
        self.tabs.tabBar().setExpanding(False)
        self.naming_page = QWidget()
        self.batch_page = QWidget()
        self.tabs.addTab(self.naming_page, "Otomatik isimlendirme" if tr else "Automatic naming")
        self.tabs.addTab(self.batch_page, "Deney matrisi" if tr else "DoE")
        root_layout.addWidget(self.tabs, 1)
        self.batch_layout = QVBoxLayout(self.batch_page)
        self.batch_layout.setContentsMargins(0, 0, 0, 0)
        self.batch = None
        self._pending_close_result = QDialog.DialogCode.Rejected
        outer = QVBoxLayout(self.naming_page)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        body = QWidget()
        body.setObjectName("NamingBody")
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)
        layout = QVBoxLayout(body)
        layout.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(2)
        self.splitter = QSplitter(Qt.Orientation.Vertical)
        self.splitter.setChildrenCollapsible(False)
        layout.addWidget(self.splitter, 1)
        parameter_panel = QWidget()
        layout = QVBoxLayout(parameter_panel)
        self.splitter.addWidget(parameter_panel)
        self._heading(layout, "1  Parametre ekle" if tr else "1  Add parameters")
        self.search = QLineEdit()
        self.search.setProperty(KEEP_FORM_WIDTH, True)
        self.search.setPlaceholderText("Parametre ara..." if tr else "Search parameters...")
        search_row = QHBoxLayout()
        self.filter_column = _NoScrollComboBox()
        for label, column in (("Tum sutunlar" if tr else "All columns", -1),
                              ("Parametre" if tr else "Parameter", 0), ("Ad" if tr else "Name", 1),
                              ("Deger" if tr else "Value", 2)):
            self.filter_column.addItem(label, column)
        self.filter_column.setMaximumWidth(120)
        search_row.addWidget(self.filter_column)
        search_row.addWidget(self.search, 1)
        layout.addLayout(search_row)
        self.available = QTableWidget(len(self.fields), 5)
        self.available.setObjectName("NamingAvailable")
        self.available.setHorizontalHeaderLabels(["Parametre" if tr else "Parameter",
                                                  "Ad" if tr else "Name", "Deger" if tr else "Value",
                                                  "", ""])
        self.available.horizontalHeaderItem(3).setToolTip("Sec" if tr else "Use")
        self.available.setItemDelegateForColumn(3, _NamingCheckDelegate(self.available))
        self.available.setShowGrid(False)
        self.available.setAlternatingRowColors(True)
        self.available.verticalHeader().hide()
        self.available.verticalHeader().setDefaultSectionSize(24)
        self.available.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.available.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        header = self.available.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        header.moveSection(3, 0)
        check_width = self.available.style().pixelMetric(QStyle.PixelMetric.PM_IndicatorWidth) + 16
        header.setMinimumSectionSize(4)
        header.resizeSection(3, check_width)
        header.setStretchLastSection(False)
        self._column_state_path = app_data_file("sample_naming_layout.json")
        layout_state = load_rules(self._column_state_path).get(self.context, {})
        widths = layout_state.get("widths", [180, 160, 90])
        if not isinstance(widths, list) or len(widths) != 3:
            widths = [180, 160, 90]
        for column, width in enumerate(widths):
            self.available.setColumnWidth(column, max(40, min(2000, width)) if isinstance(width, int) else 160)
        self.available.setMinimumHeight(100)
        for row, (key, label, value) in enumerate(self.fields):
            item = QTableWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, key)
            item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            self.available.setItem(row, 0, item)
            self.available.setItem(row, 1, QTableWidgetItem(label))
            item = QTableWidgetItem(str(value))
            item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            self.available.setItem(row, 2, item)
            for column in range(3):
                self.available.item(row, column).setToolTip(self.available.item(row, column).text())
            check = QTableWidgetItem("")
            check.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsUserCheckable)
            check.setCheckState(Qt.CheckState.Unchecked)
            check.setToolTip("Isme ekle" if tr else "Include in name")
            self.available.setItem(row, 3, check)
            filler = QTableWidgetItem("")
            filler.setFlags(Qt.ItemFlag.NoItemFlags)
            self.available.setItem(row, 4, filler)
        layout.addWidget(self.available, 3)
        self.available_count = QLabel()
        self.available_count.setObjectName("NamingHint")
        self.available_count.hide()
        layout.addWidget(self.available_count)
        self.add_button = QPushButton("+  Siraya ekle" if tr else "+  Add to sequence")
        self.add_button.setObjectName("NamingPrimary")
        self.add_button.clicked.connect(self.add_selected)
        search_row.addWidget(self.add_button)
        sequence_panel = QWidget()
        layout = QVBoxLayout(sequence_panel)
        self.splitter.addWidget(sequence_panel)
        sequence_header = QHBoxLayout()
        title = QLabel("2  Isim sirasi" if tr else "2  Naming sequence")
        title.setObjectName("NamingSection")
        sequence_header.addWidget(title)
        self.sequence_count = QLabel()
        self.sequence_count.setObjectName("NamingHint")
        sequence_header.addWidget(self.sequence_count)
        sequence_header.addStretch()
        self.remove_button = QPushButton("Kaldir" if tr else "Remove")
        self.remove_button.clicked.connect(self.remove_selected)
        sequence_header.addWidget(self.remove_button)
        layout.addLayout(sequence_header)
        self.sequence = NamingBlocks()
        self.sequence.setToolTip("Kutulari surukleyerek siralamayi degistirin." if tr else "Drag blocks to change their order.")
        layout.addWidget(self.sequence, 2)
        self.block_name = QLineEdit()
        self.block_name.setMinimumWidth(70)
        self.block_name.setPlaceholderText("Blok adi" if tr else "Block name")
        self.block_name.setToolTip("Secili blogun adini duzenle" if tr else "Edit the selected block name")
        sequence_header.insertWidget(2, self.block_name, 1)
        rule = load_rules().get(self.context, {})
        options = QHBoxLayout()
        self.separator = _NoScrollComboBox()
        self.separator.setFixedWidth(70)
        for label, value in (("-", "-"), ("_", "_"), ("Yok" if tr else "None", "")):
            self.separator.addItem(label, value)
        self.separator.setCurrentIndex(max(0, self.separator.findData(rule.get("separator", "-"))))
        options.addWidget(QLabel("Ayirici" if tr else "Separator"))
        options.addWidget(self.separator)
        self.decimal = _NoScrollComboBox()
        self.decimal.setFixedWidth(70)
        for label, value in ((".", "."), ("_", "_"), ("Kaldir" if tr else "Remove", "")):
            self.decimal.addItem(label, value)
        self.decimal.setCurrentIndex(max(0, self.decimal.findData(rule.get("decimal", "."))))
        options.addWidget(QLabel("Ondalik" if tr else "Decimal"))
        options.addWidget(self.decimal)
        options.addStretch()
        self.labels = QCheckBox("Adlari da yaz" if tr else "Include names")
        self.labels.setChecked(rule.get("labels", False))
        options.addWidget(self.labels)
        layout.addLayout(options)
        self.preview = QLineEdit()
        self.preview.setProperty(KEEP_FORM_WIDTH, True)
        self.preview.setObjectName("NamingPreview")
        self.preview.setReadOnly(True)
        self.preview.setPlaceholderText("Yukaridan parametre ekleyin" if tr else "Add parameters above")
        footer = QWidget()
        footer_layout = QVBoxLayout(footer)
        footer_layout.setContentsMargins(2, 2, 2, 2)
        self._heading(footer_layout, "Dosya adi onizlemesi" if tr else "Filename preview")
        footer_layout.addWidget(self.preview)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("Kaydet" if tr else "Save")
        buttons.button(QDialogButtonBox.StandardButton.Save).setObjectName("NamingPrimary")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Vazgec" if tr else "Cancel")
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        self.buttons = buttons
        self.footer_actions = QHBoxLayout()
        self.footer_actions.setContentsMargins(0, 0, 0, 0)
        self.footer_actions.addStretch()
        self.footer_actions.addWidget(buttons)
        root_layout.addLayout(self.footer_actions)
        self.splitter.addWidget(footer)
        self.splitter.setSizes([280, 160, 64])
        if isinstance(layout_state.get("splitter"), str):
            self.splitter.restoreState(QByteArray.fromBase64(layout_state["splitter"].encode("ascii")))
        self.search.textChanged.connect(self.filter_available)
        self.filter_column.currentIndexChanged.connect(self.refresh_available)
        self.available.itemDoubleClicked.connect(lambda item: self.add_selected() if item.column() not in (1, 3) else None)
        self.available.itemSelectionChanged.connect(self.refresh_available)
        self.available.itemChanged.connect(self.change_available)
        self.sequence.currentRowChanged.connect(self.select_block)
        self.sequence.orderChanged.connect(self.update_preview)
        self.block_name.textEdited.connect(self.rename_block)
        self.separator.currentIndexChanged.connect(self.update_preview)
        self.decimal.currentIndexChanged.connect(self.update_preview)
        self.labels.toggled.connect(self.update_preview)
        for field in rule.get("fields", []):
            if field["key"] in self.values:
                self.add_field(field["key"], field.get("label"))
        self.update_preview()
        self.tabs.currentChanged.connect(self._tab_changed)
        compact_naming_widgets(self)
        self.studio_header_layout.setContentsMargins(8, 0, 3, 0)
        self.studio_header_layout.setSpacing(4)
        self.rename_button.setFixedSize(120 if tr else 100, 25)
        bind_window_size_state(self, "SampleNamingDialog")

    def done(self, result):
        if self.batch is not None and self.batch._running:
            self._pending_close_result = result
            self.batch._close_after_stop = True
            self.batch.stop_batch()
            return
        if self.batch is not None:
            self.batch.done(result)
        try:
            save_rule(self.context, {"widths": [self.available.columnWidth(column) for column in range(3)],
                                     "splitter": bytes(self.splitter.saveState().toBase64()).decode("ascii")},
                      self._column_state_path)
        except OSError:
            import logging
            logging.getLogger(__name__).warning("Could not save naming table column widths", exc_info=True)
        super().done(result)

    def open_batch(self):
        self.tabs.setCurrentIndex(1)

    def _tab_changed(self, index):
        self.buttons.button(QDialogButtonBox.StandardButton.Save).setVisible(index != 1)
        self.buttons.setVisible(index != 1)
        if index != 1:
            return
        from ui_components.sample_naming_styles import doe_stylesheet
        self.studio_header.show()
        self.tabs.tabBar().hide()
        self.tabs.setStyleSheet("QTabWidget::pane { border: 0; background: transparent; }")
        self.setObjectName("DoeStudio")
        if not hasattr(self, "batch_main_tab"):
            self.setStyleSheet(self.styleSheet() + doe_stylesheet())
            self._build_workspace_selectors()
        elif self.batch is not None and self.context == self.batch.context:
            self.batch.set_naming_rule(self.rule())

    def _build_workspace_selectors(self):
        from mode_catalog import NON_GENERATIVE_MODES

        owner = self.owner
        excluded = NON_GENERATIVE_MODES | owner.placeholder_modes
        self._batch_modes = {}
        self.batch_main_tab = _NoScrollComboBox()
        self.batch_sub_tab = _NoScrollComboBox()
        for index, (combo, label, width) in enumerate((
            (self.batch_main_tab, "Ana sekme" if self.tr_mode else "Main tab", 130),
            (self.batch_sub_tab, "Alt sekme" if self.tr_mode else "Sub-tab", 165),
        )):
            combo.setAccessibleName(label)
            combo.setFixedSize(width, MAIN_MODE_TAB_HEIGHT)
            combo.setStyleSheet(mode_selector_style(main=index == 0))
            self.studio_header_layout.insertWidget(index, combo)

        for key, label in owner.main_tabs:
            modes = [mode for mode in owner.sub_tabs_by_main[key] if mode not in excluded]
            if modes:
                self._batch_modes[key] = modes
                self.batch_main_tab.addItem(label, key)
        self.batch_main_tab.setCurrentIndex(max(0, self.batch_main_tab.findData(owner.current_main_tab)))
        self._populate_batch_sub_tabs()
        context = f"{self.batch_main_tab.currentData()}/{self.batch_sub_tab.currentData()}"
        self._load_batch(self.rule() if context == self.context else None)
        self.batch_main_tab.currentIndexChanged.connect(self._batch_main_tab_changed)
        self.batch_sub_tab.currentIndexChanged.connect(lambda: self._load_batch())

    def _populate_batch_sub_tabs(self):
        with QSignalBlocker(self.batch_sub_tab):
            self.batch_sub_tab.clear()
            for mode in self._batch_modes.get(self.batch_main_tab.currentData(), ()):
                self.batch_sub_tab.addItem(self.owner.mode_titles.get(mode, mode), mode)
                self.batch_sub_tab.setItemData(self.batch_sub_tab.count() - 1, mode, Qt.ItemDataRole.ToolTipRole)
            self.batch_sub_tab.setCurrentIndex(max(0, self.batch_sub_tab.findData(self.owner.current_mode)))

    def _batch_main_tab_changed(self):
        self._populate_batch_sub_tabs()
        self._load_batch()

    def _load_batch(self, rule=None):
        from ui_components.sample_batch_dialog import SampleBatchDialog

        main_tab, mode = self.batch_main_tab.currentData(), self.batch_sub_tab.currentData()
        if main_tab is None or mode is None:
            return
        context = f"{main_tab}/{mode}"
        previous = self.batch
        if previous is not None and (previous._running or previous.context == context):
            return
        if previous is not None:
            previous.done(QDialog.DialogCode.Rejected)
            self.studio_header_layout.removeWidget(previous.format)
            previous.format.hide()
            previous.format.deleteLater()
            self.batch_layout.removeWidget(previous)
            previous.hide()
            previous.deleteLater()

        if self.owner.current_main_tab != main_tab:
            self.owner.switch_main_tab(main_tab)
        if self.owner.current_mode != mode:
            self.owner.switch_sub_tab(mode)
        if rule is None:
            rule = load_rules().get(context, {})
        batch = self.batch = SampleBatchDialog(self.owner, rule, self.batch_page, embedded=True)
        self.batch_layout.addWidget(batch)
        batch.layout().removeItem(batch.format_bar)
        self.studio_header_layout.insertWidget(2, batch.format)
        batch.format.show()
        batch.runningChanged.connect(self._batch_running_changed)
        batch.readyToClose.connect(lambda: self.done(self._pending_close_result))
        batch.matrixReady.connect(self.rename_button.setEnabled)
        self.rename_button.setEnabled(False)

    def _open_rename(self):
        from ui_components.doe_rename import DoeRenameDialog

        if self.batch is None or self.batch.plan is None:
            return
        popup = DoeRenameDialog(self, self.batch)
        try:
            if popup.exec() != QDialog.DialogCode.Accepted:
                return
            rule = popup.rule()
            try:
                save_rule(self.batch.context, rule)
            except OSError as error:
                self.batch.status.setText(str(error))
                return
            if self.batch.context == self.context:
                self.sequence.clear()
                for field in rule["fields"]:
                    self.add_field(field["key"], field["label"])
                self.separator.setCurrentIndex(self.separator.findData(rule.get("separator", "-")))
                self.decimal.setCurrentIndex(self.decimal.findData(rule.get("decimal", ".")))
                self.labels.setChecked(rule.get("labels", False))
                self.update_preview()
            self.batch.set_naming_rule(rule)
            self.batch.build_matrix()
        finally:
            popup.deleteLater()

    def _batch_running_changed(self, running):
        self.tabs.setTabEnabled(0, not running)
        self.buttons.button(QDialogButtonBox.StandardButton.Save).setEnabled(not running)
        self.batch_main_tab.setEnabled(not running)
        self.batch_sub_tab.setEnabled(not running)
        self.rename_button.setEnabled(not running and self.batch.plan is not None)

    @staticmethod
    def _heading(layout, text, object_name="NamingSection"):
        label = QLabel(text)
        label.setObjectName(object_name)
        layout.addWidget(label)

    def add_selected(self):
        row = self.available.currentRow()
        if row >= 0:
            self.add_field(self.available.item(row, 0).data(Qt.ItemDataRole.UserRole))

    def change_available(self, item):
        key = self.available.item(item.row(), 0).data(Qt.ItemDataRole.UserRole)
        if item.column() == 3:
            if item.checkState() == Qt.CheckState.Checked:
                self.add_field(key)
            else:
                for row in range(self.sequence.count()):
                    if self.sequence.item(row).data(Qt.ItemDataRole.UserRole) == key:
                        self.sequence.takeItem(row)
                        break
                self.update_preview()
        elif item.column() == 1:
            for row in range(self.sequence.count()):
                block = self.sequence.item(row)
                if block.data(Qt.ItemDataRole.UserRole) == key:
                    block.setText(item.text())
                    break
            self.update_preview()
            self.select_block()

    def add_field(self, key, label=None):
        from PySide6.QtWidgets import QListWidgetItem
        if key not in self.values or key in {field["key"] for field in self.rule()["fields"]}:
            return
        if label is None:
            label = next(self.available.item(row, 1).text() for row in range(self.available.rowCount())
                         if self.available.item(row, 0).data(Qt.ItemDataRole.UserRole) == key)
        item = QListWidgetItem(label)
        item.setData(Qt.ItemDataRole.UserRole, key)
        item.setData(Qt.ItemDataRole.UserRole + 1, str(self.values[key]))
        item.setToolTip(f"{self.field_labels[key]}: {self.values[key]}")
        self.sequence.addItem(item)
        self.sequence.setCurrentItem(item)
        self.update_preview()

    def remove_selected(self):
        row = self.sequence.currentRow()
        if row >= 0:
            self.sequence.takeItem(row)
            self.update_preview()

    def select_block(self, *args):
        item = self.sequence.currentItem()
        self.block_name.setEnabled(item is not None)
        self.block_name.setText(item.text() if item else "")
        self.remove_button.setEnabled(item is not None)

    def rename_block(self, text):
        item = self.sequence.currentItem()
        if item:
            item.setText(text)
            self.update_preview()

    def filter_available(self, text):
        self.refresh_available()

    def refresh_available(self):
        used = {self.sequence.item(row).data(Qt.ItemDataRole.UserRole): self.sequence.item(row).text()
                for row in range(self.sequence.count())}
        search = self.search.text().casefold()
        count = 0
        self.available.blockSignals(True)
        for row in range(self.available.rowCount()):
            item = self.available.item(row, 0)
            key = item.data(Qt.ItemDataRole.UserRole)
            self.available.item(row, 3).setCheckState(Qt.CheckState.Checked if key in used else Qt.CheckState.Unchecked)
            if key in used:
                self.available.item(row, 1).setText(used[key])
            selected_column = self.filter_column.currentData()
            columns = range(3) if selected_column == -1 else [selected_column]
            hidden = search not in " ".join(self.available.item(row, column).text() for column in columns).casefold()
            self.available.setRowHidden(row, hidden)
            count += not hidden
        self.available.blockSignals(False)
        self.available_count.setText(f"{count} " + ("parametre" if self.tr_mode else "parameters"))
        row = self.available.currentRow()
        self.add_button.setEnabled(row >= 0 and not self.available.isRowHidden(row)
                                   and self.available.item(row, 0).data(Qt.ItemDataRole.UserRole) not in used)

    def rule(self):
        return {"fields": [{"key": self.sequence.item(row).data(Qt.ItemDataRole.UserRole),
                            "label": self.sequence.item(row).text()} for row in range(self.sequence.count())],
                "separator": self.separator.currentData(), "decimal": self.decimal.currentData(),
                "labels": self.labels.isChecked()}

    def update_preview(self, *args):
        self.preview.setText(sample_name(self.rule(), self.values))
        self.sequence_count.setText(f"({self.sequence.count()})")
        self.sequence.viewport().update()
        self.refresh_available()
        self.remove_button.setEnabled(self.sequence.currentItem() is not None)

    def save(self):
        from ui_components.message_dialogs import show_info_box
        if self.batch is not None and self.batch._running:
            return
        try:
            save_rule(self.context, self.rule())
        except OSError as error:
            show_info_box(self, self.windowTitle(), str(error))
            return
        self.accept()
