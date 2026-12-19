"""Independent DoE controls laid out in the same order as the mode inspector."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QBoxLayout, QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QGridLayout,
    QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy,
    QSpacerItem, QSpinBox, QStackedWidget, QTabWidget, QVBoxLayout, QWidget,
)

from localization import PAGE_TITLES
from services.tpms_morph_field import MORPH_MODE
from ui_components.collapsible_group_box import CollapsibleGroupBox, StaticSectionGroupBox
from ui_components.compact_inspector import PREVIOUS_SECTION_TITLES
from ui_components.custom_widgets import _NoScrollComboBox
from ui_components.form_controls import KEEP_FORM_WIDTH, OPTIONAL_NUMERIC_TEXT
from ui_components.inspector_typography import enforce_inspector_font
from ui_components.numeric_stepper import NumericStepper
from ui_components.sample_naming import active_mode_form
from ui_components.sandwich_layout_constants import SANDWICH_ROW_SPACING


def copy_appearance(source, target):
    target.setObjectName(source.objectName())
    target.setSizePolicy(source.sizePolicy())
    target.setMinimumSize(source.minimumSize())
    target.setMaximumSize(source.maximumSize())
    target.setFont(source.font())
    target.setStyleSheet(source.styleSheet())
    target.setToolTip(source.toolTip())
    target.setAccessibleDescription(source.accessibleDescription())
    for name in ("role", "popupTextPadding"):
        target.setProperty(name, source.property(name))


def copy_editor(source, label):
    if isinstance(source, QComboBox):
        editor = _NoScrollComboBox()
        editor.setEditable(source.isEditable())
        for index in range(source.count()):
            editor.addItem(source.itemIcon(index), source.itemText(index), source.itemData(index))
            tip = source.itemData(index, Qt.ItemDataRole.ToolTipRole)
            editor.setItemData(index, tip, Qt.ItemDataRole.ToolTipRole)
        editor.view().setStyleSheet(source.view().styleSheet())
    elif isinstance(source, QCheckBox):
        editor = QCheckBox(source.text())
    elif isinstance(source, (QDoubleSpinBox, QSpinBox)):
        if isinstance(source, NumericStepper):
            editor = NumericStepper(source.minimum(), source.maximum(), source.decimals(), source.singleStep())
        else:
            editor = QDoubleSpinBox() if isinstance(source, QDoubleSpinBox) else QSpinBox()
            if isinstance(source, QDoubleSpinBox):
                editor.setDecimals(source.decimals())
            editor.setRange(source.minimum(), source.maximum())
            editor.setSingleStep(source.singleStep())
        editor.setLocale(source.locale())
        editor.setAlignment(source.alignment())
        editor.setPrefix(source.prefix())
        editor.setSuffix(source.suffix())
        editor.setSpecialValueText(source.specialValueText())
        editor.setButtonSymbols(source.buttonSymbols())
        editor.setKeyboardTracking(source.keyboardTracking())
    elif isinstance(source, QPlainTextEdit):
        editor = QPlainTextEdit()
        editor.setLineWrapMode(source.lineWrapMode())
        editor.setPlaceholderText(source.placeholderText())
    else:
        editor = QLineEdit()
        editor.setAlignment(source.alignment())
        editor.setPlaceholderText(source.placeholderText())
        editor.setMaxLength(source.maxLength())
        editor.setValidator(source.validator())
        editor.setProperty(OPTIONAL_NUMERIC_TEXT, source.property(OPTIONAL_NUMERIC_TEXT))
    copy_appearance(source, editor)
    editor.setProperty(KEEP_FORM_WIDTH, True)
    editor.setAccessibleName(source.accessibleName() or label)
    return editor


class BatchInspector(QScrollArea):
    def __init__(self, owner, factors, expanded):
        super().__init__()
        self.setObjectName("ModePageScroll")
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        self.sections = {}
        self.copies = {}
        self._placed = set()
        self._labels = {}
        self._fields = {}
        self._aux_controls = {}
        self._skip = set()
        self._sandwich = None
        self._morph = None
        if owner is not None:
            self._register_fields(owner, factors)
        root = active_mode_form(owner)
        source = root.widget() if isinstance(root, QScrollArea) else root
        body = QWidget()
        body.setStyleSheet("background: transparent;")
        enforce_inspector_font(body)
        self.form = self._copy_layout(source.layout()) if source is not None and source.layout() else QVBoxLayout()
        body.setLayout(self.form)
        self.setWidget(body)
        for factor in factors.values():
            if factor not in self._placed:
                self._add_unplaced_field(factor)
        if owner is not None:
            self._connect_sandwich(owner, factors)
        for title, group in self.sections.items():
            if isinstance(group, CollapsibleGroupBox):
                previous = group.property(PREVIOUS_SECTION_TITLES) or []
                translated = [PAGE_TITLES["TR"][key] for key, name in PAGE_TITLES["EN"].items()
                              if name in previous]
                group.setChecked(next((expanded[name] for name in (title, *previous, *translated)
                                       if name in expanded), True))
        self._labels.clear()
        self._fields.clear()
        if owner is not None and owner.current_mode == MORPH_MODE and "morph_blend_mode" in factors:
            self._connect_morph(owner, factors)

    def place_workspace_selectors(self, source_title, selectors):
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        for selector in selectors:
            layout.addWidget(selector)
        layout.addStretch()
        title = self.copies.get(source_title)
        if title is not None and self.form.replaceWidget(title, row) is not None:
            title.hide()
        else:
            self.form.insertWidget(0, row)
        margins = self.form.contentsMargins()
        margins.setTop(0)
        self.form.setContentsMargins(margins)

    def _register_fields(self, owner, factors):
        mode = owner.current_mode
        axis_key = f"{mode}_sandwich_axis"
        for key, factor in factors.items():
            widget = owner.inputs.get(key, factor.source)
            if key == axis_key:
                widget = owner.inputs.get(f"{axis_key}_x", widget)
            self._fields[widget] = factor
            label = owner.input_meta.get(key, {}).get("label")
            if label is not None:
                self._labels[label] = factor
        match = owner.inputs.get("morph_match_density")
        if match is not None and "morph_density" in factors:
            self._aux_controls[match] = copy_editor(match, match.text())
        self._skip.add(owner.input_meta.get(f"{mode}_mesh", {}).get("row"))
        subtitle = getattr(owner, "page_meta", {}).get(mode, {}).get("subtitle")
        if subtitle is not None and subtitle.isHidden():
            self._skip.add(subtitle)
        self._labelled = set(self._labels.values())
        toggle = owner.inputs.get(f"{mode}_sandwich_en")
        if toggle in self._fields and isinstance(toggle, QPushButton):
            buttons = [toggle, *(owner.inputs[f"{axis_key}_{name}"] for name in "xyz")]
            for source in buttons:
                button = QPushButton(source.text())
                button.setCheckable(True)
                button.setAutoDefault(False)
                button.setAccessibleName(source.accessibleName() or source.text())
                self._aux_controls[source] = button

    def _connect_sandwich(self, owner, factors):
        mode = owner.current_mode
        prefix = f"{mode}_sandwich_"
        button = self.copies.get(owner.inputs.get(prefix + "en"))
        if not isinstance(button, QPushButton):
            return
        axis = factors[prefix + "axis"]
        toggle = factors[prefix + "en"]
        axis_buttons = {name: self.copies[owner.inputs[prefix + "axis_" + name]] for name in "xyz"}
        settings_rows, dimensions = self._layout_sandwich(owner, factors, prefix, button, axis_buttons)
        check_size = toggle.variable.sizePolicy()
        check_size.setRetainSizeWhenHidden(True)
        toggle.variable.setSizePolicy(check_size)
        button.clicked.connect(lambda checked: toggle.set_fixed_text(str(checked)))
        for name, control in axis_buttons.items():
            control.clicked.connect(lambda _, name=name: axis.set_fixed_text(name.upper()))
        builder = owner.page_builder

        def sync():
            enabled = toggle.fixed_text == "True"
            editable = enabled or toggle.variable.isChecked()
            toggle.variable.setVisible(editable)
            button.setChecked(enabled)
            button.setEnabled(not toggle.variable.isChecked())
            button.setStyleSheet(builder._sandwich_toggle_button_style(enabled))
            for name, control in axis_buttons.items():
                selected = name == axis.fixed_text.lower()
                control.setChecked(selected)
                control.setEnabled(editable and not axis.variable.isChecked())
                control.setStyleSheet(builder._merge_method_button_style(selected))
            for key, row in settings_rows.items():
                row.setVisible(editable)
                factors[key].editor.setEnabled(editable and not factors[key].variable.isChecked())
            dimensions.setEnabled(editable)
            for name in "xyz":
                factor = factors[prefix + "size_" + name]
                factor.editor.setEnabled(not factor.variable.isChecked())

        self._sandwich = sync
        sync()

    def _layout_sandwich(self, owner, factors, prefix, button, axis_buttons):
        source_row = owner.input_meta[prefix + "en"]["row"]
        layout = self.copies[source_row.parentWidget()].layout()
        old_rows = [layout.takeAt(0).widget() for _ in range(layout.count())]
        layout.setSpacing(SANDWICH_ROW_SPACING)
        label_width = owner.page_builder._form_label_min_width_px()
        row_spacing = owner.page_builder._form_row_spacing_px()

        def add_row(key, controls, label=None, *, group_buttons=False):
            widget = QWidget()
            row = QHBoxLayout(widget)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(row_spacing)
            layout.addWidget(widget)
            row.addWidget(factors[key].variable, alignment=Qt.AlignmentFlag.AlignVCenter)
            if label is not None:
                name = QLabel(label)
                name.setMinimumWidth(label_width)
                name.setBuddy(controls[0])
                row.addWidget(name)
            control_layout = row
            if group_buttons:
                control_layout = QHBoxLayout()
                control_layout.setSpacing(SANDWICH_ROW_SPACING)
                row.addLayout(control_layout)
            for control in controls:
                control_layout.addWidget(control)
            row.addStretch()
            return widget

        toggle_key, axis_key = prefix + "en", prefix + "axis"
        add_row(toggle_key, [button])
        settings_rows = {
            axis_key: add_row(axis_key, list(axis_buttons.values()), factors[axis_key].label, group_buttons=True),
        }
        dimensions = self.copies[owner.input_meta[prefix + "size_x"]["row"]]

        def add_setting(suffix):
            key = prefix + suffix
            if key in factors:
                field = factors[key]
                unit = self.copies[owner.input_meta[key]["unit"]]
                settings_rows[key] = add_row(key, [field.editor, unit], field.label)

        add_setting("thk")
        layout.addWidget(dimensions)
        add_setting("rounding")
        for row in old_rows:
            if row is not None and row is not dimensions:
                row.hide()
                row.deleteLater()
        return settings_rows, dimensions

    def _connect_morph(self, owner, factors):
        blend = factors["morph_blend_mode"]
        ratio = factors["morph_blend_ratio"]
        geometry = factors["morph_variant"]
        phase = factors["morph_phase_enabled"]
        amplitude = factors["morph_amplitude"]
        group = self.sections.get("Morphing")
        summary = self.findChild(QLabel, "morph_blend_summary")
        span = self.findChild(QLabel, "morph_transition_span")
        transition_keys = ("morph_axis", "morph_extent", "morph_start", "morph_end")
        rows = {key: self.copies[owner.input_meta[key]["row"]] for key in (*transition_keys, ratio.key)}

        def sync():
            if group is not None and not group.isChecked():
                return
            varying = blend.variable.isChecked()
            fixed = blend.fixed_text == "Fixed blend"
            for key in transition_keys:
                rows[key].setVisible(varying or not fixed or factors[key].variable.isChecked())
            rows[ratio.key].setVisible(varying or fixed or ratio.variable.isChecked())
            amplitude.editor.setEnabled(
                not amplitude.variable.isChecked()
                and (geometry.variable.isChecked() or geometry.editor.currentIndex() > 0)
                and (phase.variable.isChecked() or phase.editor.isChecked())
            )
            if summary is not None:
                summary.setVisible(fixed and not varying and not ratio.variable.isChecked())
                if not summary.isHidden():
                    try:
                        percentage = float(ratio.fixed_text)
                    except ValueError:
                        summary.setText("Enter a blend ratio from 0 to 100%.")
                    else:
                        first = factors["morph_material_1"].fixed_text
                        second = factors["morph_material_2"].fixed_text
                        summary.setText(f"{first}: {100 - percentage:g}% / {second}: {percentage:g}%")

        def sync_transition():
            sync()
            if group is not None and not group.isChecked():
                return
            axis = factors["morph_axis"].fixed_text
            length = factors[f"{MORPH_MODE}_l{axis.lower()}"].fixed_text
            start, end = (factors[f"morph_{name}"].fixed_text for name in ("start", "end"))
            start_hint = self.findChild(QLabel, "morph_start_limits")
            end_hint = self.findChild(QLabel, "morph_end_limits")
            if start_hint is not None:
                start_hint.setText(f"min: -inf | max: < {end}")
            if end_hint is not None:
                end_hint.setText(f"min: > {start} | max: +inf")
            if span is not None:
                span.setVisible(not blend.variable.isChecked() and blend.fixed_text != "Fixed blend")
                span.setText(f"{axis} specimen: 0 to {length} mm (local).")

        self._morph = sync_transition
        if group is not None:
            group.toggled.connect(lambda expanded: sync_transition() if expanded else None)
        sync_transition()

    def refresh(self):
        if self._sandwich is not None:
            self._sandwich()
        if self._morph is not None:
            self._morph()

    def _add_unplaced_field(self, factor):
        layout = self.form
        if self.sections:
            section = next(iter(self.sections.values()))
            layout = section.content_layout() if isinstance(section, CollapsibleGroupBox) else section.layout()
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        label = QLabel(factor.label)
        label.setBuddy(factor.editor)
        row.addWidget(factor.variable)
        row.addWidget(label)
        row.addWidget(factor.editor)
        row.addStretch()
        layout.insertLayout(layout.count() if layout is not self.form else 0, row)

    def _copy_layout(self, source):
        if isinstance(source, QGridLayout):
            target = QGridLayout()
        elif isinstance(source, QFormLayout):
            target = QFormLayout()
            target.setLabelAlignment(source.labelAlignment())
            target.setFormAlignment(source.formAlignment())
        else:
            target = QHBoxLayout() if isinstance(source, QHBoxLayout) else QVBoxLayout()
        target.setContentsMargins(source.contentsMargins())
        target.setSpacing(source.spacing())
        for index in range(source.count()):
            item = source.itemAt(index)
            widget = item.widget()
            if widget is not None:
                content = self._copy_widget(widget)
                factor = self._labels.get(widget)
                field = self._fields.get(widget)
                if field is not None and field not in self._labelled:
                    factor = field
                if factor is not None and content is not None:
                    if isinstance(target, QHBoxLayout):
                        target.addWidget(factor.variable, alignment=Qt.AlignmentFlag.AlignVCenter)
                    else:
                        row = QHBoxLayout()
                        row.setContentsMargins(0, 0, 0, 0)
                        row.addWidget(factor.variable, alignment=Qt.AlignmentFlag.AlignVCenter)
                        row.addWidget(content, 1)
                        content = row
            elif item.layout() is not None:
                content = self._copy_layout(item.layout())
            else:
                spacer = item.spacerItem()
                if spacer is not None and isinstance(target, QBoxLayout):
                    size, policy = spacer.sizeHint(), spacer.sizePolicy()
                    target.addSpacerItem(QSpacerItem(size.width(), size.height(), policy.horizontalPolicy(),
                                                     policy.verticalPolicy()))
                    target.setStretch(target.count() - 1, source.stretch(index))
                continue
            if content is None:
                continue
            is_widget = isinstance(content, QWidget)
            if isinstance(target, QGridLayout):
                add = target.addWidget if is_widget else target.addLayout
                add(content, *source.getItemPosition(index), item.alignment())
            elif isinstance(target, QFormLayout):
                add = target.setWidget if is_widget else target.setLayout
                add(*source.getItemPosition(index), content)
            else:
                stretch = source.stretch(index) if isinstance(source, QBoxLayout) else 0
                if is_widget:
                    target.addWidget(content, stretch, item.alignment())
                else:
                    target.addLayout(content, stretch)
        return target

    def _copy_widget(self, source):
        if source in self._skip:
            return None
        factor = self._fields.get(source)
        if source in self._aux_controls:
            target = self._aux_controls[source]
            if factor is not None:
                self._placed.add(factor)
                factor.editor.setParent(self)
                factor.editor.hide()
            copy_appearance(source, target)
        elif factor is not None:
            self._placed.add(factor)
            target = factor.editor
        elif isinstance(source, (QStackedWidget, QTabWidget)):
            return self._copy_widget(source.currentWidget()) if source.currentWidget() is not None else None
        elif isinstance(source, QScrollArea):
            return self._copy_widget(source.widget()) if source.widget() is not None else None
        elif isinstance(source, QLabel):
            target = QLabel(source.text())
            target.setAlignment(source.alignment())
            target.setTextFormat(source.textFormat())
            target.setWordWrap(source.wordWrap())
            if source in self._labels:
                target.setBuddy(self._labels[source].editor)
        elif isinstance(source, (CollapsibleGroupBox, StaticSectionGroupBox)):
            title = source.accessibleName()
            if isinstance(source, CollapsibleGroupBox):
                target = CollapsibleGroupBox(title)
                content = source.content_layout()
            else:
                target = StaticSectionGroupBox(title)
                content = source.layout()
            QWidget().setLayout(target.layout())
            target.setLayout(self._copy_layout(content))
            target.setProperty(PREVIOUS_SECTION_TITLES, source.property(PREVIOUS_SECTION_TITLES))
            if source._compact_header:
                target.use_compact_header()
            self.sections.setdefault(title, target)
        elif type(source) is QWidget or source.layout() is not None and source.focusPolicy() == Qt.FocusPolicy.NoFocus:
            target = QWidget()
            if source.layout() is None:
                return None
            target.setLayout(self._copy_layout(source.layout()))
        else:
            return None
        if factor is None:
            copy_appearance(source, target)
        if isinstance(target, CollapsibleGroupBox):
            target.setMinimumHeight(0)
            target.setMaximumHeight(16777215)
        self.copies[source] = target
        return target
