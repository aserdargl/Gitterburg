from __future__ import annotations

from PySide6.QtCore import QLocale, Qt
from PySide6.QtGui import QColor, QDoubleValidator, QIcon, QPixmap
from PySide6.QtWidgets import (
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
    QVBoxLayout,
    QWidget,
)

from constants import C_BG_SOFT, C_BORDER, DEFAULT_TPMS_ITEM, TRUSS_LATTICE_LABEL
from services.merge_methods import merge_method_by_display_name, merge_method_options
from services.structure_family_visibility import VISIBLE_INTERPHASE_LABELS, VISIBLE_STRUCTURE_LABELS
from services.lattice_variant_constants import LATTICE_VARIANT_KEY, LATTICE_VARIANTS
from services.structure_equation_choice import items_with_equation_choice
from ui_components.sequential_structure_defaults import sequential_structure_defaults
from services.model_service_constants import (
    CORE_LAYER_CENTER_X_KEY,
    CORE_LAYER_CENTER_Y_KEY,
    CORE_LAYER_CENTER_Z_KEY,
    CORE_LAYER_ENABLED_KEY,
    CORE_LAYER_HEIGHT_KEY,
    CORE_LAYER_LENGTH_X_KEY,
    CORE_LAYERS_MODE,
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
from services.fusion_mode_constants import is_fusion_mode
from services.advanced_assembly_constants import ADVANCED_ASSEMBLY_MODE, ARCHITECTURE_REGIONS_MODE
from ui_components.custom_widgets import _EditableLabel
from ui_components.dropdown_styles import STANDARD_DROPDOWN_WIDTH
from ui_components.inspector_control_heights import INSPECTOR_CONTROL_HEIGHT
from ui_components.numeric_stepper import NumericStepper
from ui_components.button_styles import (
    display_toggle_button_style,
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
from ui_components.structure_card_styles import _hybrid_card_style
from ui_components.fusion_layout_constants import FUSION_CARD_SPACING
from .button_factory import make_display_toggle_button
from .equation_editor_factory import create_custom_equation_editor
from .structure_equation_selection import sync_structure_equation_editor

HYBRID_STRUCTURE_COLORS = ["#E53935", "#1E88E5", "#43A047", "#FDD835", "#8E24AA", "#FB8C00", "#00ACC1", "#3949AB"]
HYBRID_MERGE_BUTTON_FONT_FALLBACK = 11
STRUCTURE_CELL_WIDTH = 46
STRUCTURE_MODE_WIDTH = 76
STRUCTURE_CONTROL_HEIGHT = 24
INTERPHASE_STEPPER_WIDTH = 70
FUSION_HEADER_NAME_WIDTH = 76
FUSION_HEADER_DENSITY_WIDTH = 42
FUSION_HEADER_CELL_WIDTH = 42


def _is_hybrid_composer(mode: str) -> bool:
    return mode in {HYBRID_MODE, ADVANCED_ASSEMBLY_MODE, ARCHITECTURE_REGIONS_MODE}

class _InterphaseThicknessEdit(NumericStepper):
    def __init__(self, value: float, unit_label: QLabel):
        super().__init__(0.0, 9999.0, 3, 0.1)
        self.unit_label = unit_label
        self.setFixedSize(INTERPHASE_STEPPER_WIDTH, 25)
        self.setToolTip("Physical thickness in millimeters.\nMin-max: 0-9999 mm")
        self.setValue(value)

    def setValue(self, value: float) -> None:
        self.unit_label.setText("mm")
        super().setValue(max(float(value), 0.0))


def _core_structure_controls_enabled(mode: str, preserved: dict | None) -> bool:
    return mode == CORE_LAYERS_MODE or bool((preserved or {}).get(CORE_LAYER_ENABLED_KEY, False))


def _structure_thickness_control_enabled(mode: str, preserved: dict | None) -> bool:
    return (
        mode == HYBRID_MODE or _core_structure_controls_enabled(mode, preserved)
        or mode in {ADVANCED_ASSEMBLY_MODE, ARCHITECTURE_REGIONS_MODE} or is_fusion_mode(mode)
    )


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

def hybrid_structure_items(builder) -> list[str]:
    return builder._fusion_items_for_family(builder._family_for_mode("Hybrid"))


def _make_structure_cell_input(preserved: dict | None) -> QLineEdit:
    value = (preserved or {}).get("cell", DEFAULT_STRUCTURE_CELL)
    field = _compact_line_edit(value, STRUCTURE_CELL_WIDTH, 0.001, 9999.0, 3)
    field.setPlaceholderText("Cell")
    field.setToolTip("Unit cell size for this structure in millimeters.")
    return field


def _make_structure_density_mode_button(builder, preserved: dict | None, field: QLineEdit, label: QLabel | None) -> QPushButton:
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


def _sync_structure_density_mode(builder, button: QPushButton, field: QLineEdit, label: QLabel | None, is_density: bool) -> None:
    _set_structure_density_validator(field, is_density)
    if label is not None:
        label.setText("Density" if is_density else "Thick.")
    field.setPlaceholderText("Density" if is_density else "Thick.")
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
    from ui_components.gui_slices import drain_slices

    return drain_slices(make_structure_card_steps(builder, mode, index, preserved))


def make_structure_card_steps(builder, mode: str, index: int, preserved: dict | None):
    fusion = is_fusion_mode(mode)
    compact_card = mode == HYBRID_MODE or fusion
    frame = QFrame()
    yield
    core_controls_enabled = _core_structure_controls_enabled(mode, preserved)
    yield
    if _is_hybrid_composer(mode) or is_fusion_mode(mode):
        frame.setObjectName("HybridStructureCard")
    else:
        frame.setStyleSheet(
            f"QFrame {{ background: {C_BG_SOFT}; border: 1px solid {C_BORDER}; border-radius: 6px; }}"
        )
    yield
    fl = QVBoxLayout(frame)
    yield
    fl.setContentsMargins(8, 6, 8, 6)
    yield
    fl.setSpacing(FUSION_CARD_SPACING if is_fusion_mode(mode) else 1)
    yield

    header_row = QHBoxLayout()
    yield
    header_row.setContentsMargins(0, 0, 0, 0)
    yield
    header_row.setSpacing(8)
    yield
    # Editable label: double-click to rename the structure inline.
    # widget_info["name"] points here — API-compatible with QLineEdit.
    default_name = f"S{index + 1}" if _is_hybrid_composer(mode) else f"Structure {index + 1}"
    yield
    header = _EditableLabel((preserved or {}).get("name") or default_name)
    yield
    structure_color = str((preserved or {}).get("color") or HYBRID_STRUCTURE_COLORS[index % len(HYBRID_STRUCTURE_COLORS)])
    yield
    if _is_hybrid_composer(mode) or is_fusion_mode(mode):
        frame.setStyleSheet(_hybrid_card_style(builder, structure_color))
    yield
    color_chip = QPushButton("")
    yield
    chip_size = INSPECTOR_CONTROL_HEIGHT if compact_card else 20
    color_chip.setFixedSize(chip_size, chip_size)
    if compact_card:
        color_chip.setObjectName("StructureColorChip")
        color_chip.setProperty("_gitterburg_keep_button_size", True)
        color_chip.setAccessibleName("Choose sample color")
    yield
    color_chip.setToolTip("Choose sample color")
    yield
    def _color_chip_style(color: str) -> str:
        qcolor = QColor(color if color else "#FFFFFF")
        if not qcolor.isValid():
            qcolor = QColor("#FFFFFF")
        selector = "QPushButton#StructureColorChip" if compact_card else "QPushButton"
        return (
            f"{selector} {{ background: {qcolor.name()}; border: 2px solid #42546A; "
            f"border-radius: {0 if compact_card else 5}px; padding: 0px; }}"
            f"{selector}:hover {{ border: 2px solid #1E2E4A; }}"
            f"{selector}:pressed {{ padding: 0px; }}"
        )
    color_chip.setStyleSheet(_color_chip_style(structure_color))
    yield
    color_chip.setProperty("structure_color", structure_color)
    yield
    if not fusion:
        header_row.addWidget(header)
    yield

    family_key, structure_name = sequential_structure_defaults(builder, mode, index)
    yield
    if _is_hybrid_composer(mode):
        family_key = builder._family_for_mode("Hybrid")
    else:
        family_key = (preserved or {}).get("family", family_key)
    yield
    family_combo = builder._make_combo(list(VISIBLE_STRUCTURE_LABELS))
    yield
    family_combo.setCurrentText(builder._family_label_from_key(family_key))
    yield
    family_combo.setFixedWidth(builder._combo_width_px())
    yield
    type_combo = builder._make_combo([])
    yield
    type_combo.setMinimumWidth(builder._combo_width_px())
    yield
    type_combo.setMaximumWidth(builder._combo_width_px())
    yield
    selected_tpms = str((preserved or {}).get("tpms", structure_name))
    yield
    variant_combo = builder._make_combo(list(LATTICE_VARIANTS))
    yield
    variant_combo.setCurrentText(str((preserved or {}).get(LATTICE_VARIANT_KEY, "Strut")))
    yield
    variant_combo.setFixedWidth(72)
    yield
    builder._replace_combo_items(
        type_combo,
        items_with_equation_choice(
            builder._fusion_items_for_family(family_key)
            if builder._is_fusion_mode(mode)
            else hybrid_structure_items(builder)
        ),
    )
    yield
    type_combo.setCurrentText(selected_tpms)
    yield

    fields = QGridLayout()
    yield
    fields.setContentsMargins(0, 0, 0, 0)
    yield
    fields.setHorizontalSpacing(FUSION_CARD_SPACING if is_fusion_mode(mode) else 1)
    yield
    fields.setVerticalSpacing(FUSION_CARD_SPACING if is_fusion_mode(mode) else 1)
    yield
    fields.setAlignment(Qt.AlignLeft | Qt.AlignTop)
    yield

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

    dens_lbl = None if compact_card else _field_label("Density", "Relative density percentage", width=46)
    yield
    dens_input = QLineEdit(str((preserved or {}).get("density", "30")))
    yield
    dens_input.setFixedSize(48, STRUCTURE_CONTROL_HEIGHT)
    yield
    dens_input.setAlignment(Qt.AlignCenter)
    yield
    v_dens = QDoubleValidator(0.1, 99.9, 2)
    yield
    v_dens.setLocale(QLocale(QLocale.C))
    yield
    dens_input.setValidator(v_dens)
    yield
    dens_input.setStyleSheet(_structure_line_style())
    yield
    dens_input.setPlaceholderText("Density")
    yield
    cell_input = _make_structure_cell_input(preserved) if core_controls_enabled else None
    yield
    cell_lbl = _field_label("Cell", "Unit cell size in millimeters") if cell_input is not None else None
    yield
    density_mode = _make_structure_density_mode_button(builder, preserved, dens_input, dens_lbl) if _structure_thickness_control_enabled(mode, preserved) else None
    yield
    variant_label = None
    yield

    if _is_hybrid_composer(mode):
        if mode == HYBRID_MODE:
            header_row.setStretchFactor(header, 1)
        else:
            header.setFixedWidth(44)
        type_combo.setFixedWidth(STANDARD_DROPDOWN_WIDTH)
        header_row.addWidget(type_combo)
        header_row.addWidget(variant_combo)
        if mode == HYBRID_MODE:
            header_row.addWidget(color_chip)
        else:
            header_row.addStretch()
            header_row.insertWidget(0, color_chip)
        fl.addLayout(header_row)
        hybrid_row = QHBoxLayout()
        hybrid_row.setContentsMargins(0, 0, 0, 0)
        hybrid_row.setSpacing(4)
        hybrid_row.addStretch()
        if dens_lbl is not None:
            hybrid_row.addWidget(dens_lbl)
        hybrid_row.addWidget(density_mode)
        hybrid_row.addWidget(dens_input)
        fl.addLayout(hybrid_row)
    else:
        header_row.setSpacing(4)
        dens_input.setFixedWidth(FUSION_HEADER_DENSITY_WIDTH)
        if cell_input is not None:
            cell_input.setFixedWidth(FUSION_HEADER_CELL_WIDTH)
        if density_mode is not None:
            density_mode.setFixedWidth(STRUCTURE_MODE_WIDTH)
        if fusion:
            if cell_input is not None:
                header_row.addWidget(cell_lbl)
                header_row.addWidget(cell_input)
            header_row.addWidget(density_mode)
            header_row.addWidget(dens_input)
            header_row.addStretch()
            header_layout = QVBoxLayout()
            header_layout.setSpacing(FUSION_CARD_SPACING)
            header_layout.addWidget(header)
            header_layout.addLayout(header_row)
            fl.addLayout(header_layout)
            family_combo.setFixedWidth(STANDARD_DROPDOWN_WIDTH)
            family_combo.setAccessibleName("Family")
            type_combo.setAccessibleName("Structure")
            variant_combo.setAccessibleName("Form")
            fields.addWidget(family_combo, 0, 0)
            fields.addWidget(type_combo, 0, 1)
            fields.addWidget(variant_combo, 0, 2)
            fields.addWidget(color_chip, 0, 3)
        else:
            header.setFixedWidth(FUSION_HEADER_NAME_WIDTH)
            header_row.insertWidget(0, color_chip)
            header_row.addWidget(dens_lbl)
            header_row.addWidget(dens_input)
            if cell_input is not None:
                header_row.addWidget(cell_lbl)
                header_row.addWidget(cell_input)
            if density_mode is not None:
                header_row.addWidget(density_mode)
            header_row.addStretch()
            fields.addWidget(_field_label("Structure", width=STANDARD_DROPDOWN_WIDTH), 0, 0)
            fields.addWidget(type_combo, 1, 0)
            variant_label = _field_label("Form", width=72)
            fields.addWidget(variant_label, 0, 1)
            fields.addWidget(variant_combo, 1, 1)
            fl.addLayout(header_row)
        type_combo.setFixedWidth(STANDARD_DROPDOWN_WIDTH)
        fl.addLayout(fields)
    yield

    eq_editor = create_custom_equation_editor("sin(X)*cos(Y) + sin(Y)*cos(Z) + sin(Z)*cos(X)")
    yield
    eq_editor.setPlainText(str((preserved or {}).get("custom_equation", "")))
    yield
    fl.addWidget(eq_editor)
    yield

    def _sync_equation_editor(structure_name):
        sync_structure_equation_editor(structure_name, eq_editor, variant=variant_combo)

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
        if _is_hybrid_composer(mode) or is_fusion_mode(mode):
            frame.setStyleSheet(_hybrid_card_style(builder, structure_color))
        builder._refresh_sequential_ui(mode)

    def _on_family_changed(text):
        current = _combo_selected_value(type_combo)
        family = builder._family_key_from_text(text)
        builder._replace_combo_items(
            type_combo,
            items_with_equation_choice(
                builder._fusion_items_for_family(family)
                if builder._is_fusion_mode(mode)
                else hybrid_structure_items(builder)
            ),
        )
        idx = type_combo.findText(current)
        type_combo.setCurrentIndex(idx if idx >= 0 else 0)
        _sync_variant_visibility()
        builder._refresh_sequential_ui(mode)

    def _sync_variant_visibility() -> None:
        family = builder._family_key_from_text(family_combo.currentText())
        if _is_hybrid_composer(mode):
            family = builder._family_for_mode("Hybrid")
        visible = family == "lattice"
        variant_combo.setVisible(visible)
        if variant_label is not None:
            variant_label.setVisible(visible)

    type_combo.currentTextChanged.connect(_sync_equation_editor)
    yield
    color_chip.clicked.connect(_choose_color)
    yield
    if builder._is_fusion_mode(mode):
        family_combo.currentTextChanged.connect(_on_family_changed)
    else:
        family_combo.setVisible(False)
    yield
    _sync_equation_editor(type_combo.currentText())
    yield
    _sync_variant_visibility()
    yield
    # header (_EditableLabel) is a QLineEdit subclass → textChanged fires on rename
    header.editingFinished.connect(lambda m=mode: builder._refresh_sequential_ui(m))
    yield
    for widget in [type_combo, variant_combo, dens_input, cell_input, density_mode, eq_editor]:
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
    yield

    density_slider_trigger = density_mode if compact_card else dens_lbl
    _bind_structure_inline_sliders(builder, mode, density_slider_trigger, dens_input, cell_lbl, cell_input)
    yield
    return frame, {
        "header": header,
        "name": header,   # alias: code that reads widget["name"].text() still works
        "family": family_combo,
        "tpms": type_combo,
        LATTICE_VARIANT_KEY: variant_combo,
        "cell": cell_input,
        "cell_label": cell_lbl,
        "density_mode": density_mode,
        "density": dens_input,
        "density_label": dens_lbl,
        "eq": eq_editor,
        "layout": fl,
        "frame": frame,
        "color": structure_color,
        "color_chip": color_chip,
        "color_chip_style": _color_chip_style,
        "_core_geometry_state": _preserved_core_geometry_state(preserved),
    }


def _bind_structure_inline_sliders(builder, mode, density_trigger, density_input, cell_label, cell_input) -> None:
    toggle = builder.app.inputs.get(builder.app.live_preview_policy.toggle_key(mode))
    if toggle is None:
        return
    builder._bind_external_inline_live_slider(
        mode, density_trigger, density_input, "Density / Thickness", (0.01, 95.0, 100, False), toggle
    )
    if cell_input is not None:
        builder._bind_external_inline_live_slider(mode, cell_label, cell_input, "Cell", (0.1, 20.0, 100, False), toggle)


def _preserved_core_geometry_state(preserved: dict | None) -> dict[str, object]:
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
    return {key: (preserved or {}).get(key) for key in keys if (preserved or {}).get(key) is not None}


def _merge_button_font_px(builder) -> int:
    return int(getattr(builder.app, "merge_button_font_size", HYBRID_MERGE_BUTTON_FONT_FALLBACK))


def _merge_title_font_px(builder, mode: str) -> int:
    if _is_hybrid_composer(mode):
        return _merge_button_font_px(builder)
    return builder._input_text_font_px()


def make_merge_card(builder, mode: str, index: int, preserved: dict | None):
    from ui_components.gui_slices import drain_slices

    return drain_slices(make_merge_card_steps(builder, mode, index, preserved))


def make_merge_card_steps(builder, mode: str, index: int, preserved: dict | None):
    compact_card = mode == HYBRID_MODE or is_fusion_mode(mode)
    frame = QFrame()
    yield
    hybrid_style = (
        "QFrame { background: #F4F0E2; border: none; border-radius: 4px; }"
        "QLabel { background: transparent; }"
    )
    yield
    default_style = f"QFrame {{ background: #FCFBF5; border: 1px solid {C_BORDER}; border-radius: 6px; }}"
    yield
    if compact_card:
        frame.setObjectName("SequentialMergeCard")
        frame.setStyleSheet(
            f"QFrame#SequentialMergeCard {{ background: {C_BG_SOFT}; border: 1px solid {C_BORDER}; border-radius: 0; }}"
        )
    else:
        frame.setStyleSheet(hybrid_style if _is_hybrid_composer(mode) else default_style)
    yield
    fl = QVBoxLayout(frame)
    yield
    fl.setContentsMargins(8, 5, 8, 5)
    yield
    fl.setSpacing(2)
    yield
    title = QLabel(f"Merge R{index + 1}" if compact_card else "")
    yield
    title.setStyleSheet(
        f"font-size: {_merge_title_font_px(builder, mode)}px; font-weight: 700; "
        "color: #1E2E4A; border: none; background: transparent;"
    )
    yield

    title_row = QHBoxLayout()
    yield
    title_row.setContentsMargins(0, 0, 0, 0)
    yield
    title_row.setSpacing(6)
    yield
    title_column = None
    yield
    if _is_hybrid_composer(mode) and mode != HYBRID_MODE:
        title_column = QVBoxLayout()
        title_column.setContentsMargins(0, 0, 0, 0)
        title_column.setSpacing(2)
        title_column.addWidget(title)
        title_row.addLayout(title_column)
    else:
        title_row.addWidget(title)
        if compact_card:
            title_row.addStretch()
    yield

    method_combo = builder._make_combo([])
    yield
    for display_name in merge_method_options():
        method_combo.addItem(builder._merge_method_short_label(display_name), display_name)
    yield
    selected_method = (preserved or {}).get("method_display", builder._default_merge_display_for_mode(mode))
    yield
    selected_index = method_combo.findData(selected_method)
    yield
    method_combo.setCurrentIndex(selected_index if selected_index >= 0 else 0)
    yield
    method_buttons = {}
    yield
    group_buttons = {}
    yield
    group_rows = {}
    yield
    method_combo.setToolTip("Merge Method")
    yield
    interphase_btn = None
    yield
    interphase_thickness = None
    yield
    interphase_family = None
    yield
    interphase_structure = None
    yield
    interphase_cell = None
    yield
    interphase_density = None
    yield
    interphase_panel = None
    yield
    if _is_hybrid_composer(mode):
        interphase_btn = make_display_toggle_button("Interphase", width=85, height=25)
        interphase_btn.setCheckable(True)
        interphase_btn.setToolTip("Add a controlled transition band between these two hybrid structures.")
        interphase_enabled = bool((preserved or {}).get("interphase_enabled", False))
        interphase_btn.setChecked(interphase_enabled)

        if mode == HYBRID_MODE:
            title_row.addWidget(interphase_btn)
        else:
            title_column.addWidget(interphase_btn, 0, Qt.AlignLeft)
    yield

    if compact_card:
        title_row.addWidget(method_combo)
    else:
        alignment = Qt.AlignTop if title_column is not None else Qt.AlignmentFlag(0)
        title_row.addWidget(method_combo, 0, alignment)
        title_row.addStretch()
    yield
    fl.addLayout(title_row)
    yield

    desc = None
    if not compact_card:
        desc = QLabel("")
        desc.setWordWrap(True)
        desc.setStyleSheet("font-size: 11px; color: #5A5240; border: none; background: transparent;")
        fl.addWidget(desc)
    yield

    if _is_hybrid_composer(mode):
        interphase_panel = QFrame()
        interphase_panel.setObjectName("HybridInterphasePanel")
        interphase_panel.setToolTip(
            "Hybrid interphase controls. Solid is the default physical transition band; Blend keeps only a mathematical smooth transition."
        )
        if mode == HYBRID_MODE:
            interphase_panel.setStyleSheet(
                f"QFrame#HybridInterphasePanel {{ background: transparent; border: 1px solid {C_BORDER}; }}"
            )
        else:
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
        yield

        interphase_family = builder._make_combo(list(VISIBLE_INTERPHASE_LABELS))
        interphase_family.setFixedWidth(STANDARD_DROPDOWN_WIDTH)
        interphase_family.setToolTip(
            "Interphase type. Solid inserts a dense transition band. Blend only smooths the mathematical transition, "
            "without adding a separate material structure."
        )
        family_value = str((preserved or {}).get("interphase_family", "solid")).lower()
        family_index = interphase_family.findText({
            "blend": "Blend",
            "solid": "Solid",
            "tpms": "TPMS",
            "lattice": TRUSS_LATTICE_LABEL,
            "porous": "Porous",
        }.get(family_value, "Solid"))
        interphase_family.setCurrentIndex(family_index if family_index >= 0 else 0)

        interphase_structure = builder._make_combo([])
        interphase_structure.setFixedWidth(STANDARD_DROPDOWN_WIDTH)
        interphase_structure.setToolTip("Structure used inside the interphase band when TPMS, Truss Lattice, or Porous is selected.")
        yield

        interphase_cell = NumericStepper(0.001, 9999.0, 3, 0.1)
        interphase_cell.setFixedSize(INTERPHASE_STEPPER_WIDTH, 25)
        interphase_cell.setValue(float((preserved or {}).get("interphase_cell", 1.0)))
        interphase_cell.setToolTip("Interphase unit cell size in millimeters. Active only for structured interphase types.")

        interphase_density = NumericStepper(0.1, 99.9, 2, 1.0)
        interphase_density.setFixedSize(INTERPHASE_STEPPER_WIDTH, 25)
        interphase_density.setValue(float((preserved or {}).get("interphase_density", 30.0)))
        interphase_density.setToolTip("Target relative density for the interphase structure. Active only for structured interphase types.")
        yield

        if mode == HYBRID_MODE:
            first_field_span = 1
            density_row, density_column = 2, 0
            stretch_column = 4
        else:
            first_field_span = 2
            density_row, density_column = 1, 5
            stretch_column = 7
        second_label_column = 1 + first_field_span
        second_field_column = second_label_column + 1
        ip_layout.addWidget(_ip_label("Thickness"), 0, 0)
        ip_layout.addWidget(thickness_box, 0, 1, 1, first_field_span)
        ip_layout.addWidget(_ip_label("Type"), 0, second_label_column)
        ip_layout.addWidget(interphase_family, 0, second_field_column)
        ip_layout.addWidget(_ip_label("Structure"), 1, 0)
        ip_layout.addWidget(interphase_structure, 1, 1, 1, first_field_span)
        ip_layout.addWidget(_ip_label("Cell"), 1, second_label_column)
        ip_layout.addWidget(interphase_cell, 1, second_field_column)
        ip_layout.addWidget(_ip_label("Density"), density_row, density_column)
        ip_layout.addWidget(interphase_density, density_row, density_column + 1)
        ip_layout.setColumnStretch(stretch_column, 1)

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
            interphase_btn.setStyleSheet(display_toggle_button_style(active, font_px=f"{_merge_button_font_px(builder)}px"))
            interphase_panel.setVisible(active)
            items = ["Blend"] if key == "blend" else (["Solid"] if key == "solid" else builder._fusion_items_for_family(key))
            current = str((preserved or {}).get("interphase_structure", "Solid" if key == "solid" else DEFAULT_TPMS_ITEM))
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
    yield

    params_container = QWidget()
    yield
    params_layout = QVBoxLayout(params_container)
    yield
    params_layout.setContentsMargins(0, 0, 0, 0)
    yield
    params_layout.setSpacing(3)
    yield
    fl.addWidget(params_container)
    yield

    merge_widget = {
        "title": title,
        "method": method_combo,
        "method_buttons": method_buttons,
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
        "param_labels": {},
    }
    yield

    def _sync_method(preserved_state=None):
        method = merge_method_by_display_name(builder._selected_merge_display_name(method_combo))
        if desc is not None:
            desc.setText(method.short_description)
        for display_name, button in method_buttons.items():
            button.blockSignals(True)
            button.setChecked(display_name == method.display_name)
            button.setStyleSheet(builder._merge_method_button_style(display_name == method.display_name))
            button.blockSignals(False)
        builder._populate_merge_parameter_panel(mode, merge_widget, preserved_state)

    def _on_method_changed(_text):
        _sync_method()
        builder._refresh_sequential_ui(mode)

    _sync_method(preserved)
    yield
    method_combo.currentTextChanged.connect(_on_method_changed)
    yield
    return frame, merge_widget
