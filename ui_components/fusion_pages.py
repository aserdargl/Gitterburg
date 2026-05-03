from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QLocale, Qt
from PySide6.QtGui import QColor, QDoubleValidator, QIcon, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPlainTextEdit,
    QPushButton,
    QColorDialog,
    QDoubleSpinBox,
    QApplication,
    QVBoxLayout,
    QWidget,
)

from constants import AXES_ITEMS, C_BG_SOFT, C_BORDER, C_BTN_BEIGE, C_BTN_BLUE, C_BTN_GREEN, C_BTN_RED
from core.libraries import get_lattice_equation
from localization import PAGE_TITLES, UI_LABELS
from services.merge_methods import merge_method_by_display_name, merge_method_options
from services.advanced_porous_generators import get_advanced_porous_generator
from ui_components.custom_widgets import _ChoiceButtonGroup, _EditableLabel, _NoScrollComboBox

HYBRID_STRUCTURE_COLORS = ["#E53935", "#1E88E5", "#43A047", "#FDD835", "#8E24AA", "#FB8C00", "#00ACC1", "#3949AB"]


class _NoScrollDoubleSpinBox(QDoubleSpinBox):
    def wheelEvent(self, event):
        event.ignore()


class _InterphaseThicknessEdit(QLineEdit):
    def __init__(self, value: float, unit_label: QLabel):
        super().__init__(f"{float(value):g}")
        self.unit_label = unit_label
        self.setAlignment(Qt.AlignCenter)
        self.setFixedSize(55, 25)
        self.setToolTip("Physical thickness in millimeters.")
        validator = QDoubleValidator(0.0, 9999.0, 3, self)
        validator.setLocale(QLocale(QLocale.C))
        self.setValidator(validator)
        self.setStyleSheet(
            "QLineEdit { background: white; color: #18160F; border: 1px solid #BEB082; "
            "border-radius: 4px; padding: 0px; }"
            "QLineEdit:disabled { background: #E8E3D8; color: #8B8172; }"
        )
        self.editingFinished.connect(self.normalize_text)

    def value(self) -> float:
        return max(self._parse_value(self.text()), 0.0)

    def setValue(self, value: float) -> None:
        self.unit_label.setText("mm")
        self.setText(f"{max(float(value), 0.0):g}")

    def normalize_text(self) -> None:
        number = self._parse_value(self.text())
        self.unit_label.setText("mm")
        self.setText(f"{max(float(number), 0.0):g}")

    @staticmethod
    def _parse_value(text: str) -> float:
        cleaned = str(text).strip().replace(",", ".")
        try:
            return float(cleaned)
        except ValueError:
            return 0.0


class _HybridOpacityCloser(QObject):
    def __init__(self, button: QPushButton, panel: QWidget):
        super().__init__(panel)
        self.button = button
        self.panel = panel

    def eventFilter(self, watched, event):
        if event.type() != QEvent.Type.MouseButtonPress or not self.panel.isVisible():
            return False
        widget = QApplication.widgetAt(event.globalPosition().toPoint())
        current = widget
        while current is not None:
            if current in {self.panel, self.button}:
                return False
            current = current.parentWidget()
        self.panel.hide()
        self.button.show()
        self.button.setChecked(False)
        return False


def _strip_lattice_variant_suffix(name: str) -> str:
    text = (name or "").strip()
    for suffix in (" (Strut)", " (Sheet)"):
        if text.endswith(suffix):
            return text[: -len(suffix)]
    return text


def _combo_selected_value(combo: QComboBox) -> str:
    data = combo.currentData()
    return data if isinstance(data, str) and data else combo.currentText()


def _structure_color(widget: dict, index: int) -> str:
    chip = widget.get("color_chip")
    if chip is not None:
        value = chip.property("structure_color")
        if isinstance(value, str) and value:
            return value
    return str(widget.get("color") or HYBRID_STRUCTURE_COLORS[index % len(HYBRID_STRUCTURE_COLORS)])


def _color_icon(color: str) -> QIcon:
    pixmap = QPixmap(16, 16)
    qcolor = QColor(color)
    pixmap.fill(qcolor if qcolor.isValid() else QColor("#FFFFFF"))
    return QIcon(pixmap)


def _hybrid_card_background(builder, color: str) -> str:
    qcolor = QColor(color if color else "#FFFFFF")
    if not qcolor.isValid():
        qcolor = QColor("#FFFFFF")
    alpha = int(max(0, min(120, int(getattr(builder.app, "hybrid_card_alpha", 62)))))
    return f"rgba({qcolor.red()}, {qcolor.green()}, {qcolor.blue()}, {alpha})"


def _hybrid_card_border(color: str) -> str:
    qcolor = QColor(color if color else C_BORDER)
    if not qcolor.isValid():
        qcolor = QColor(C_BORDER)
    return qcolor.darker(150).name()


def _hybrid_card_style(builder, color: str) -> str:
    return (
        f"QFrame#HybridStructureCard {{ background: {_hybrid_card_background(builder, color)}; "
        f"border: 1px solid {_hybrid_card_border(color)}; border-radius: 6px; }}"
        "QFrame#HybridStructureCard QLabel { color: #000000; }"
        "QFrame#HybridStructureCard QLineEdit { color: #000000; }"
    )


def _apply_hybrid_structure_card_color(builder, widget: dict, color: str) -> None:
    frame = widget.get("frame")
    if frame is not None:
        frame.setStyleSheet(_hybrid_card_style(builder, color))
    chip = widget.get("color_chip")
    if chip is not None:
        qcolor = QColor(color if color else "#FFFFFF")
        if not qcolor.isValid():
            qcolor = QColor("#FFFFFF")
        chip.setProperty("structure_color", qcolor.name())
        chip.setStyleSheet(widget.get("color_chip_style", lambda c: "")(qcolor.name()))
    widget["color"] = color


def sequential_mode_state(builder, mode: str) -> dict:
    prefix = builder._sequential_mode_prefix(mode)
    return {
        "count_input_attr": f"{prefix}_count_input",
        "apply_btn_attr": f"{prefix}_apply_btn",
        "container_attr": f"{prefix}_sequence_container",
        "layout_attr": f"{prefix}_sequence_layout",
        "scroll_attr": f"{prefix}_sequence_scroll",
        "structure_widgets_attr": f"{prefix}_region_widgets",
        "merge_widgets_attr": f"{prefix}_merge_widgets",
    }


def sequential_structure_defaults(builder, mode: str, index: int) -> tuple[str, str]:
    if builder._is_fusion_mode(mode):
        family_defaults = ["tpms", "lattice", "porous", "auxetic"]
        family = family_defaults[index % len(family_defaults)]
    else:
        family = builder._family_for_mode("Hybrid")
    items = builder._fusion_items_for_family(family)
    name = items[index % len(items)] if items else "Gyroid"
    return family, name


def hybrid_structure_items(builder) -> list[str]:
    return builder._fusion_items_for_family(builder._family_for_mode("Hybrid"))


def capture_sequential_state(builder, mode: str) -> tuple[list[dict], list[dict]]:
    state = sequential_mode_state(builder, mode)
    structures = []
    merges = []
    for index, widget in enumerate(getattr(builder.app, state["structure_widgets_attr"], [])):
        structures.append({
            "name": widget["name"].text().strip(),
            "family": builder._family_key_from_text(widget["family"].currentText()),
            "tpms": _combo_selected_value(widget["tpms"]),
            "density": widget["density"].text(),
            "custom_enabled": widget["custom"].isChecked(),
            "custom_equation": widget["eq"].toPlainText(),
            "color": _structure_color(widget, index),
        })
    for widget in getattr(builder.app, state["merge_widgets_attr"], []):
        merges.append({
            "method_display": widget["method"].currentData() or widget["method"].currentText(),
            "contact_tolerance": widget["tolerance"].value() if widget.get("tolerance") is not None else 0.0,
            "interphase_enabled": widget["interphase_enabled"].isChecked() if widget.get("interphase_enabled") is not None else False,
            "interphase_thickness": widget["interphase_thickness"].value() if widget.get("interphase_thickness") is not None else 0.0,
            "interphase_family": widget["interphase_family"].currentText() if widget.get("interphase_family") is not None else "Solid",
            "interphase_structure": widget["interphase_structure"].currentData() or widget["interphase_structure"].currentText() if widget.get("interphase_structure") is not None else "Solid",
            "interphase_cell": widget["interphase_cell"].text() if widget.get("interphase_cell") is not None else "1",
            "interphase_density": widget["interphase_density"].text() if widget.get("interphase_density") is not None else "30",
            "parameters": {
                key: (
                    control.currentText()
                    if isinstance(control, (_NoScrollComboBox, _ChoiceButtonGroup))
                    else control.text()
                )
                for key, control in widget["param_widgets"].items()
            },
        })
    return structures, merges


def make_structure_card(builder, mode: str, index: int, preserved: dict | None):
    frame = QFrame()
    if mode == "Hybrid":
        frame.setObjectName("HybridStructureCard")
    else:
        frame.setStyleSheet(
            f"QFrame {{ background: {C_BG_SOFT}; border: 1px solid {C_BORDER}; border-radius: 6px; }}"
        )
    fl = QVBoxLayout(frame)
    fl.setContentsMargins(8, 6, 8, 6)
    fl.setSpacing(1)

    header_row = QHBoxLayout()
    header_row.setContentsMargins(0, 0, 0, 0)
    header_row.setSpacing(8)
    # Editable label: double-click to rename the structure inline.
    # widget_info["name"] points here — API-compatible with QLineEdit.
    default_name = f"S{index + 1}" if mode == "Hybrid" else f"Structure {index + 1}"
    header = _EditableLabel((preserved or {}).get("name") or default_name)
    structure_color = str((preserved or {}).get("color") or HYBRID_STRUCTURE_COLORS[index % len(HYBRID_STRUCTURE_COLORS)])
    if mode == "Hybrid":
        frame.setStyleSheet(_hybrid_card_style(builder, structure_color))
    color_chip = QPushButton("")
    color_chip.setFixedSize(20, 20)
    color_chip.setToolTip("Choose sample color")
    def _color_chip_style(color: str) -> str:
        qcolor = QColor(color if color else "#FFFFFF")
        if not qcolor.isValid():
            qcolor = QColor("#FFFFFF")
        return (
            f"QPushButton {{ background: {qcolor.name()}; border: 2px solid #42546A; "
            "border-radius: 5px; padding: 0px; }}"
            "QPushButton:hover { border: 2px solid #1E2E4A; }"
            "QPushButton:pressed { padding: 0px; }"
        )
    color_chip.setStyleSheet(_color_chip_style(structure_color))
    color_chip.setProperty("structure_color", structure_color)
    header_row.addWidget(header)

    family_key, structure_name = sequential_structure_defaults(builder, mode, index)
    if mode == "Hybrid":
        family_key = builder._family_for_mode("Hybrid")
    else:
        family_key = (preserved or {}).get("family", family_key)
    family_combo = builder._make_combo(["TPMS", "Lattice", "Auxetic", "Porous"])
    family_combo.setCurrentText(builder._family_label_from_key(family_key))
    family_combo.setFixedWidth(builder._combo_width_px())
    type_combo = builder._make_combo([])
    type_combo.setMinimumWidth(builder._combo_width_px())
    type_combo.setMaximumWidth(builder._combo_width_px())
    selected_tpms = str((preserved or {}).get("tpms", structure_name))
    hybrid_variant_wrap = None
    hybrid_strut_btn = None
    hybrid_sheet_btn = None
    hybrid_variant = "Sheet" if selected_tpms.endswith("(Sheet)") else "Strut"
    if mode == "Hybrid" and family_key == "lattice":
        hybrid_variant_wrap = QWidget()
        hybrid_variant_layout = QHBoxLayout(hybrid_variant_wrap)
        hybrid_variant_layout.setContentsMargins(0, 0, 0, 0)
        hybrid_variant_layout.setSpacing(4)
        hybrid_strut_btn = QPushButton("Strut")
        hybrid_sheet_btn = QPushButton("Sheet")
        for btn in (hybrid_strut_btn, hybrid_sheet_btn):
            btn.setCheckable(True)
            btn.setFixedSize(58, 24)
            hybrid_variant_layout.addWidget(btn)
        hybrid_variant_layout.addStretch()
        lattice_items = builder._fusion_items_for_family("lattice")
        type_combo.blockSignals(True)
        type_combo.clear()
        for item in lattice_items:
            type_combo.addItem(_strip_lattice_variant_suffix(item), item)
        current_index = type_combo.findData(selected_tpms)
        if current_index < 0:
            current_index = type_combo.findText(_strip_lattice_variant_suffix(selected_tpms))
        type_combo.setCurrentIndex(current_index if current_index >= 0 else 0)
        type_combo.blockSignals(False)
    else:
        builder._replace_combo_items(
            type_combo,
            builder._fusion_items_for_family(family_key) if builder._is_fusion_mode(mode) else hybrid_structure_items(builder),
        )
        match_text = _strip_lattice_variant_suffix(selected_tpms) if family_key != "lattice" else selected_tpms
        type_combo.setCurrentText(match_text)
    if mode == "Hybrid":
        custom_check = QPushButton("Equation")
        custom_check.setCheckable(True)
        custom_check.setChecked(bool((preserved or {}).get("custom_enabled", False)))
        custom_check.setFixedSize(74, 24)
        custom_check.setStyleSheet(builder._merge_method_button_style(custom_check.isChecked()))
    else:
        custom_check = QCheckBox("Custom Eq.")
        custom_check.setChecked(bool((preserved or {}).get("custom_enabled", False)))
        custom_check.setStyleSheet(
            f"border: none; background: transparent; font-size: {builder._input_text_font_px()}px;"
        )

    fields = QGridLayout()
    fields.setContentsMargins(0, 0, 0, 0)
    fields.setHorizontalSpacing(1)
    fields.setVerticalSpacing(1)
    fields.setAlignment(Qt.AlignLeft | Qt.AlignTop)

    def _field_label(text: str, tooltip: str | None = None, width: int | None = None) -> QLabel:
        label = QLabel(text)
        label.setStyleSheet(
            f"font-size: {builder._input_text_font_px()}px; font-weight: 600; color: #5A5240; border: none; background: transparent;"
        )
        label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        if tooltip:
            label.setToolTip(tooltip)
        if width is not None:
            label.setFixedWidth(width)
        return label

    dens_lbl = _field_label("Density", "Relative density percentage", width=46)
    dens_input = QLineEdit(str((preserved or {}).get("density", "30")))
    dens_input.setFixedWidth(48)
    dens_input.setAlignment(Qt.AlignCenter)
    v_dens = QDoubleValidator(0.1, 99.9, 2)
    v_dens.setLocale(QLocale(QLocale.C))
    dens_input.setValidator(v_dens)
    dens_input.setStyleSheet("background: white !important; background-color: white !important; color: #18160F; border: 1px solid #BEB082; border-radius: 4px;")
    dens_input.setPlaceholderText("Density")

    if mode == "Hybrid":
        header.setFixedWidth(44)
        type_combo.setFixedWidth(116)
        header_row.insertWidget(0, color_chip)
        header_row.addWidget(type_combo)
        header_row.addWidget(dens_input)
        header_row.addStretch()
        header_row.addWidget(custom_check, 0, Qt.AlignBottom)
        fl.addLayout(header_row)
        if hybrid_variant_wrap is not None:
            hybrid_row = QHBoxLayout()
            hybrid_row.setContentsMargins(0, 0, 0, 0)
            hybrid_row.setSpacing(0)
            hybrid_row.addStretch()
            hybrid_row.addWidget(hybrid_variant_wrap, 0, Qt.AlignRight)
            fl.addLayout(hybrid_row)
    else:
        header_row.insertWidget(0, color_chip)
        header_row.addWidget(custom_check)
        header_row.addStretch()
        fl.addLayout(header_row)

        # Grid columns: name column removed (now the editable header label in header_row).
        # Col layout: 0=Density, [1=Family (fusion only), 2=spacer (fusion only)], next=Structure
        family_combo_width = 110
        structure_combo_width = 110
        next_col = 1
        fields.addWidget(dens_lbl, 0, 0)
        if builder._is_fusion_mode(mode):
            fields.addWidget(_field_label("Family", width=family_combo_width), 0, 1)
            fields.setColumnMinimumWidth(2, 6)
            next_col = 3
        fields.addWidget(_field_label("Structure", width=structure_combo_width), 0, next_col)

        fields.addWidget(dens_input, 1, 0)
        if builder._is_fusion_mode(mode):
            family_combo.setFixedWidth(family_combo_width)
            type_combo.setFixedWidth(structure_combo_width)
            fields.addWidget(family_combo, 1, 1)
            fields.addWidget(type_combo, 1, 3)
        else:
            type_combo.setFixedWidth(structure_combo_width)
            fields.addWidget(type_combo, 1, 1)

        fields.setColumnStretch(0, 0)
        if builder._is_fusion_mode(mode):
            fields.setColumnStretch(1, 0)
            fields.setColumnStretch(2, 0)
            fields.setColumnStretch(3, 0)
        else:
            fields.setColumnStretch(1, 0)
        fl.addLayout(fields)

    eq_editor = QPlainTextEdit()
    eq_editor.setPlaceholderText("sin(X)*cos(Y) + sin(Y)*cos(Z) + sin(Z)*cos(X)")
    eq_editor.setMaximumHeight(72)
    eq_editor.setVisible(custom_check.isChecked())
    eq_editor.setEnabled(custom_check.isChecked())
    eq_editor.setPlainText(str((preserved or {}).get("custom_equation", "")))
    fl.addWidget(eq_editor)

    def _toggle_custom(checked):
        eq_editor.setVisible(checked)
        eq_editor.setEnabled(checked)
        if mode == "Hybrid":
            custom_check.setStyleSheet(builder._merge_method_button_style(bool(checked)))

    def _choose_color():
        nonlocal structure_color
        menu = QMenu(color_chip)
        menu.setStyleSheet(
            "QMenu { background: #FFFFFF; color: #18212F; border: 1px solid #D5DFEA; "
            "border-radius: 4px; padding: 4px; }"
            "QMenu::item { background: transparent; color: #18212F; min-height: 20px; "
            "padding: 3px 24px 3px 6px; }"
            "QMenu::item:selected { background: #DEE4D6; color: #0F172A; border-radius: 4px; }"
            "QMenu::separator { height: 1px; background: #D5DFEA; margin: 4px 3px; }"
        )
        for color in HYBRID_STRUCTURE_COLORS[:5]:
            action = menu.addAction(_color_icon(color), color)
            action.setData(color)
        menu.addSeparator()
        custom_action = menu.addAction("Custom...")
        custom_action.setData("__custom__")
        chosen = menu.exec(color_chip.mapToGlobal(color_chip.rect().bottomLeft()))
        if chosen is None:
            return
        value = chosen.data()
        if value == "__custom__":
            selected = QColorDialog.getColor(QColor(structure_color), builder.app, "Choose sample color")
            if not selected.isValid():
                return
            value = selected.name()
        if not value:
            return
        structure_color = str(value)
        color_chip.setProperty("structure_color", structure_color)
        color_chip.setStyleSheet(_color_chip_style(structure_color))
        if mode == "Hybrid":
            frame.setStyleSheet(_hybrid_card_style(builder, structure_color))
        builder._refresh_sequential_ui(mode)

    def _apply_hybrid_variant_styles():
        if hybrid_strut_btn is None or hybrid_sheet_btn is None:
            return
        active_style = builder._merge_method_button_style(True)
        idle_style = builder._merge_method_button_style(False)
        hybrid_strut_btn.setStyleSheet(active_style if hybrid_strut_btn.isChecked() else idle_style)
        hybrid_sheet_btn.setStyleSheet(active_style if hybrid_sheet_btn.isChecked() else idle_style)

    def _set_hybrid_variant(variant: str):
        nonlocal hybrid_variant
        if hybrid_strut_btn is None or hybrid_sheet_btn is None:
            return
        hybrid_variant = variant
        current_value = _combo_selected_value(type_combo)
        hybrid_strut_btn.setChecked(variant == "Strut")
        hybrid_sheet_btn.setChecked(variant == "Sheet")
        _apply_hybrid_variant_styles()
        lattice_items = [
            item for item in builder._fusion_items_for_family("lattice")
            if item.endswith(f"({variant})")
        ]
        type_combo.blockSignals(True)
        type_combo.clear()
        for item in lattice_items:
            type_combo.addItem(_strip_lattice_variant_suffix(item), item)
        current_index = type_combo.findData(current_value)
        if current_index < 0:
            current_index = type_combo.findText(_strip_lattice_variant_suffix(current_value))
        type_combo.setCurrentIndex(current_index if current_index >= 0 else 0)
        type_combo.blockSignals(False)
        builder._refresh_sequential_ui(mode)

    def _on_family_changed(text):
        current = _combo_selected_value(type_combo)
        family = builder._family_key_from_text(text)
        if mode == "Hybrid" and hybrid_variant_wrap is not None:
            hybrid_variant_wrap.setVisible(family == "lattice")
            if family == "lattice":
                _set_hybrid_variant(hybrid_variant)
                return
        builder._replace_combo_items(
            type_combo,
            builder._fusion_items_for_family(family) if builder._is_fusion_mode(mode) else hybrid_structure_items(builder),
        )
        lookup_value = _strip_lattice_variant_suffix(current) if family != "lattice" else current
        idx = type_combo.findText(lookup_value)
        type_combo.setCurrentIndex(idx if idx >= 0 else 0)
        builder._refresh_sequential_ui(mode)

    custom_check.toggled.connect(_toggle_custom)
    color_chip.clicked.connect(_choose_color)
    if builder._is_fusion_mode(mode):
        family_combo.currentTextChanged.connect(_on_family_changed)
    else:
        family_combo.setVisible(False)
    if hybrid_strut_btn is not None and hybrid_sheet_btn is not None:
        hybrid_strut_btn.clicked.connect(lambda: _set_hybrid_variant("Strut"))
        hybrid_sheet_btn.clicked.connect(lambda: _set_hybrid_variant("Sheet"))
        _set_hybrid_variant(hybrid_variant)
    # header (_EditableLabel) is a QLineEdit subclass → textChanged fires on rename
    header.editingFinished.connect(lambda m=mode: builder._refresh_sequential_ui(m))
    for widget in [type_combo, dens_input, custom_check, eq_editor]:
        if isinstance(widget, QLineEdit):
            widget.textChanged.connect(lambda _text, m=mode: builder._refresh_sequential_ui(m))
        elif isinstance(widget, QPlainTextEdit):
            widget.textChanged.connect(lambda m=mode: builder._refresh_sequential_ui(m))
        elif hasattr(widget, "toggled"):
            widget.toggled.connect(lambda _checked, m=mode: builder._refresh_sequential_ui(m))
        else:
            widget.currentTextChanged.connect(lambda _text, m=mode: builder._refresh_sequential_ui(m))

    return frame, {
        "header": header,
        "name": header,   # alias: code that reads widget["name"].text() still works
        "family": family_combo,
        "tpms": type_combo,
        "variant_wrap": hybrid_variant_wrap,
        "density": dens_input,
        "custom": custom_check,
        "eq": eq_editor,
        "layout": fl,
        "frame": frame,
        "color": structure_color,
        "color_chip": color_chip,
        "color_chip_style": _color_chip_style,
    }


def make_merge_card(builder, mode: str, index: int, preserved: dict | None):
    frame = QFrame()
    hybrid_style = (
        "QFrame { background: #F4F0E2; border: none; border-radius: 4px; }"
        "QLabel { background: transparent; }"
    )
    default_style = f"QFrame {{ background: #FCFBF5; border: 1px solid {C_BORDER}; border-radius: 6px; }}"
    frame.setStyleSheet(hybrid_style if mode == "Hybrid" else default_style)
    fl = QVBoxLayout(frame)
    fl.setContentsMargins(8, 5, 8, 5)
    fl.setSpacing(2)
    title = QLabel("")
    title.setStyleSheet(
        f"font-size: {builder._input_text_font_px()}px; font-weight: 700; "
        "color: #1E2E4A; border: none; background: transparent;"
    )

    title_row = QHBoxLayout()
    title_row.setContentsMargins(0, 0, 0, 0)
    title_row.setSpacing(6)
    title_row.addWidget(title)

    method_combo = builder._make_combo([])
    for display_name in merge_method_options():
        method_combo.addItem(builder._merge_method_short_label(display_name), display_name)
    selected_method = (preserved or {}).get("method_display", builder._default_merge_display_for_mode(mode))
    selected_index = method_combo.findData(selected_method)
    method_combo.setCurrentIndex(selected_index if selected_index >= 0 else 0)
    method_buttons = {}
    group_buttons = {}
    group_rows = {}
    method_combo.setToolTip("Merge Method")
    title_row.addWidget(method_combo)

    interphase_btn = None
    interphase_thickness = None
    interphase_family = None
    interphase_structure = None
    interphase_cell = None
    interphase_density = None
    interphase_panel = None
    if mode == "Hybrid":
        interphase_btn = QPushButton("Interphase")
        interphase_btn.setCheckable(True)
        interphase_btn.setFixedSize(85, 25)
        interphase_btn.setToolTip("Add a controlled transition band between these two hybrid structures.")
        interphase_enabled = bool((preserved or {}).get("interphase_enabled", False))
        interphase_btn.setChecked(interphase_enabled)

        def _interphase_style(active: bool) -> str:
            color = C_BTN_GREEN if active else C_BTN_RED
            return (
                f"QPushButton {{ background: {color}; color: white; font-weight: 700; "
                f"font-size: {builder._input_button_font_px()}px; border-radius: 5px; "
                "border: 1px solid rgba(0,0,0,0.18); padding: 0px; }}"
                "QPushButton:pressed { padding: 0px; }"
            )

        title_row.addWidget(interphase_btn)

    tolerance_spin = None
    if mode != "Hybrid":
        tol_label = QLabel("Tol.")
        tol_label.setStyleSheet(
            f"font-size: {builder._input_text_font_px()}px; font-weight: 700; "
            "color: #5A5240; border: none; background: transparent;"
        )
        tol_label.setToolTip("Contact tolerance for this merge pair.")
        tolerance_spin = _NoScrollDoubleSpinBox()
        tolerance_spin.setLocale(QLocale(QLocale.C))
        tolerance_spin.setRange(0.0, 1.0)
        tolerance_spin.setDecimals(2)
        tolerance_spin.setSingleStep(0.01)
        tolerance_spin.setValue(float((preserved or {}).get("contact_tolerance", 0.0) or 0.0))
        tolerance_spin.setAlignment(Qt.AlignCenter)
        tolerance_spin.setFixedSize(55, 25)
        tolerance_spin.setToolTip("Contact tolerance for this merge pair.")
        tolerance_spin.setStyleSheet(
            "QDoubleSpinBox { background: white; color: #18160F; border: 1px solid #BEB082; "
            "border-radius: 4px; padding: 0px; }"
            "QDoubleSpinBox::up-button, QDoubleSpinBox::down-button { width: 12px; border: none; }"
        )
        title_row.addWidget(tol_label)
        title_row.addWidget(tolerance_spin)
    title_row.addStretch()
    fl.addLayout(title_row)

    desc = QLabel("")
    desc.setWordWrap(True)
    desc.setStyleSheet("font-size: 11px; color: #5A5240; border: none; background: transparent;")
    fl.addWidget(desc)

    if mode == "Hybrid":
        interphase_panel = QFrame()
        interphase_panel.setObjectName("HybridInterphasePanel")
        interphase_panel.setToolTip(
            "Hybrid interphase controls. Solid is the default physical transition band; Blend keeps only a mathematical smooth transition."
        )
        interphase_panel.setStyleSheet(
            "QFrame#HybridInterphasePanel { background: rgba(246, 200, 95, 0.26); "
            "border: 1px solid rgba(166, 119, 24, 0.34); border-radius: 5px; }"
            "QFrame#HybridInterphasePanel QLabel { background: transparent; color: #2F2817; }"
        )
        ip_layout = QGridLayout(interphase_panel)
        ip_layout.setContentsMargins(5, 4, 5, 4)
        ip_layout.setHorizontalSpacing(5)
        ip_layout.setVerticalSpacing(2)

        def _ip_label(text: str) -> QLabel:
            label = QLabel(text)
            label.setStyleSheet(f"font-size: {builder._input_text_font_px()}px; font-weight: 700; border: none; background: transparent;")
            return label

        unit_label = QLabel("mm")
        unit_label.setFixedWidth(22)
        unit_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        unit_label.setToolTip("Thickness unit is fixed to millimeters.")
        unit_label.setStyleSheet("font-size: 10px; color: #6B5A32; border: none; background: transparent;")
        interphase_thickness = _InterphaseThicknessEdit(float((preserved or {}).get("interphase_thickness", 0.25) or 0.0), unit_label)
        thickness_box = QWidget()
        thickness_box_layout = QHBoxLayout(thickness_box)
        thickness_box_layout.setContentsMargins(0, 0, 0, 0)
        thickness_box_layout.setSpacing(2)
        thickness_box_layout.addWidget(interphase_thickness)
        thickness_box_layout.addWidget(unit_label)

        interphase_family = builder._make_combo(["Blend", "Solid", "TPMS", "Lattice", "Porous", "Auxetic"])
        interphase_family.setFixedWidth(90)
        interphase_family.setToolTip(
            "Interphase type. Solid inserts a dense transition band. Blend only smooths the mathematical transition, "
            "without adding a separate material structure."
        )
        family_value = str((preserved or {}).get("interphase_family", "solid")).lower()
        family_index = interphase_family.findText({
            "blend": "Blend",
            "solid": "Solid",
            "tpms": "TPMS",
            "lattice": "Lattice",
            "porous": "Porous",
            "auxetic": "Auxetic",
        }.get(family_value, "Solid"))
        interphase_family.setCurrentIndex(family_index if family_index >= 0 else 0)

        interphase_structure = builder._make_combo([])
        interphase_structure.setFixedWidth(120)
        interphase_structure.setToolTip("Structure used inside the interphase band when TPMS, Lattice, Porous, or Auxetic is selected.")

        interphase_cell = QLineEdit(str((preserved or {}).get("interphase_cell", "1")))
        interphase_cell.setAlignment(Qt.AlignCenter)
        interphase_cell.setFixedSize(45, 25)
        interphase_cell.setValidator(QDoubleValidator(0.001, 9999.0, 3))
        interphase_cell.validator().setLocale(QLocale(QLocale.C))
        interphase_cell.setToolTip("Interphase unit cell size in millimeters. Active only for structured interphase types.")
        interphase_cell.setStyleSheet(
            "QLineEdit { background: #FFFFFF; color: #18212F; border: 1px solid #B8C3D1; "
            "border-radius: 4px; padding: 0px; font-size: 10pt; }"
        )

        interphase_density = QLineEdit(str((preserved or {}).get("interphase_density", "30")))
        interphase_density.setAlignment(Qt.AlignCenter)
        interphase_density.setFixedSize(45, 25)
        interphase_density.setValidator(QDoubleValidator(0.1, 99.9, 2))
        interphase_density.validator().setLocale(QLocale(QLocale.C))
        interphase_density.setToolTip("Target relative density for the interphase structure. Active only for structured interphase types.")
        interphase_density.setStyleSheet(
            "QLineEdit { background: #FFFFFF; color: #18212F; border: 1px solid #B8C3D1; "
            "border-radius: 4px; padding: 0px; font-size: 10pt; }"
        )

        ip_layout.addWidget(_ip_label("Thickness"), 0, 0)
        ip_layout.addWidget(thickness_box, 0, 1, 1, 2)
        ip_layout.addWidget(_ip_label("Type"), 0, 3)
        ip_layout.addWidget(interphase_family, 0, 4)
        ip_layout.addWidget(_ip_label("Structure"), 1, 0)
        ip_layout.addWidget(interphase_structure, 1, 1, 1, 2)
        ip_layout.addWidget(_ip_label("Cell"), 1, 3)
        ip_layout.addWidget(interphase_cell, 1, 4)
        ip_layout.addWidget(_ip_label("Density"), 1, 5)
        ip_layout.addWidget(interphase_density, 1, 6)
        ip_layout.setColumnStretch(7, 1)

        def _family_key() -> str:
            text = interphase_family.currentText().strip().lower()
            if text == "solid":
                return "solid"
            if text == "lattice":
                return "lattice"
            if text == "porous":
                return "porous"
            if text == "auxetic":
                return "auxetic"
            if text == "tpms":
                return "tpms"
            return "blend"

        def _sync_interphase_controls(refresh: bool = True) -> None:
            active = bool(interphase_btn.isChecked())
            key = _family_key()
            interphase_btn.setStyleSheet(_interphase_style(active))
            interphase_panel.setVisible(active)
            items = ["Blend"] if key == "blend" else (["Solid"] if key == "solid" else builder._fusion_items_for_family(key))
            current = str((preserved or {}).get("interphase_structure", "Solid" if key == "solid" else "Gyroid"))
            existing = interphase_structure.currentData() or interphase_structure.currentText()
            interphase_structure.blockSignals(True)
            interphase_structure.clear()
            for item in items:
                interphase_structure.addItem(item, item)
            target = existing if existing in items else current
            found = interphase_structure.findText(target)
            interphase_structure.setCurrentIndex(found if found >= 0 else 0)
            interphase_structure.blockSignals(False)
            show_structure = key not in {"blend", "solid"}
            interphase_structure.setEnabled(show_structure)
            interphase_cell.setEnabled(key not in {"blend", "solid"})
            interphase_density.setEnabled(key not in {"blend", "solid"})
            if refresh:
                builder._refresh_sequential_ui(mode)

        interphase_btn.toggled.connect(lambda _checked: _sync_interphase_controls(True))
        interphase_family.currentTextChanged.connect(lambda _text: _sync_interphase_controls(True))
        interphase_structure.currentTextChanged.connect(lambda _text, m=mode: builder._refresh_sequential_ui(m))
        interphase_thickness.textChanged.connect(lambda _text, m=mode: builder._refresh_sequential_ui(m))
        interphase_cell.textChanged.connect(lambda _text, m=mode: builder._refresh_sequential_ui(m))
        interphase_density.textChanged.connect(lambda _text, m=mode: builder._refresh_sequential_ui(m))
        _sync_interphase_controls(False)
        fl.addWidget(interphase_panel)

    params_container = QWidget()
    params_layout = QVBoxLayout(params_container)
    params_layout.setContentsMargins(0, 0, 0, 0)
    params_layout.setSpacing(3)
    fl.addWidget(params_container)

    merge_widget = {
        "title": title,
        "method": method_combo,
        "method_buttons": method_buttons,
        "tolerance": tolerance_spin,
        "interphase_enabled": interphase_btn,
        "interphase_thickness": interphase_thickness,
        "interphase_family": interphase_family,
        "interphase_structure": interphase_structure,
        "interphase_cell": interphase_cell,
        "interphase_density": interphase_density,
        "group_buttons": group_buttons,
        "group_rows": group_rows,
        "description": desc,
        "params_container": params_container,
        "params_layout": params_layout,
        "param_widgets": {},
    }

    def _on_method_changed(_text):
        method = merge_method_by_display_name(builder._selected_merge_display_name(method_combo))
        desc.setText(method.short_description)
        for display_name, button in method_buttons.items():
            button.blockSignals(True)
            button.setChecked(display_name == method.display_name)
            button.setStyleSheet(builder._merge_method_button_style(display_name == method.display_name))
            button.blockSignals(False)
        builder._populate_merge_parameter_panel(mode, merge_widget)
        builder._refresh_sequential_ui(mode)

    method_combo.currentTextChanged.connect(_on_method_changed)
    if tolerance_spin is not None:
        tolerance_spin.valueChanged.connect(lambda _value, m=mode: builder._refresh_sequential_ui(m))
    _on_method_changed(method_combo.currentText())
    if preserved:
        builder._populate_merge_parameter_panel(mode, merge_widget, preserved)
    return frame, merge_widget


def refresh_sequential_merge_labels(builder, mode: str):
    state = sequential_mode_state(builder, mode)
    structures = getattr(builder.app, state["structure_widgets_attr"], [])
    merges = getattr(builder.app, state["merge_widgets_attr"], [])
    for index, merge_widget in enumerate(merges):
        left_default = f"S{index + 1}" if mode == "Hybrid" else f"Structure {index + 1}"
        right_default = f"S{index + 2}" if mode == "Hybrid" else f"Structure {index + 2}"
        left_name = structures[index]["name"].text().strip() or left_default
        right_name = structures[index + 1]["name"].text().strip() or right_default
        left_short = f"S{index + 1}" if left_name.startswith("Structure ") else left_name
        right_short = f"S{index + 2}" if right_name.startswith("Structure ") else right_name
        merge_widget["title"].setText(f"Merge R {index + 1}: {left_short}-{right_short}")
        method = merge_method_by_display_name(builder._selected_merge_display_name(merge_widget["method"]))
        merge_widget["description"].setText(method.short_description)


def rebuild_sequential_regions(builder, mode: str, count: int):
    state = sequential_mode_state(builder, mode)
    preserved_structures, preserved_merges = capture_sequential_state(builder, mode)
    layout = getattr(builder.app, state["layout_attr"])
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().deleteLater()

    structure_widgets = []
    merge_widgets = []
    for index in range(count):
        frame, widget = make_structure_card(
            builder,
            mode,
            index,
            preserved_structures[index] if index < len(preserved_structures) else None,
        )
        merge_widget = None
        if index < count - 1:
            merge_frame, merge_widget = make_merge_card(
                builder,
                mode,
                index,
                preserved_merges[index] if index < len(preserved_merges) else None,
            )
            if mode == "Hybrid":
                widget["layout"].addWidget(merge_frame)
            else:
                layout.addWidget(merge_frame)
            merge_widgets.append(merge_widget)
        layout.addWidget(frame)
        structure_widgets.append(widget)

    layout.addStretch()
    setattr(builder.app, state["structure_widgets_attr"], structure_widgets)
    setattr(builder.app, state["merge_widgets_attr"], merge_widgets)
    for region in structure_widgets:
        for widget in [region["name"], region["tpms"], region["density"], region["custom"], region["eq"]]:
            builder.app.register_live_preview_widget(widget, mode)
        if builder._is_fusion_mode(mode):
            builder.app.register_live_preview_widget(region["family"], mode)
    for merge in merge_widgets:
        builder.app.register_live_preview_widget(merge["method"], mode)
        if merge.get("tolerance") is not None:
            builder.app.register_live_preview_widget(merge["tolerance"], mode)
        if merge.get("interphase_enabled") is not None:
            builder.app.register_live_preview_widget(merge["interphase_enabled"], mode)
        if merge.get("interphase_thickness") is not None:
            builder.app.register_live_preview_widget(merge["interphase_thickness"], mode)
        if merge.get("interphase_family") is not None:
            builder.app.register_live_preview_widget(merge["interphase_family"], mode)
        if merge.get("interphase_structure") is not None:
            builder.app.register_live_preview_widget(merge["interphase_structure"], mode)
        if merge.get("interphase_cell") is not None:
            builder.app.register_live_preview_widget(merge["interphase_cell"], mode)
        if merge.get("interphase_density") is not None:
            builder.app.register_live_preview_widget(merge["interphase_density"], mode)
        for widget in merge.get("param_widgets", {}).values():
            builder.app.register_live_preview_widget(widget, mode)
    builder._refresh_sequential_ui(mode)


def refresh_sequential_ui(builder, mode: str):
    refresh_sequential_merge_labels(builder, mode)
    equation_box = builder.app.page_meta.get(mode, {}).get("equation_box")
    if equation_box is not None:
        builder._set_equation_text(equation_box, sequential_equation_text(builder, mode))
    debug_label = builder.app.page_meta.get(mode, {}).get("debug_label")
    if debug_label is not None:
        state = sequential_mode_state(builder, mode)
        structures = getattr(builder.app, state["structure_widgets_attr"], [])
        axis_key = "hy_axis" if mode == "Hybrid" else f"{mode}_axis"
        axis = builder.app.inputs.get(axis_key).currentText() if builder.app.inputs.get(axis_key) is not None else "Z"
        debug_parts = [
            f"S{index + 1}={_combo_selected_value(structure['tpms'])}"
            for index, structure in enumerate(structures)
        ]
        debug_parts.append(f"Axis={axis}")
        debug_label.setText(" | ".join(debug_parts))
    builder._rebuild_sequential_live_controls(mode)


def rebuild_sequential_live_controls(builder, mode: str):
    meta = builder.app.page_meta.get(mode, {})
    dynamic_layout = meta.get("live_dynamic_layout")
    dynamic_group = meta.get("live_dynamic_group")
    if dynamic_layout is None or dynamic_group is None:
        return

    while dynamic_layout.count():
        item = dynamic_layout.takeAt(0)
        if item.widget():
            item.widget().deleteLater()

    slider_count = 0
    state = sequential_mode_state(builder, mode)

    density_group = QGroupBox("Structure Sliders")
    density_layout = QVBoxLayout()
    density_layout.setSpacing(4)
    density_group.setLayout(density_layout)
    for index, structure in enumerate(getattr(builder.app, state["structure_widgets_attr"], []), start=1):
        builder._add_external_bound_slider(
            density_layout,
            structure["density"],
            f"S{index} Density",
            5.0,
            95.0,
            100,
            mode,
            integer=False,
        )
        slider_count += 1
    dynamic_layout.addWidget(density_group)

    for index, merge in enumerate(getattr(builder.app, state["merge_widgets_attr"], []), start=1):
        method = merge_method_by_display_name(merge["method"].currentText())
        method_group = QGroupBox(f"Merge {index} Sliders")
        method_layout = QVBoxLayout()
        method_layout.setSpacing(4)
        method_group.setLayout(method_layout)
        local_count = 0
        for definition in method.parameter_definitions():
            control = merge.get("param_widgets", {}).get(definition.key)
            spec = builder._merge_parameter_slider_spec(definition)
            if control is None or spec is None or not isinstance(control, QLineEdit):
                continue
            minimum, maximum, scale, integer = spec
            builder._add_external_bound_slider(
                method_layout,
                control,
                f"M{index} {builder._compact_merge_parameter_caption(definition.key, definition.label)}",
                minimum,
                maximum,
                scale,
                mode,
                integer=integer,
            )
            local_count += 1
            slider_count += 1
        method_group.setVisible(local_count > 0)
        if local_count > 0:
            dynamic_layout.addWidget(method_group)

    dynamic_group.setVisible(slider_count > 0)


def update_hybrid_card_opacity(builder, value: int, value_label: QLabel | None = None):
    builder.app.hybrid_card_alpha = int(max(0, min(120, int(value))))
    if value_label is not None:
        value_label.setText(str(int(builder.app.hybrid_card_alpha)))
    state = sequential_mode_state(builder, "Hybrid")
    for index, widget in enumerate(getattr(builder.app, state["structure_widgets_attr"], [])):
        color = _structure_color(widget, index)
        _apply_hybrid_structure_card_color(builder, widget, color)


def collect_sequential_merge_parameters(builder, merge_widget: dict) -> dict:
    method = merge_method_by_display_name(builder._selected_merge_display_name(merge_widget["method"]))
    parameters = method.default_parameters()
    tolerance = merge_widget.get("tolerance")
    if isinstance(tolerance, QDoubleSpinBox):
        parameters["contact_tolerance"] = float(tolerance.value())
    interphase_enabled = merge_widget.get("interphase_enabled")
    interphase_thickness = merge_widget.get("interphase_thickness")
    if isinstance(interphase_enabled, QPushButton) and hasattr(interphase_thickness, "value"):
        parameters["interphase_enabled"] = bool(interphase_enabled.isChecked())
        parameters["interphase_thickness"] = float(interphase_thickness.value())
        family_widget = merge_widget.get("interphase_family")
        structure_widget = merge_widget.get("interphase_structure")
        cell_widget = merge_widget.get("interphase_cell")
        density_widget = merge_widget.get("interphase_density")
        if isinstance(family_widget, QComboBox):
            parameters["interphase_family"] = family_widget.currentText().strip().lower()
        if isinstance(structure_widget, QComboBox):
            parameters["interphase_structure"] = structure_widget.currentData() or structure_widget.currentText()
        if isinstance(cell_widget, QLineEdit):
            parameters["interphase_cell"] = float(cell_widget.text() or 1.0)
        if isinstance(density_widget, QLineEdit):
            parameters["interphase_density"] = float(density_widget.text() or 30.0)
    for definition in method.parameter_definitions():
        control = merge_widget["param_widgets"].get(definition.key)
        if control is None:
            continue
        if isinstance(control, (QComboBox, _NoScrollComboBox, _ChoiceButtonGroup)):
            parameters[definition.key] = control.currentText()
        elif definition.kind == "int":
            parameters[definition.key] = int(float(control.text() or definition.default))
        else:
            parameters[definition.key] = float(control.text() or definition.default)
    return parameters


def sequential_equation_text(builder, mode: str):
    state = sequential_mode_state(builder, mode)
    structures = getattr(builder.app, state["structure_widgets_attr"], [])
    merges = getattr(builder.app, state["merge_widgets_attr"], [])
    blocks = []
    for index, structure in enumerate(structures, start=1):
        family = builder._family_key_from_text(structure["family"].currentText())
        name = structure["name"].text().strip() or f"Structure {index}"
        structure_name = _combo_selected_value(structure["tpms"])
        density = structure["density"].text() or "30"
        if structure["custom"].isChecked():
            formula = structure["eq"].toPlainText().strip() or "Custom equation not provided."
        else:
            formula = get_lattice_equation(structure_name, family)
        blocks.append(
            f"Structure {index}: {name}\n"
            f"Selected Generator: {structure_name}\n"
            f"Family: {structure['family'].currentText()} | Density: {density}%\n"
            f"{formula}"
        )
    for index, merge_widget in enumerate(merges):
        method = merge_method_by_display_name(builder._selected_merge_display_name(merge_widget["method"]))
        left_name = structures[index]["name"].text().strip() or f"Structure {index + 1}"
        right_name = structures[index + 1]["name"].text().strip() or f"Structure {index + 2}"
        blocks.append(
            method.description_block(
                f"Merge Region {index + 1}",
                left_name,
                right_name,
                collect_sequential_merge_parameters(builder, merge_widget),
            )
        )
    return builder._append_twist_note("\n\n".join(blocks), mode)


def create_sequential_merge_page(builder, mode: str):
    scroll, _, layout = builder._make_scroll_page()
    title = QLabel(builder.app.mode_titles[mode])
    title.setProperty("role", "heading")
    subtitle = QLabel(builder._subtitle_for_mode(mode))
    subtitle.setProperty("role", "subtle")
    title_row = QHBoxLayout()
    title_row.setContentsMargins(0, 0, 0, 0)
    title_row.setSpacing(6)
    title_row.addWidget(title)
    builder._add_coordinate_selector(title_row, mode)
    title_row.addStretch()
    layout.addLayout(title_row)
    layout.addWidget(subtitle)

    params = builder._make_group(PAGE_TITLES["EN"]["parameters"])
    pl = params.layout()
    cell_key = "hy_cell" if mode == "Hybrid" else f"{mode}_cell"
    axis_key = "hy_axis" if mode == "Hybrid" else f"{mode}_axis"
    builder.add_input(pl, cell_key, "Unit Cell Size", 1, "mm")
    builder.add_input(pl, axis_key, "Merge Axis", is_dropdown=True, combo_items=AXES_ITEMS, wide=196)
    builder.app.inputs[axis_key].setCurrentText("Z")
    unit_cell_group = None
    if mode == "Hybrid":
        cell_row = builder.app.input_meta[cell_key]["row"]
        axis_row = builder.app.input_meta[axis_key]["row"]
        axis_label = builder.app.input_meta[axis_key]["label"]
        if axis_label is not None:
            axis_label.setMinimumWidth(64)
            axis_label.setMaximumWidth(64)
        combined_row = QWidget()
        combined_layout = QHBoxLayout(combined_row)
        combined_layout.setContentsMargins(0, 0, 0, 0)
        combined_layout.setSpacing(8)
        combined_layout.addWidget(cell_row)
        combined_layout.addWidget(axis_row)
        combined_layout.addStretch()
        pl.addWidget(combined_row)
    else:
        unit_cell_group = builder._build_unit_cell_group(mode, [cell_key])
        if unit_cell_group is not None:
            layout.addWidget(unit_cell_group)
    layout.addWidget(params)

    sample = builder._make_group(PAGE_TITLES["EN"]["sample"])
    sl = sample.layout()
    builder.add_input(sl, f"{mode}_bound", "Boundary Shape", is_dropdown=True, combo_items=["Cuboid", "Cylindrical", "Spherical"], wide=196)
    builder.add_input(sl, f"{mode}_radius", "Radius", 1, "mm")
    builder.add_input(sl, f"{mode}_lx", "Sample Length (X)", 5, "mm")
    builder.add_input(sl, f"{mode}_ly", "Sample Width (Y)", 5, "mm")
    builder.add_input(sl, f"{mode}_lz", "Sample Height (Z)", 5, "mm")
    builder.add_input(sl, f"{mode}_mesh", "Mesh Density Points", 30, "")
    sl.addWidget(builder._create_sandwich_row(mode, default_thickness=1.0))
    builder.app.inputs[f"{mode}_bound"].currentTextChanged.connect(lambda _, m=mode: builder.app.update_radius_state(m))
    layout.addWidget(sample)

    regions_group = builder._make_group(PAGE_TITLES["EN"]["regions"])
    rl = regions_group.layout()
    if mode == "Hybrid" and not hasattr(builder.app, "hybrid_card_alpha"):
        builder.app.hybrid_card_alpha = 62
    count_row = QHBoxLayout()
    count_row.setSpacing(5)
    count_lbl = QLabel("Number of Structures")
    count_lbl.setMinimumWidth(132)
    count_input = QLineEdit("3")
    count_input.setFixedWidth(builder._numeric_input_width_px())
    count_input.setAlignment(Qt.AlignLeft)
    count_input.setStyleSheet("background: white !important; background-color: white !important;")
    validator = QDoubleValidator(2, 10, 0)
    validator.setLocale(QLocale(QLocale.C))
    count_input.setValidator(validator)
    apply_btn = QPushButton("Apply")
    apply_btn.setFixedSize(72, 28)
    apply_btn.setStyleSheet(
        f"QPushButton {{ background: {C_BTN_BLUE}; color: white; font-weight: 700; font-size: 10px; "
        f"border-radius: 6px; border: none; padding: 0px 8px; }}"
        f"QPushButton:hover {{ border: 1.5px solid rgba(255,255,255,0.40); }}"
        f"QPushButton:pressed {{ padding: 0px 8px; }}"
    )
    apply_btn.clicked.connect(lambda: on_sequential_apply(builder, mode))
    count_row.addWidget(count_lbl)
    count_row.addWidget(count_input)
    count_row.addWidget(apply_btn)
    if mode == "Hybrid":
        opacity_btn = QPushButton("Opacity")
        opacity_btn.setCheckable(True)
        opacity_btn.setFixedSize(65, 25)
        opacity_btn.setStyleSheet(builder._region_studio_opacity_button_style(False))
        opacity_slider = builder._make_no_scroll_slider(Qt.Orientation.Horizontal) if hasattr(builder, "_make_no_scroll_slider") else None
        if opacity_slider is None:
            from ui_components.custom_widgets import _NoScrollSlider
            opacity_slider = _NoScrollSlider(Qt.Orientation.Horizontal)
        opacity_slider.setRange(0, 120)
        opacity_slider.setValue(int(builder.app.hybrid_card_alpha))
        opacity_slider.setFixedSize(120, 20)
        opacity_value = QLabel(str(int(builder.app.hybrid_card_alpha)))
        opacity_value.setFixedWidth(25)
        opacity_value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        opacity_value.setProperty("role", "subtle")
        opacity_panel = QWidget()
        opacity_panel.setFixedSize(150, 25)
        opacity_panel_layout = QHBoxLayout(opacity_panel)
        opacity_panel_layout.setContentsMargins(0, 0, 0, 0)
        opacity_panel_layout.setSpacing(5)
        opacity_panel_layout.addWidget(opacity_slider)
        opacity_panel_layout.addWidget(opacity_value)
        opacity_panel.hide()

        opacity_wrap = QWidget()
        opacity_wrap.setFixedSize(150, 25)
        opacity_wrap_layout = QHBoxLayout(opacity_wrap)
        opacity_wrap_layout.setContentsMargins(0, 0, 0, 0)
        opacity_wrap_layout.setSpacing(0)
        opacity_wrap_layout.addWidget(opacity_btn, 0, Qt.AlignRight)
        opacity_wrap_layout.addWidget(opacity_panel, 0, Qt.AlignRight)

        def show_opacity_slider(checked: bool) -> None:
            if checked:
                opacity_btn.hide()
                opacity_slider.show()
                opacity_value.show()
                opacity_panel.show()
                opacity_slider.setFocus(Qt.FocusReason.MouseFocusReason)
            else:
                opacity_panel.hide()
                opacity_btn.show()

        opacity_btn.toggled.connect(show_opacity_slider)
        opacity_slider.valueChanged.connect(lambda value, v=opacity_value: update_hybrid_card_opacity(builder, value, v))
        opacity_filter = _HybridOpacityCloser(opacity_btn, opacity_panel)
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(opacity_filter)
        builder.app.hybrid_opacity_filter = opacity_filter
    count_row.addStretch()
    if mode == "Hybrid":
        count_row.addWidget(opacity_wrap)
    rl.addLayout(count_row)

    debug_label = QLabel("")
    debug_label.setWordWrap(True)
    debug_label.setStyleSheet("font-size: 11px; color: #5A5240; font-weight: 600; border: none; background: transparent;")
    rl.addWidget(debug_label)

    sequence_container = QWidget()
    sequence_container.setStyleSheet("background: transparent;")
    sequence_layout = QVBoxLayout(sequence_container)
    sequence_layout.setContentsMargins(0, 1, 0, 1)
    sequence_layout.setSpacing(4)
    rl.addWidget(sequence_container)

    state = sequential_mode_state(builder, mode)
    setattr(builder.app, state["count_input_attr"], count_input)
    setattr(builder.app, state["apply_btn_attr"], apply_btn)
    setattr(builder.app, state["container_attr"], sequence_container)
    setattr(builder.app, state["layout_attr"], sequence_layout)
    setattr(builder.app, state["scroll_attr"], None)
    setattr(builder.app, state["structure_widgets_attr"], [])
    setattr(builder.app, state["merge_widgets_attr"], [])
    rebuild_sequential_regions(builder, mode, 3)
    layout.addWidget(regions_group)

    twist_group = builder._add_twist_fields(mode)
    layout.addWidget(twist_group)

    if mode in getattr(builder.app, "coordinate_selector_buttons", {}):
        coord_note = QLabel("")
        coord_note.setWordWrap(True)
        coord_note.setVisible(False)
        coord_note.setStyleSheet(
            "QLabel { font-size: 10px; color: #6B4A00; background: #FFF8DC; "
            "border: 1px solid #D4AF37; border-radius: 4px; padding: 3px 7px; }"
        )
        if not hasattr(builder.app, "_coord_notes"):
            builder.app._coord_notes = {}
        builder.app._coord_notes[mode] = coord_note
        layout.addWidget(coord_note)
        builder.app.inputs[f"{mode}_bound"].currentTextChanged.connect(
            lambda _, m=mode: builder._update_coord_note(m)
        )

    actions = builder._make_group(PAGE_TITLES["EN"]["actions"])
    actions_grid = QGridLayout()
    actions.layout().addLayout(actions_grid)
    generate_btn = builder._make_action_button(UI_LABELS["EN"]["generate"], C_BTN_GREEN)
    preview_btn = builder._make_action_button(UI_LABELS["EN"]["preview"], C_BTN_BLUE)
    save_btn = builder._make_action_button(UI_LABELS["EN"]["save_stl"], C_BTN_BEIGE)
    stop_btn = builder._make_action_button(UI_LABELS["EN"]["reset_view"], C_BTN_RED)
    field_btn = builder._make_action_button("Field", C_BTN_BLUE)
    field_btn.setCheckable(True)
    field_btn.setToolTip("Show scalar field coloring for this hybrid/fusion model.")
    generate_btn.clicked.connect(lambda: builder.app.run_generator(mode))
    preview_btn.clicked.connect(lambda: builder.app.run_generator(mode, preview=True))
    save_btn.clicked.connect(builder.app.save_current_stl)
    stop_btn.clicked.connect(builder.app.clear_current_model)
    field_btn.toggled.connect(lambda checked: builder._toggle_hybrid_field_view(field_btn, checked))
    actions_grid.addWidget(generate_btn, 0, 0)
    actions_grid.addWidget(preview_btn, 0, 1)
    actions_grid.addWidget(save_btn, 0, 2)
    actions_grid.addWidget(stop_btn, 0, 3)
    actions_grid.addWidget(field_btn, 1, 0)
    layout.addWidget(actions)

    live_widgets = [
        count_input,
        builder.app.inputs[cell_key],
        builder.app.inputs[axis_key],
        builder.app.inputs[f"{mode}_lx"],
        builder.app.inputs[f"{mode}_ly"],
        builder.app.inputs[f"{mode}_lz"],
        builder.app.inputs[f"{mode}_mesh"],
        builder.app.inputs[f"{mode}_sandwich_en"],
        builder.app.inputs[f"{mode}_sandwich_thk"],
        builder.app.inputs[f"{mode}_bound"],
        builder.app.inputs[f"{mode}_radius"],
    ]
    for region in getattr(builder.app, state["structure_widgets_attr"], []):
        live_widgets.extend([region["name"], region["tpms"], region["density"], region["custom"], region["eq"]])
        if builder._is_fusion_mode(mode):
            live_widgets.append(region["family"])
    for merge in getattr(builder.app, state["merge_widgets_attr"], []):
        live_widgets.append(merge["method"])
        live_widgets.append(merge["tolerance"])
        live_widgets.extend(merge.get("param_widgets", {}).values())
    live_keys = [
        cell_key,
        f"{mode}_radius",
        f"{mode}_mesh",
        f"{mode}_lx",
        f"{mode}_ly",
        f"{mode}_lz",
    ]
    live_group, live_toggle, live_controls_layout = builder._add_live_slider_panel(layout, mode, live_keys, live_widgets)
    live_dynamic_group = QGroupBox("Hybrid / Fusion Sliders")
    live_dynamic_layout = QVBoxLayout()
    live_dynamic_layout.setSpacing(6)
    live_dynamic_group.setLayout(live_dynamic_layout)
    live_controls_layout.addWidget(live_dynamic_group)
    layout.addWidget(live_group)

    equation_group, equation_box = builder._create_equation_group()
    layout.addWidget(equation_group)
    builder._set_equation_text(equation_box, sequential_equation_text(builder, mode))

    builder.app.page_meta[mode] = {
        "title": title,
        "subtitle": subtitle,
        "section_titles": {
            "parameters": params,
            "unit_cell": unit_cell_group,
            "regions": regions_group,
            "twist": twist_group,
            "sample": sample,
            "actions": actions,
            "live": live_group,
            "equation": equation_group,
        },
        "groups": [g for g in [unit_cell_group, params, regions_group, twist_group, sample, actions, live_group, equation_group] if g is not None],
        "equation_group": equation_group,
        "equation_box": equation_box,
        "live_toggle": live_toggle,
        "live_dynamic_group": live_dynamic_group,
        "live_dynamic_layout": live_dynamic_layout,
        "debug_label": debug_label,
        "field_button": field_btn,
    }
    rebuild_sequential_live_controls(builder, mode)
    refresh_sequential_ui(builder, mode)
    builder.app.update_radius_state(mode)
    layout.addStretch()
    return scroll


def on_sequential_apply(builder, mode: str):
    state = sequential_mode_state(builder, mode)
    count_input = getattr(builder.app, state["count_input_attr"])
    try:
        count = max(2, min(10, int(float(count_input.text() or "3"))))
    except (ValueError, AttributeError):
        count = 3
    rebuild_sequential_regions(builder, mode, count)
    refresh_sequential_ui(builder, mode)
