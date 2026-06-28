from __future__ import annotations

from PySide6.QtCore import QLocale, Qt
from PySide6.QtGui import QColor, QDoubleValidator, QIcon, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPlainTextEdit,
    QPushButton,
    QColorDialog,
    QDoubleSpinBox,
    QVBoxLayout,
    QWidget,
)

from constants import C_BG_SOFT, C_BORDER, C_BTN_GREEN, C_BTN_RED
from services.merge_methods import merge_method_by_display_name, merge_method_options
from services.structure_family_visibility import VISIBLE_INTERPHASE_LABELS, VISIBLE_STRUCTURE_FAMILIES, VISIBLE_STRUCTURE_LABELS
from services.model_service_constants import (
    CORE_LAYER_BOUNDARY_TOOLTIP,
    CORE_LAYER_CENTER_X_KEY,
    CORE_LAYER_CENTER_Y_KEY,
    CORE_LAYER_CENTER_Z_KEY,
    CORE_LAYER_DEFAULT_SPAN_MM,
    CORE_LAYER_DISTANCE_MAX_MM,
    CORE_LAYER_DISTANCE_MIN_MM,
    CORE_LAYER_ENABLED_KEY,
    CORE_LAYER_HEIGHT_KEY,
    CORE_LAYER_HEIGHT_Z_KEY,
    CORE_LAYER_LENGTH_X_KEY,
    CORE_LAYERS_MODE,
    CORE_LAYER_RANGE_FROM_KEY,
    CORE_LAYER_RANGE_TO_KEY,
    CORE_LAYER_SUBTRACT_CENTER_X_KEY,
    CORE_LAYER_SUBTRACT_CENTER_Y_KEY,
    CORE_LAYER_SUBTRACT_CENTER_Z_KEY,
    CORE_LAYER_SUBTRACT_ENABLED_KEY,
    CORE_LAYER_SUBTRACT_HEIGHT_KEY,
    CORE_LAYER_SUBTRACT_LENGTH_X_KEY,
    CORE_LAYER_SUBTRACT_VOLUME_SHAPE_KEY,
    CORE_LAYER_SUBTRACT_WIDTH_Y_KEY,
    CORE_LAYER_VOLUME_SHAPE_KEY,
    CORE_LAYER_WIDTH_Y_KEY,
    FIELD_THICKNESS_KEY,
    HYBRID_MODE,
    THICKNESS_CONTROL_MODE_KEY,
)
from ui_components.custom_widgets import _EditableLabel
from ui_components.button_styles import (
    equation_toggle_button_style,
    lattice_variant_button_style,
    menu_popup_style,
)
from ui_components.mode_value_collectors import (
    DEFAULT_STRUCTURE_CELL,
    DEFAULT_STRUCTURE_DENSITY,
    DEFAULT_STRUCTURE_THICKNESS,
    STRUCTURE_DENSITY_MODE,
    STRUCTURE_THICKNESS_MODE,
)
from ui_components.density_thickness_memory import (
    density_thickness_memory_key,
    initialize_density_thickness_memory,
    remember_density_thickness_text,
)
from ui_components.core_layer_range_controls import CoreBoundaryInput
from .button_factory import make_equation_toggle_button, make_lattice_variant_button
from .equation_editor_factory import create_custom_equation_editor

HYBRID_STRUCTURE_COLORS = ["#E53935", "#1E88E5", "#43A047", "#FDD835", "#8E24AA", "#FB8C00", "#00ACC1", "#3949AB"]
STRUCTURE_CELL_WIDTH = 46
STRUCTURE_MODE_WIDTH = 76
STRUCTURE_CONTROL_HEIGHT = 24

class _NoScrollDoubleSpinBox(QDoubleSpinBox):
    def wheelEvent(self, event):
        event.ignore()

class _InterphaseThicknessEdit(_NoScrollDoubleSpinBox):
    def __init__(self, value: float, unit_label: QLabel):
        super().__init__()
        self.unit_label = unit_label
        self.setAlignment(Qt.AlignCenter)
        self.setFixedSize(55, 25)
        self.setLocale(QLocale(QLocale.Language.English, QLocale.Country.UnitedStates))
        self.setRange(0.0, 9999.0)
        self.setDecimals(3)
        self.setSingleStep(0.1)
        self.setKeyboardTracking(False)
        self.setToolTip("Physical thickness in millimeters.\nMin-max: 0-9999 mm")
        self.setStyleSheet(
            "QDoubleSpinBox { background: white; color: #18160F; border: 1px solid #BEB082; "
            "border-radius: 4px; padding: 0px; }"
            "QDoubleSpinBox:disabled { background: #E8E3D8; color: #8B8172; }"
        )
        self.setValue(value)

    def setValue(self, value: float) -> None:
        self.unit_label.setText("mm")
        super().setValue(max(float(value), 0.0))


def _make_boundary_position_spin(value: float) -> CoreBoundaryInput:
    field = CoreBoundaryInput(value, CORE_LAYER_DISTANCE_MIN_MM, CORE_LAYER_DISTANCE_MAX_MM)
    field.setToolTip(CORE_LAYER_BOUNDARY_TOOLTIP)
    return field


def _core_structure_controls_enabled(mode: str, preserved: dict | None) -> bool:
    return mode == CORE_LAYERS_MODE or bool((preserved or {}).get(CORE_LAYER_ENABLED_KEY, False))


def _structure_thickness_control_enabled(mode: str, preserved: dict | None) -> bool:
    return mode == HYBRID_MODE or _core_structure_controls_enabled(mode, preserved)


def _compact_line_edit(text: object, width: int, minimum: float, maximum: float, decimals: int) -> QLineEdit:
    field = QLineEdit(str(text))
    field.setFixedSize(width, STRUCTURE_CONTROL_HEIGHT)
    field.setAlignment(Qt.AlignCenter)
    validator = QDoubleValidator(minimum, maximum, decimals)
    validator.setLocale(QLocale(QLocale.C))
    field.setValidator(validator)
    field.setStyleSheet(_structure_line_style())
    return field


def _structure_line_style() -> str:
    return (
        "background: white !important; background-color: white !important; "
        "color: #18160F; border: 1px solid #BEB082; border-radius: 4px;"
    )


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

def sequential_structure_defaults(builder, mode: str, index: int) -> tuple[str, str]:
    if builder._is_fusion_mode(mode):
        family_defaults = list(VISIBLE_STRUCTURE_FAMILIES)
        family = family_defaults[index % len(family_defaults)]
    else:
        family = builder._family_for_mode("Hybrid")
    items = builder._fusion_items_for_family(family)
    name = items[index % len(items)] if items else "Gyroid"
    return family, name

def hybrid_structure_items(builder) -> list[str]:
    return builder._fusion_items_for_family(builder._family_for_mode("Hybrid"))


def _make_structure_cell_input(preserved: dict | None) -> QLineEdit:
    value = (preserved or {}).get("cell", DEFAULT_STRUCTURE_CELL)
    field = _compact_line_edit(value, STRUCTURE_CELL_WIDTH, 0.001, 9999.0, 3)
    field.setToolTip("Unit cell size for this structure in millimeters.")
    return field


def _make_structure_density_mode_button(builder, preserved: dict | None, field: QLineEdit, label: QLabel) -> QPushButton:
    button = QPushButton()
    button.setCheckable(True)
    button.setFixedSize(STRUCTURE_MODE_WIDTH, STRUCTURE_CONTROL_HEIGHT)
    mode = str((preserved or {}).get(THICKNESS_CONTROL_MODE_KEY, STRUCTURE_DENSITY_MODE))
    button.setChecked(mode != STRUCTURE_THICKNESS_MODE)
    _initialize_structure_density_values(field, preserved)
    button.toggled.connect(lambda checked: _sync_structure_density_mode(builder, button, field, label, checked))
    field.textChanged.connect(lambda text: _remember_structure_density_text(button, field, text))
    _sync_structure_density_mode(builder, button, field, label, button.isChecked())
    return button


def _initialize_structure_density_values(field: QLineEdit, preserved: dict | None) -> None:
    initialize_density_thickness_memory(
        field,
        (preserved or {}).get("density", DEFAULT_STRUCTURE_DENSITY),
        (preserved or {}).get(FIELD_THICKNESS_KEY, DEFAULT_STRUCTURE_THICKNESS),
    )


def _sync_structure_density_mode(builder, button: QPushButton, field: QLineEdit, label: QLabel, is_density: bool) -> None:
    _set_structure_density_validator(field, is_density)
    label.setText("Density" if is_density else "Thick.")
    button.setText("Density" if is_density else "Thickness")
    button.setStyleSheet(builder._density_thickness_mode_button_style(is_density))
    _set_structure_density_text(field, density_thickness_memory_key(is_density))


def _set_structure_density_validator(field: QLineEdit, is_density: bool) -> None:
    validator = QDoubleValidator(0.1, 99.9, 2) if is_density else QDoubleValidator(0.001, 9999.0, 3)
    validator.setLocale(QLocale(QLocale.C))
    field.setValidator(validator)
    field.setToolTip("Relative density percentage." if is_density else "Physical thickness in millimeters.")


def _set_structure_density_text(field: QLineEdit, property_name: str) -> None:
    field.blockSignals(True)
    field.setText(str(field.property(property_name) or ""))
    field.blockSignals(False)


def _remember_structure_density_text(button: QPushButton, field: QLineEdit, text: str) -> None:
    remember_density_thickness_text(field, button.isChecked(), text)


def make_structure_card(builder, mode: str, index: int, preserved: dict | None):
    frame = QFrame()
    core_controls_enabled = _core_structure_controls_enabled(mode, preserved)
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
    family_combo = builder._make_combo(list(VISIBLE_STRUCTURE_LABELS))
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
    if mode == "Hybrid":
        custom_check = make_equation_toggle_button(
            "Equation",
            bool((preserved or {}).get("custom_enabled", False)),
            font_px=builder._input_button_font_px(),
        )
        custom_check.setFixedHeight(24)
    else:
        custom_check = QCheckBox("Custom Eq.")
        custom_check.setChecked(bool((preserved or {}).get("custom_enabled", False)))

    if isinstance(custom_check, QCheckBox):
        custom_check.setStyleSheet(f"QCheckBox {{ font-size: {builder._input_text_font_px()}px; }}")

    if mode == "Hybrid" and family_key == "lattice":
        hybrid_variant_wrap = QWidget()
        hybrid_variant_layout = QHBoxLayout(hybrid_variant_wrap)
        hybrid_variant_layout.setContentsMargins(0, 0, 0, 0)
        hybrid_variant_layout.setSpacing(4)
        hybrid_strut_btn = make_lattice_variant_button(
            "Strut",
            hybrid_variant == "Strut",
            font_px=builder._input_button_font_px(),
            width=58,
            height=24,
        )
        hybrid_sheet_btn = make_lattice_variant_button(
            "Sheet",
            hybrid_variant == "Sheet",
            font_px=builder._input_button_font_px(),
            width=58,
            height=24,
        )
        hybrid_variant_layout.addWidget(hybrid_strut_btn)
        hybrid_variant_layout.addWidget(hybrid_sheet_btn)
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
    dens_input.setFixedSize(48, STRUCTURE_CONTROL_HEIGHT)
    dens_input.setAlignment(Qt.AlignCenter)
    v_dens = QDoubleValidator(0.1, 99.9, 2)
    v_dens.setLocale(QLocale(QLocale.C))
    dens_input.setValidator(v_dens)
    dens_input.setStyleSheet(_structure_line_style())
    dens_input.setPlaceholderText("Density")
    cell_input = _make_structure_cell_input(preserved) if core_controls_enabled else None
    density_mode = _make_structure_density_mode_button(builder, preserved, dens_input, dens_lbl) if _structure_thickness_control_enabled(mode, preserved) else None

    if mode == "Hybrid":
        header.setFixedWidth(44)
        type_combo.setFixedWidth(116)
        header_row.insertWidget(0, color_chip)
        header_row.addWidget(type_combo)
        header_row.addStretch()
        header_row.addWidget(custom_check, 0, Qt.AlignBottom)
        fl.addLayout(header_row)
        hybrid_row = QHBoxLayout()
        hybrid_row.setContentsMargins(0, 0, 0, 0)
        hybrid_row.setSpacing(4)
        if hybrid_variant_wrap is not None:
            hybrid_row.addWidget(hybrid_variant_wrap)
        hybrid_row.addStretch()
        hybrid_row.addWidget(density_mode)
        hybrid_row.addWidget(dens_input)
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
        structure_col = next_col
        if core_controls_enabled and cell_input is not None and density_mode is not None:
            fields.addWidget(_field_label("Cell", "Unit cell size in millimeters", width=STRUCTURE_CELL_WIDTH), 0, 1)
            fields.addWidget(_field_label("Mode", "Density or thickness control", width=STRUCTURE_MODE_WIDTH), 0, 2)
            structure_col = 3
        if builder._is_fusion_mode(mode):
            fields.addWidget(_field_label("Family", width=family_combo_width), 0, structure_col)
            fields.setColumnMinimumWidth(structure_col + 1, 6)
            next_col = structure_col + 2
        else:
            next_col = structure_col
        fields.addWidget(_field_label("Structure", width=structure_combo_width), 0, next_col)

        fields.addWidget(dens_input, 1, 0)
        if core_controls_enabled and cell_input is not None and density_mode is not None:
            fields.addWidget(cell_input, 1, 1)
            fields.addWidget(density_mode, 1, 2)
        if builder._is_fusion_mode(mode):
            family_combo.setFixedWidth(family_combo_width)
            type_combo.setFixedWidth(structure_combo_width)
            fields.addWidget(family_combo, 1, structure_col)
            fields.addWidget(type_combo, 1, next_col)
        else:
            type_combo.setFixedWidth(structure_combo_width)
            fields.addWidget(type_combo, 1, next_col)

        fields.setColumnStretch(0, 0)
        if builder._is_fusion_mode(mode):
            for column in range(next_col + 1):
                fields.setColumnStretch(column, 0)
        else:
            for column in range(next_col + 1):
                fields.setColumnStretch(column, 0)
        fl.addLayout(fields)

    eq_editor = create_custom_equation_editor("sin(X)*cos(Y) + sin(Y)*cos(Z) + sin(Z)*cos(X)")
    eq_editor.setVisible(custom_check.isChecked())
    eq_editor.setEnabled(custom_check.isChecked())
    eq_editor.setPlainText(str((preserved or {}).get("custom_equation", "")))
    fl.addWidget(eq_editor)

    def _toggle_custom(checked):
        eq_editor.setVisible(checked)
        eq_editor.setEnabled(checked)
        if mode == "Hybrid":
            custom_check.setStyleSheet(equation_toggle_button_style(bool(checked), builder._input_button_font_px()))

    def _choose_color():
        nonlocal structure_color
        menu = QMenu(color_chip)
        menu.setStyleSheet(menu_popup_style())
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
        active_style = lattice_variant_button_style(True, builder._input_button_font_px())
        idle_style = lattice_variant_button_style(False, builder._input_button_font_px())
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
        _toggle_custom(custom_check.isChecked())
    # header (_EditableLabel) is a QLineEdit subclass → textChanged fires on rename
    header.editingFinished.connect(lambda m=mode: builder._refresh_sequential_ui(m))
    for widget in [type_combo, dens_input, cell_input, density_mode, custom_check, eq_editor]:
        if widget is None:
            continue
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
        "cell": cell_input,
        "density_mode": density_mode,
        "density": dens_input,
        "custom": custom_check,
        "eq": eq_editor,
        "layout": fl,
        "frame": frame,
        "color": structure_color,
        "color_chip": color_chip,
        "color_chip_style": _color_chip_style,
        **_preserved_core_volume_state(preserved),
        CORE_LAYER_RANGE_FROM_KEY: (preserved or {}).get(CORE_LAYER_RANGE_FROM_KEY),
        CORE_LAYER_RANGE_TO_KEY: (preserved or {}).get(CORE_LAYER_RANGE_TO_KEY),
        CORE_LAYER_HEIGHT_Z_KEY: (preserved or {}).get(CORE_LAYER_HEIGHT_Z_KEY),
    }


def _preserved_core_volume_state(preserved: dict | None) -> dict[str, object]:
    keys = (
        CORE_LAYER_VOLUME_SHAPE_KEY,
        CORE_LAYER_CENTER_X_KEY, CORE_LAYER_CENTER_Y_KEY, CORE_LAYER_CENTER_Z_KEY,
        CORE_LAYER_LENGTH_X_KEY, CORE_LAYER_WIDTH_Y_KEY, CORE_LAYER_HEIGHT_KEY,
        CORE_LAYER_SUBTRACT_ENABLED_KEY, CORE_LAYER_SUBTRACT_VOLUME_SHAPE_KEY,
        CORE_LAYER_SUBTRACT_CENTER_X_KEY,
        CORE_LAYER_SUBTRACT_CENTER_Y_KEY, CORE_LAYER_SUBTRACT_CENTER_Z_KEY,
        CORE_LAYER_SUBTRACT_LENGTH_X_KEY, CORE_LAYER_SUBTRACT_WIDTH_Y_KEY,
        CORE_LAYER_SUBTRACT_HEIGHT_KEY,
    )
    return {key: (preserved or {}).get(key) for key in keys}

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
    boundary_position = None
    core_layer_enabled = mode != CORE_LAYERS_MODE and bool((preserved or {}).get(CORE_LAYER_ENABLED_KEY, False))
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
    if core_layer_enabled:
        boundary_position = _make_boundary_position_spin(
            float((preserved or {}).get("boundary_position", CORE_LAYER_DEFAULT_SPAN_MM))
        )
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

        interphase_family = builder._make_combo(list(VISIBLE_INTERPHASE_LABELS))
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
        }.get(family_value, "Solid"))
        interphase_family.setCurrentIndex(family_index if family_index >= 0 else 0)

        interphase_structure = builder._make_combo([])
        interphase_structure.setFixedWidth(120)
        interphase_structure.setToolTip("Structure used inside the interphase band when TPMS, Lattice, or Porous is selected.")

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
        "boundary_position": boundary_position,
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
    if boundary_position is not None:
        boundary_position.valueChanged.connect(lambda _value, m=mode: builder._refresh_sequential_ui(m))
    _on_method_changed(method_combo.currentText())
    if preserved:
        builder._populate_merge_parameter_panel(mode, merge_widget, preserved)
    return frame, merge_widget
