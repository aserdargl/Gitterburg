from __future__ import annotations

from PySide6.QtCore import QEvent, QLocale, QObject, Qt
from PySide6.QtGui import QDoubleValidator, QIntValidator
from PySide6.QtWidgets import QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QTabWidget, QVBoxLayout, QWidget
from ui_components.custom_widgets import _EditableLabel

from constants import C_BTN_BEIGE, C_BTN_BLUE, C_BTN_GREEN, C_BTN_RED
from localization import PAGE_TITLES, UI_LABELS
from services.merge_methods import get_merge_method, merge_method_by_display_name, merge_method_options

# Default body dimensions (outer → inner), in mm.
# Sandwich/layered structure: Body 1 = outermost boundary, Body N = innermost core.
# Each layer fills the zone between its own boundary and the next inner boundary.
# Tuple: (name, shape, x_start, x_end, y_start, y_end, z_start, z_end)
_DEFAULT_BODY_SIZES = [
    ("Outer",   "Cuboid",  "0", "100",  "0", "100",  "0",  "80"),
    ("Shell 2", "Cuboid",  "0",  "65",  "0",  "65",  "0",  "52"),
    ("Shell 3", "Cuboid",  "0",  "40",  "0",  "40",  "0",  "32"),
    ("Shell 4", "Cuboid",  "0",  "25",  "0",  "25",  "0",  "20"),
    ("Shell 5", "Cuboid",  "0",  "16",  "0",  "16",  "0",  "13"),
    ("Shell 6", "Cuboid",  "0",  "10",  "0",  "10",  "0",   "8"),
    ("Shell 7", "Cuboid",  "0",   "6",  "0",   "6",  "0",   "5"),
    ("Core",    "Cuboid",  "0",  "10",  "0",  "10",  "0",   "5"),
]

# Combo widths tuned for content (not the generic 128 px)
_W_FAMILY    = 90
_W_STRUCTURE = 110
_W_SHAPE     = 90
_W_DIM       = 46     # W.X / W.Y / H.Z edit boxes
_W_NAME      = 78
_W_DENS      = 50
_W_CELL      = 44
_W_MERGE     = 90


def _capture_multibody_state(builder) -> list[dict]:
    bodies = []
    for widget in getattr(builder.app, "multibody_body_widgets", []):
        merge_params: dict = {}
        for key, ctrl in (widget.get("merge_params") or {}).items():
            if isinstance(ctrl, QComboBox):
                merge_params[key] = ctrl.currentText()
            elif isinstance(ctrl, QCheckBox):
                merge_params[key] = ctrl.isChecked()
            elif isinstance(ctrl, QLineEdit):
                try:
                    merge_params[key] = float(ctrl.text())
                except ValueError:
                    merge_params[key] = ctrl.text()
        bodies.append({
            "name":         widget["name"].text().strip(),
            "shape":        widget["shape"].currentText(),
            "family":       widget["family"].currentData() or widget["family"].currentText(),
            "structure":    widget["structure"].currentText(),
            "density":      widget["density"].text().strip(),
            "cell":         widget["cell"].text().strip(),
            "x_start":      widget["x_start"].text().strip(),
            "x_end":        widget["x_end"].text().strip(),
            "y_start":      widget["y_start"].text().strip(),
            "y_end":        widget["y_end"].text().strip(),
            "z_start":      widget["z_start"].text().strip(),
            "z_end":        widget["z_end"].text().strip(),
            "merge":        widget["merge"].currentData() or widget["merge"].currentText(),
            "merge_params": merge_params,
            "upload_label": widget["upload_label"].text(),
        })
    return bodies


def _make_multibody_card(builder, index: int, total_count: int, preserved: dict | None):
    frame = QFrame()
    frame.setStyleSheet("QFrame { background: #FCFBF5; border: 1px solid #D6D0C0; border-radius: 6px; }")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(8, 6, 8, 6)
    layout.setSpacing(4)

    defaults = _DEFAULT_BODY_SIZES[min(index, len(_DEFAULT_BODY_SIZES) - 1)]
    default_name, default_shape, default_xs, default_xe, default_ys, default_ye, default_zs, default_ze = defaults
    default_family = "tpms"
    default_structure = builder._fusion_items_for_family(default_family)[0]

    if total_count == 1:
        _auto_label = "Layer 1  ·  Core"
    elif index == 0:
        _auto_label = "Layer 1  ·  Outer Shell"
    elif index == total_count - 1:
        _auto_label = f"Layer {total_count}  ·  Core (Innermost)"
    else:
        _auto_label = f"Layer {index + 1}"

    # Title is a double-click-to-rename label
    _title_text = (preserved or {}).get("name") or _auto_label
    px = builder._input_text_font_px()
    title_edit = _EditableLabel(_title_text)
    layout.addWidget(title_edit)

    def _lbl(text: str, width: int | None = None) -> QLabel:
        label = QLabel(text)
        label.setStyleSheet(
            f"font-size: {px}px; font-weight: 600; "
            "color: #5A5240; border: none; background: transparent;"
        )
        if width is not None:
            label.setFixedWidth(width)
        return label

    _W_COORD = 40

    def _dim_edit(key: str, default: str) -> QLineEdit:
        val = (preserved or {}).get(key) or default
        w = QLineEdit(val)
        w.setFixedWidth(_W_COORD)
        w.setAlignment(Qt.AlignLeft)
        w.setStyleSheet(
            "background: white !important; background-color: white !important; color: #18160F;"
        )
        v = QDoubleValidator(-99999.9, 99999.9, 1)
        v.setLocale(QLocale(QLocale.C))
        w.setValidator(v)
        return w

    # --- Widgets ---
    family_value = str((preserved or {}).get("family") or default_family)
    family_combo = builder._make_combo(["TPMS", "Lattice", "Auxetic", "Porous"])
    family_combo.setFixedWidth(_W_FAMILY)
    family_combo.setMinimumWidth(_W_FAMILY)
    family_combo.setMaximumWidth(_W_FAMILY)
    family_combo.setCurrentText(builder._family_label_from_key(family_value))

    structure_combo = builder._make_combo(builder._fusion_items_for_family(family_value))
    structure_combo.setFixedWidth(_W_STRUCTURE)
    structure_combo.setMinimumWidth(_W_STRUCTURE)
    structure_combo.setMaximumWidth(_W_STRUCTURE)
    structure_combo.setCurrentText((preserved or {}).get("structure") or default_structure)

    density_edit = QLineEdit((preserved or {}).get("density") or "30")
    density_edit.setFixedWidth(_W_DENS)
    density_edit.setAlignment(Qt.AlignLeft)
    density_edit.setStyleSheet(
        "background: white !important; background-color: white !important; color: #18160F;"
    )
    dv = QDoubleValidator(1.0, 99.0, 1)
    dv.setLocale(QLocale(QLocale.C))
    density_edit.setValidator(dv)

    cell_edit = QLineEdit((preserved or {}).get("cell") or "2.0")
    cell_edit.setFixedWidth(_W_CELL)
    cell_edit.setAlignment(Qt.AlignLeft)
    cell_edit.setStyleSheet(
        "background: white !important; background-color: white !important; color: #18160F;"
    )
    cv = QDoubleValidator(0.1, 9999.9, 2)
    cv.setLocale(QLocale(QLocale.C))
    cell_edit.setValidator(cv)

    shape_combo = builder._make_combo(["Cuboid", "Cylinder", "Sphere", "Imported"])
    shape_combo.setFixedWidth(_W_SHAPE)
    shape_combo.setMinimumWidth(_W_SHAPE)
    shape_combo.setMaximumWidth(_W_SHAPE)
    shape_combo.setCurrentText((preserved or {}).get("shape") or default_shape)

    xs_edit = _dim_edit("x_start", default_xs)
    xe_edit = _dim_edit("x_end",   default_xe)
    ys_edit = _dim_edit("y_start", default_ys)
    ye_edit = _dim_edit("y_end",   default_ye)
    zs_edit = _dim_edit("z_start", default_zs)
    ze_edit = _dim_edit("z_end",   default_ze)

    merge_combo = builder._make_combo([])
    merge_combo.setFixedWidth(_W_MERGE)
    merge_combo.setMinimumWidth(_W_MERGE)
    merge_combo.setMaximumWidth(_W_MERGE)
    for display_name in merge_method_options():
        merge_combo.addItem(builder._merge_method_short_label(display_name), display_name)
    selected_merge = str((preserved or {}).get("merge") or merge_method_options()[0])
    merge_idx = merge_combo.findData(selected_merge)
    merge_combo.setCurrentIndex(merge_idx if merge_idx >= 0 else 0)

    upload_btn = QPushButton("Upload")
    upload_btn.setFixedSize(56, 24)
    _upload_base = builder._action_button_style(C_BTN_BLUE)
    upload_btn.setStyleSheet(_upload_base.replace(
        "border-radius: 7px; }",
        "border-radius: 7px; padding: 0px; }",
    ))
    upload_label = QLabel((preserved or {}).get("upload_label") or "No file")
    upload_label.setStyleSheet(
        f"font-size: {px}px; "
        "color: #5A5240; border: none; background: transparent;"
    )
    upload_label.setWordWrap(True)

    # --- Grid layout (Name column removed — title_edit is the name) ---
    grid = QGridLayout()
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(4)
    grid.setVerticalSpacing(3)

    # Row 0: column headers
    grid.addWidget(_lbl("Family",    _W_FAMILY),    0, 0)
    grid.addWidget(_lbl("Structure", _W_STRUCTURE), 0, 1)
    grid.addWidget(_lbl("Dens%",     _W_DENS),      0, 2)
    grid.addWidget(_lbl("Cell",      _W_CELL),      0, 3)

    # Row 1: top-row widgets
    grid.addWidget(family_combo,    1, 0)
    grid.addWidget(structure_combo, 1, 1)
    grid.addWidget(density_edit,    1, 2)
    grid.addWidget(cell_edit,       1, 3)

    # Coordinate box: 2-column (Start | End) × 3-row (X / Y / Z)
    _coord_box = QWidget()
    _coord_grid = QGridLayout(_coord_box)
    _coord_grid.setContentsMargins(0, 0, 0, 0)
    _coord_grid.setHorizontalSpacing(4)
    _coord_grid.setVerticalSpacing(2)
    _coord_grid.addWidget(_lbl(""),       0, 0)
    _coord_grid.addWidget(_lbl("Start"),  0, 1)
    _coord_grid.addWidget(_lbl("End"),    0, 2)
    _coord_grid.addWidget(_lbl("X"),      1, 0)
    _coord_grid.addWidget(xs_edit,        1, 1)
    _coord_grid.addWidget(xe_edit,        1, 2)
    _coord_grid.addWidget(_lbl("Y"),      2, 0)
    _coord_grid.addWidget(ys_edit,        2, 1)
    _coord_grid.addWidget(ye_edit,        2, 2)
    _coord_grid.addWidget(_lbl("Z"),      3, 0)
    _coord_grid.addWidget(zs_edit,        3, 1)
    _coord_grid.addWidget(ze_edit,        3, 2)

    # Shape + coord box side by side
    _shape_coord_row = QHBoxLayout()
    _shape_coord_row.setContentsMargins(0, 2, 0, 0)
    _shape_coord_row.setSpacing(10)
    _shape_col = QWidget()
    _shape_col_l = QVBoxLayout(_shape_col)
    _shape_col_l.setContentsMargins(0, 0, 0, 0)
    _shape_col_l.setSpacing(2)
    _shape_col_l.addWidget(_lbl("Shape"))
    _shape_col_l.addWidget(shape_combo)
    _shape_col_l.addStretch()
    _shape_coord_row.addWidget(_shape_col)
    _shape_coord_row.addWidget(_coord_box)
    _shape_coord_row.addStretch()

    # Merge Settings toggle button
    _merge_settings_btn = QPushButton("▸ Merge Settings")
    _merge_settings_btn.setFlat(True)
    _merge_settings_btn.setStyleSheet(
        f"font-size: {px}px; font-weight: 600; color: #43566A; "
        "border: none; background: transparent; text-align: left; padding: 0;"
    )
    _merge_settings_btn.setCursor(Qt.PointingHandCursor)

    # Merge + Upload row
    upload_row = QHBoxLayout()
    upload_row.setContentsMargins(0, 2, 0, 0)
    upload_row.setSpacing(4)
    upload_row.addWidget(_merge_settings_btn)
    upload_row.addWidget(merge_combo)
    upload_row.addStretch()
    upload_row.addWidget(upload_btn)
    upload_row.addWidget(upload_label)

    # --- Merge Settings collapsible panel ---
    _merge_panel = QFrame()
    _merge_panel.setStyleSheet(
        "QFrame { background: #F0EDE3; border: 1px solid #C8C0A8; border-radius: 4px; }"
    )
    _merge_panel_layout = QVBoxLayout(_merge_panel)
    _merge_panel_layout.setContentsMargins(6, 4, 6, 4)
    _merge_panel_layout.setSpacing(3)
    _merge_panel.setVisible(False)
    _merge_param_inputs: dict = {}

    def _build_merge_panel(method_display_name: str):
        while _merge_panel_layout.count():
            item = _merge_panel_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        _merge_param_inputs.clear()
        try:
            method = merge_method_by_display_name(method_display_name)
        except Exception:
            return
        params = method.parameter_definitions()
        if not params:
            lbl = QLabel("No configurable parameters.")
            lbl.setStyleSheet(f"font-size: {px}px; color: #5A5240;")
            _merge_panel_layout.addWidget(lbl)
            return
        for param in params:
            row_w = QWidget()
            row_l = QHBoxLayout(row_w)
            row_l.setContentsMargins(0, 0, 0, 0)
            row_l.setSpacing(4)
            lbl = QLabel(param.label)
            lbl.setStyleSheet(f"font-size: {px}px; color: #352E18;")
            lbl.setMinimumWidth(130)
            if param.kind == "choice":
                w = QComboBox()
                w.addItems(list(param.options))
                w.setCurrentText(str(param.default))
                w.setFixedWidth(100)
                _merge_param_inputs[param.key] = w
            elif param.kind == "bool":
                w = QCheckBox()
                w.setChecked(bool(param.default))
                _merge_param_inputs[param.key] = w
            else:
                w = QLineEdit(str(param.default))
                w.setFixedWidth(60)
                dv = QDoubleValidator()
                if param.minimum is not None:
                    dv.setBottom(param.minimum)
                if param.maximum is not None:
                    dv.setTop(param.maximum)
                dv.setLocale(QLocale(QLocale.C))
                w.setValidator(dv)
                w.setStyleSheet(
                    "background: white !important; background-color: white !important; color: #18160F;"
                )
                _merge_param_inputs[param.key] = w
            row_l.addWidget(lbl)
            row_l.addWidget(w)
            if param.unit:
                unit_lbl = QLabel(param.unit)
                unit_lbl.setStyleSheet(f"font-size: {px}px; color: #5A5240;")
                row_l.addWidget(unit_lbl)
            row_l.addStretch()
            _merge_panel_layout.addWidget(row_w)

    _build_merge_panel(merge_combo.currentData() or merge_combo.currentText())

    def _on_merge_settings_toggle():
        visible = not _merge_panel.isVisible()
        _merge_panel.setVisible(visible)
        _merge_settings_btn.setText("▾ Merge Settings" if visible else "▸ Merge Settings")
        if visible:
            current_method = merge_combo.currentData() or merge_combo.currentText()
            _build_merge_panel(current_method)

    def _on_merge_method_changed(_text):
        current_method = merge_combo.currentData() or merge_combo.currentText()
        _build_merge_panel(current_method)
        if not _merge_panel.isVisible():
            _merge_panel.setVisible(True)
            _merge_settings_btn.setText("▾ Merge Settings")

    _merge_settings_btn.clicked.connect(_on_merge_settings_toggle)
    merge_combo.currentTextChanged.connect(_on_merge_method_changed)

    layout.addLayout(grid)
    layout.addLayout(_shape_coord_row)
    layout.addLayout(upload_row)
    layout.addWidget(_merge_panel)

    # --- Signal connections ---
    def _on_family_changed(text: str):
        family_key = builder._family_key_from_text(text)
        current = structure_combo.currentText()
        builder._replace_combo_items(structure_combo, builder._fusion_items_for_family(family_key))
        idx = structure_combo.findText(current)
        structure_combo.setCurrentIndex(idx if idx >= 0 else 0)

    family_combo.currentTextChanged.connect(_on_family_changed)
    upload_btn.clicked.connect(lambda: builder.app.upload_multibody_geometry(index))

    widget_info = {
        "frame":            frame,
        "name":             title_edit,
        "family":           family_combo,
        "structure":        structure_combo,
        "density":          density_edit,
        "cell":             cell_edit,
        "shape":            shape_combo,
        "x_start":          xs_edit,
        "x_end":            xe_edit,
        "y_start":          ys_edit,
        "y_end":            ye_edit,
        "z_start":          zs_edit,
        "z_end":            ze_edit,
        "merge":            merge_combo,
        "merge_params":     _merge_param_inputs,
        "upload_label":     upload_label,
    }
    return frame, widget_info


def _rebuild_multibody_cards(builder, count: int):
    preserved = _capture_multibody_state(builder)
    layout = getattr(builder.app, "multibody_cards_layout", None)
    if layout is None:
        return
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().deleteLater()
    widgets = []
    count = max(1, int(count))
    for index in range(count):
        if index > 0:
            separator = QFrame()
            separator.setFrameShape(QFrame.Shape.HLine)
            separator.setFixedHeight(1)
            separator.setStyleSheet("QFrame { background: #CFC7B4; border: none; margin: 4px 0px; }")
            layout.addWidget(separator)
        card, info = _make_multibody_card(
            builder, index, count,
            preserved[index] if index < len(preserved) else None,
        )
        widgets.append(info)
        layout.addWidget(card)
    builder.app.multibody_body_widgets = widgets


def _make_advanced_material_card(
    builder,
    card_label: str,
    family_default: str = "tpms",
    structure_default: str | None = None,
    density_default: str = "30",
    cell_default: str = "2.0",
) -> tuple[QFrame, dict]:
    """Compact material picker card for the Advanced (void-fill) tab."""
    frame = QFrame()
    frame.setStyleSheet("QFrame { background: #FCFBF5; border: 1px solid #D6D0C0; border-radius: 6px; }")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(8, 6, 8, 6)
    layout.setSpacing(4)

    title = QLabel(card_label)
    title.setStyleSheet("font-weight: 700; color: #352E18; border: none; background: transparent;")
    layout.addWidget(title)

    def _lbl(text: str, width: int | None = None) -> QLabel:
        label = QLabel(text)
        label.setStyleSheet(
            f"font-size: {builder._input_text_font_px()}px; font-weight: 600; "
            "color: #5A5240; border: none; background: transparent;"
        )
        if width is not None:
            label.setFixedWidth(width)
        return label

    family_combo = builder._make_combo(["TPMS", "Lattice", "Auxetic", "Porous"])
    family_combo.setFixedWidth(_W_FAMILY)
    family_combo.setMinimumWidth(_W_FAMILY)
    family_combo.setMaximumWidth(_W_FAMILY)
    family_combo.setCurrentText(builder._family_label_from_key(family_default))

    items = builder._fusion_items_for_family(family_default)
    structure_combo = builder._make_combo(items)
    structure_combo.setFixedWidth(_W_STRUCTURE)
    structure_combo.setMinimumWidth(_W_STRUCTURE)
    structure_combo.setMaximumWidth(_W_STRUCTURE)
    if structure_default and structure_combo.findText(structure_default) >= 0:
        structure_combo.setCurrentText(structure_default)

    density_edit = QLineEdit(density_default)
    density_edit.setFixedWidth(_W_DENS)
    density_edit.setAlignment(Qt.AlignLeft)
    density_edit.setStyleSheet(
        "background: white !important; background-color: white !important; color: #18160F;"
    )
    dv = QDoubleValidator(1.0, 99.0, 1)
    dv.setLocale(QLocale(QLocale.C))
    density_edit.setValidator(dv)

    cell_edit = QLineEdit(cell_default)
    cell_edit.setFixedWidth(_W_CELL)
    cell_edit.setAlignment(Qt.AlignLeft)
    cell_edit.setStyleSheet(
        "background: white !important; background-color: white !important; color: #18160F;"
    )
    cv = QDoubleValidator(0.1, 9999.9, 2)
    cv.setLocale(QLocale(QLocale.C))
    cell_edit.setValidator(cv)

    grid = QGridLayout()
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(4)
    grid.setVerticalSpacing(3)

    grid.addWidget(_lbl("Family",    _W_FAMILY),    0, 0)
    grid.addWidget(_lbl("Structure", _W_STRUCTURE), 0, 1)
    grid.addWidget(_lbl("Dens%",     _W_DENS),      0, 2)
    grid.addWidget(_lbl("Cell",      _W_CELL),      0, 3)

    grid.addWidget(family_combo,    1, 0)
    grid.addWidget(structure_combo, 1, 1)
    grid.addWidget(density_edit,    1, 2)
    grid.addWidget(cell_edit,       1, 3)

    layout.addLayout(grid)

    def _on_family_changed(text: str):
        family_key = builder._family_key_from_text(text)
        current = structure_combo.currentText()
        builder._replace_combo_items(structure_combo, builder._fusion_items_for_family(family_key))
        idx = structure_combo.findText(current)
        structure_combo.setCurrentIndex(idx if idx >= 0 else 0)

    family_combo.currentTextChanged.connect(_on_family_changed)

    widget_info = {
        "family":    family_combo,
        "structure": structure_combo,
        "density":   density_edit,
        "cell":      cell_edit,
    }
    return frame, widget_info


def _capture_advanced_state(builder) -> dict:
    adv = getattr(builder.app, "multibody_adv_widgets", None)
    if adv is None:
        return {}
    def _t(key, sub, default):
        ctrl = adv.get(sub)
        if ctrl is None:
            return default
        if hasattr(ctrl, "currentText"):
            return ctrl.currentText()
        try:
            return float(ctrl.text() or str(default))
        except ValueError:
            return default

    def _fkey(combo_key):
        ctrl = adv.get(combo_key)
        if ctrl is None:
            return "tpms"
        return builder._family_key_from_text(ctrl.currentText())

    def _fval(edit_key, default):
        ctrl = adv.get(edit_key)
        if ctrl is None:
            return default
        try:
            return float(ctrl.text() or str(default))
        except ValueError:
            return default

    return {
        "mat1": {
            "family":    _fkey("family1"),
            "tpms":      adv["structure1"].currentText() if "structure1" in adv else "Gyroid",
            "density":   _fval("density1", 30.0),
            "cell":      _fval("cell1", 2.0),
        },
        "mat2": {
            "family":    _fkey("family2"),
            "tpms":      adv["structure2"].currentText() if "structure2" in adv else "Gyroid",
            "density":   _fval("density2", 30.0),
            "cell":      _fval("cell2", 2.0),
        },
    }


def create_multibody_page(builder, mode: str):
    if mode in {"Standard", "Multibody"}:
        return _create_multibody_standard_page_v2(builder, mode)
    if mode == "Advanced":
        return _create_multibody_advanced_page(builder, mode)
    if mode == "Hybrid":
        return _create_multibody_hybrid_page(builder, mode)
    return _create_multibody_combined_page(builder, mode)


def _create_multibody_standard_page_v2(builder, mode: str):
    scroll, _, layout = builder._make_scroll_page()
    px = builder._input_text_font_px()

    title = QLabel(builder.app.mode_titles.get(mode, mode))
    title.setProperty("role", "heading")
    subtitle = QLabel("Enter one overall size, choose how many nested layers to create, then configure each layer.")
    subtitle.setProperty("role", "subtle")
    layout.addWidget(title)
    layout.addWidget(subtitle)

    mesh_hidden = QLineEdit("28")
    mesh_hidden.setVisible(False)
    builder.app.inputs[f"{mode}_mesh"] = mesh_hidden

    builder.app.multibody_imported_geometries = {}
    body_widgets_list: list[dict] = []
    builder.app.multibody_body_widgets = body_widgets_list
    builder.app.multibody_mode = "nested_auto"

    outer_shell_chk = QCheckBox("Outer Shell")
    outer_shell_chk.setChecked(True)
    outer_shell_chk.setVisible(False)
    builder.app.multibody_outer_shell_chk = outer_shell_chk

    def _input_style() -> str:
        return (
            "QLineEdit { background: white; background-color: white; color: #18160F; "
            "border: 1px solid #D0C8B0; border-radius: 4px; padding: 3px 6px; }"
        )

    def _numeric_edit(value: str, min_value: float, max_value: float, decimals: int, width: int = 92) -> QLineEdit:
        edit = QLineEdit(value)
        validator = QDoubleValidator(min_value, max_value, decimals)
        validator.setLocale(QLocale(QLocale.C))
        edit.setValidator(validator)
        edit.setAlignment(Qt.AlignLeft)
        edit.setFixedWidth(width)
        edit.setStyleSheet(_input_style())
        return edit

    def _hidden_line(value: str) -> QLineEdit:
        edit = QLineEdit(value)
        edit.setVisible(False)
        return edit

    def _label(text: str, bold: bool = False, centered: bool = False) -> QLabel:
        label = QLabel(text)
        label.setStyleSheet(
            f"font-size: {px}px; color: {'#43566A' if bold else '#5A5240'}; "
            f"font-weight: {'700' if bold else '500'}; border: none; background: transparent;"
        )
        if centered:
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        return label

    def _capture_state() -> list[dict]:
        return [
            {
                "name": widget["name"].text().strip(),
                "family": widget["family"].currentData() or widget["family"].currentText(),
                "structure": widget["structure"].currentText(),
                "density": widget["density"].text().strip(),
                "cell": widget["cell"].text().strip(),
            }
            for widget in body_widgets_list
        ]

    def _make_shape_card(index: int, total_count: int, preserved: dict | None = None) -> tuple[QFrame, dict]:
        saved = preserved or {}
        if total_count <= 1:
            auto_name = "Layer 1  ·  Core"
        elif index == 0:
            auto_name = "Layer 1  ·  Outer Shell"
        elif index == total_count - 1:
            auto_name = f"Layer {total_count}  ·  Core"
        else:
            auto_name = f"Layer {index + 1}"
        family_key = str(saved.get("family") or "tpms")

        frame = QFrame()
        frame.setStyleSheet(
            "QFrame { background: #FCFBF5; border: 1px solid #D6D0C0; border-radius: 8px; }"
        )
        card_layout = QVBoxLayout(frame)
        card_layout.setContentsMargins(12, 10, 12, 10)
        card_layout.setSpacing(8)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(8)
        name_edit = _EditableLabel(saved.get("name") or auto_name)
        badge = QLabel(f"Layer {index + 1}")
        badge.setStyleSheet(
            f"font-size: {px}px; color: #43566A; font-weight: 700; "
            "background: #EEF3F7; border: 1px solid #D6E0E7; border-radius: 10px; padding: 2px 8px;"
        )
        header.addWidget(name_edit, 1)
        header.addWidget(badge)
        card_layout.addLayout(header)

        info_label = QLabel("This layer is generated automatically as part of a concentric cuboid stack.")
        info_label.setWordWrap(True)
        info_label.setStyleSheet(f"font-size: {px}px; color: #6B6457;")
        card_layout.addWidget(info_label)

        family_combo = builder._make_combo(["TPMS", "Lattice", "Auxetic", "Porous"])
        family_combo.setFixedWidth(128)
        family_combo.setCurrentText(builder._family_label_from_key(family_key))
        structure_combo = builder._make_combo(builder._fusion_items_for_family(family_key))
        structure_combo.setMinimumWidth(180)
        structure_combo.setMaximumWidth(180)
        selected_structure = str(saved.get("structure") or "")
        if structure_combo.findText(selected_structure) >= 0:
            structure_combo.setCurrentText(selected_structure)

        def _on_family_changed(text: str) -> None:
            current = structure_combo.currentText()
            target_family = builder._family_key_from_text(text)
            builder._replace_combo_items(structure_combo, builder._fusion_items_for_family(target_family))
            idx = structure_combo.findText(current)
            structure_combo.setCurrentIndex(idx if idx >= 0 else 0)

        family_combo.currentTextChanged.connect(_on_family_changed)

        density_edit = _numeric_edit(str(saved.get("density") or "30"), 1.0, 99.0, 1)
        cell_edit = _numeric_edit(str(saved.get("cell") or "2.0"), 0.1, 99999.9, 3)

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(6)
        grid.addWidget(_label("Family", bold=True), 0, 0)
        grid.addWidget(family_combo, 0, 1)
        grid.addWidget(_label("Structure", bold=True), 0, 2)
        grid.addWidget(structure_combo, 0, 3)
        grid.addWidget(_label("Density", bold=True), 1, 0)
        grid.addWidget(density_edit, 1, 1)
        grid.addWidget(_label("%"), 1, 2)
        grid.addWidget(_label("Cell Size", bold=True), 1, 3)
        grid.addWidget(cell_edit, 1, 4)
        grid.addWidget(_label("mm"), 1, 5)
        grid.setColumnStretch(6, 1)
        card_layout.addLayout(grid)

        shape_hidden = _hidden_line("Cuboid")
        merge_hidden = _hidden_line(merge_method_options()[0] if merge_method_options() else "")
        upload_label = QLabel("")
        upload_label.setVisible(False)

        widget_info = {
            "frame": frame,
            "name": name_edit,
            "shape": shape_hidden,
            "family": family_combo,
            "structure": structure_combo,
            "density": density_edit,
            "cell": cell_edit,
            "merge": merge_hidden,
            "merge_params": {},
            "upload_label": upload_label,
        }
        return frame, widget_info

    authoring_group = builder._make_group("Nested Layout")
    authoring_layout = authoring_group.layout()

    count_row = QHBoxLayout()
    count_row.setContentsMargins(0, 0, 0, 0)
    count_row.setSpacing(8)
    size_input = _numeric_edit("100", 1.0, 99999.9, 3)
    count_input = QLineEdit("3")
    count_input.setFixedWidth(76)
    count_input.setStyleSheet(_input_style())
    count_validator = QIntValidator(1, 24)
    count_validator.setLocale(QLocale(QLocale.C))
    count_input.setValidator(count_validator)
    apply_btn = QPushButton("Apply")
    apply_btn.setFixedHeight(30)
    apply_btn.setStyleSheet(builder._action_button_style(C_BTN_BLUE))
    count_row.addWidget(_label("Overall Size", bold=True))
    count_row.addWidget(size_input)
    count_row.addWidget(_label("mm"))
    count_row.addSpacing(12)
    count_row.addWidget(_label("Layer Count", bold=True))
    count_row.addWidget(count_input)
    count_row.addWidget(apply_btn)
    count_row.addStretch()
    authoring_layout.addLayout(count_row)

    helper_label = QLabel(
        "The app creates equal concentric shells automatically. You only control the outer size and each layer's lattice settings."
    )
    helper_label.setWordWrap(True)
    helper_label.setStyleSheet(f"font-size: {px}px; color: #5A5240;")
    authoring_layout.addWidget(helper_label)

    cards_container = QWidget()
    cards_layout = QVBoxLayout(cards_container)
    cards_layout.setContentsMargins(0, 0, 0, 0)
    cards_layout.setSpacing(8)
    authoring_layout.addWidget(cards_container)
    builder.app.multibody_cards_layout = cards_layout
    builder.app.multibody_count_input = count_input
    builder.app.multibody_size_input = size_input

    def _rebuild_cards(count: int) -> None:
        preserved = _capture_state()
        while cards_layout.count():
            item = cards_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        body_widgets_list.clear()
        total_count = max(1, int(count))
        for index in range(total_count):
            if index > 0:
                separator = QFrame()
                separator.setFrameShape(QFrame.Shape.HLine)
                separator.setFixedHeight(1)
                separator.setStyleSheet("QFrame { background: #CFC7B4; border: none; margin: 4px 0px; }")
                cards_layout.addWidget(separator)
            card, widget_info = _make_shape_card(
                index,
                total_count,
                preserved[index] if index < len(preserved) else None,
            )
            body_widgets_list.append(widget_info)
            cards_layout.addWidget(card)

    apply_btn.clicked.connect(lambda: _rebuild_cards(int(count_input.text() or "1")))
    _rebuild_cards(3)

    layout.addWidget(authoring_group)
    sandwich_group = builder._make_group("Sandwich")
    sandwich_group.layout().addWidget(builder._create_sandwich_row(mode, default_thickness=4.0))
    layout.addWidget(sandwich_group)

    actions = builder._make_group(PAGE_TITLES["EN"]["actions"])
    ag = QGridLayout()
    ag.setHorizontalSpacing(6)
    ag.setVerticalSpacing(6)
    actions.layout().addLayout(ag)
    generate_btn = builder._make_action_button(UI_LABELS["EN"]["generate"], C_BTN_GREEN)
    preview_btn = builder._make_action_button(UI_LABELS["EN"]["preview"], C_BTN_BLUE)
    save_btn = builder._make_action_button(UI_LABELS["EN"]["save_stl"], C_BTN_BEIGE)
    stop_btn = builder._make_action_button(UI_LABELS["EN"]["reset_view"], C_BTN_RED)
    generate_btn.clicked.connect(lambda: builder.app.run_generator(mode))
    preview_btn.clicked.connect(lambda: builder.app.run_generator(mode, preview=True))
    save_btn.clicked.connect(builder.app.save_current_stl)
    stop_btn.clicked.connect(builder.app.clear_current_model)
    ag.addWidget(generate_btn, 0, 0)
    ag.addWidget(preview_btn, 0, 1)
    ag.addWidget(save_btn, 0, 2)
    ag.addWidget(stop_btn, 0, 3)
    layout.addWidget(actions)

    builder.app.page_meta[mode] = {
        "title": title,
        "subtitle": subtitle,
        "section_titles": {"architecture": authoring_group, "sandwich": sandwich_group, "actions": actions},
        "groups": [authoring_group, sandwich_group, actions],
    }
    layout.addStretch()
    return scroll


def _create_multibody_standard_page(builder, mode: str):
    """Compact table-based multibody Standard page."""
    scroll, _, layout = builder._make_scroll_page()
    px = builder._input_text_font_px()

    title = QLabel(builder.app.mode_titles.get(mode, mode))
    title.setProperty("role", "heading")
    subtitle = QLabel(builder._subtitle_for_mode(mode))
    subtitle.setProperty("role", "subtle")
    layout.addWidget(title)
    layout.addWidget(subtitle)

    _std_mesh_hidden = QLineEdit("28")
    _std_mesh_hidden.setVisible(False)
    builder.app.inputs["Standard_mesh"] = _std_mesh_hidden

    # ── column widths ──────────────────────────────────────────────────────
    _WX  = 18   # × button
    _WN  = 115  # name
    _WSH = 68   # shape
    _WF  = 60   # family
    _WST = 88   # structure
    _WD  = 32   # density
    _WC  = 36   # cell
    _WCO = 38   # coordinate
    _WM  = 80   # merge

    def _hdr(text, w):
        lb = QLabel(text)
        lb.setFixedWidth(w)
        lb.setStyleSheet(
            f"font-size: {px}px; font-weight: 600; color: #5A5240; "
            "border: none; background: transparent;"
        )
        return lb

    shapes_group = builder._make_group("Shapes")
    sg = shapes_group.layout()

    # ── two-row header (axis grouping + column names) ──────────────────────
    hdr1 = QWidget()
    h1l  = QHBoxLayout(hdr1)
    h1l.setContentsMargins(2, 0, 2, 0)
    h1l.setSpacing(4)
    _gap = QWidget(); _gap.setFixedWidth(_WX + _WN + _WSH + _WF + _WST + _WD + _WC + 4 * 6)
    h1l.addWidget(_gap)
    for axis, span in (("X", _WCO * 2 + 4), ("Y", _WCO * 2 + 4), ("Z", _WCO * 2 + 4)):
        al = QLabel(axis)
        al.setFixedWidth(span)
        al.setAlignment(Qt.AlignmentFlag.AlignCenter)
        al.setStyleSheet(
            f"font-size: {px}px; font-weight: 700; color: #2B3A55; "
            "border: none; background: transparent;"
        )
        h1l.addWidget(al)
    h1l.addStretch()
    sg.addWidget(hdr1)

    hdr2 = QWidget()
    h2l  = QHBoxLayout(hdr2)
    h2l.setContentsMargins(2, 0, 2, 0)
    h2l.setSpacing(4)
    _ph = QWidget(); _ph.setFixedWidth(_WX)
    h2l.addWidget(_ph)
    for text, w in [("Name", _WN), ("Shape", _WSH), ("Family", _WF),
                    ("Structure", _WST), ("Dens%", _WD), ("Cell", _WC),
                    ("Start", _WCO), ("End", _WCO),
                    ("Start", _WCO), ("End", _WCO),
                    ("Start", _WCO), ("End", _WCO),
                    ("Merge", _WM)]:
        h2l.addWidget(_hdr(text, w))
    h2l.addStretch()
    sg.addWidget(hdr2)

    # ── rows container ─────────────────────────────────────────────────────
    rows_w = QWidget()
    rows_l = QVBoxLayout(rows_w)
    rows_l.setContentsMargins(0, 2, 0, 2)
    rows_l.setSpacing(2)
    sg.addWidget(rows_w)

    body_widgets_list: list[dict] = []
    builder.app.multibody_body_widgets  = body_widgets_list
    builder.app.multibody_cards_layout  = rows_l  # compat

    def _edit_style():
        return "QLineEdit { background: white; background-color: white; color: #18160F; border: 1px solid #D0C8B0; border-radius: 2px; padding: 0 2px; }"

    def _make_row(preserved: dict | None = None):
        idx      = len(body_widgets_list)
        defaults = _DEFAULT_BODY_SIZES[min(idx, len(_DEFAULT_BODY_SIZES) - 1)]
        _, d_shape, d_xs, d_xe, d_ys, d_ye, d_zs, d_ze = defaults
        auto_name = ("Layer 1  ·  Outer Shell" if idx == 0 else f"Layer {idx + 1}")
        p = preserved or {}

        separator = None
        if body_widgets_list:
            separator = QFrame()
            separator.setFrameShape(QFrame.Shape.HLine)
            separator.setFixedHeight(1)
            separator.setStyleSheet("QFrame { background: #CFC7B4; border: none; margin: 4px 0px; }")
            rows_l.addWidget(separator)

        frame = QFrame()
        frame.setStyleSheet(
            "QFrame { background: #FAFAF5; border: 1px solid #DDD8C8; border-radius: 4px; }"
        )
        fl = QHBoxLayout(frame)
        fl.setContentsMargins(2, 2, 2, 2)
        fl.setSpacing(4)

        del_btn = QPushButton("×")
        del_btn.setFixedSize(_WX, _WX)
        del_btn.setStyleSheet(
            f"QPushButton {{ color: #A0766A; border: none; background: transparent; "
            f"font-size: {px + 2}px; font-weight: 700; padding: 0; }}"
            "QPushButton:hover { color: #C0504D; }"
        )
        fl.addWidget(del_btn)

        name_edit = _EditableLabel(p.get("name") or auto_name)
        name_edit.setFixedWidth(_WN)
        fl.addWidget(name_edit)

        shape_combo = builder._make_combo(["Cuboid", "Cylinder", "Sphere", "Imported"])
        shape_combo.setFixedWidth(_WSH)
        shape_combo.setCurrentText(p.get("shape") or d_shape)
        fl.addWidget(shape_combo)

        fam_val = str(p.get("family") or "tpms")
        fam_combo = builder._make_combo(["TPMS", "Lattice", "Auxetic", "Porous"])
        fam_combo.setFixedWidth(_WF)
        fam_combo.setCurrentText(builder._family_label_from_key(fam_val))
        fl.addWidget(fam_combo)

        struct_combo = builder._make_combo(builder._fusion_items_for_family(fam_val))
        struct_combo.setFixedWidth(_WST)
        struct_combo.setCurrentText(p.get("structure") or "")
        fl.addWidget(struct_combo)

        def _num_edit(val, w, validator):
            e = QLineEdit(str(val))
            e.setFixedWidth(w)
            e.setFixedHeight(22)
            e.setValidator(validator)
            e.setStyleSheet(_edit_style())
            fl.addWidget(e)
            return e

        dv = QDoubleValidator(1.0, 99.0, 1);    dv.setLocale(QLocale(QLocale.C))
        cv = QDoubleValidator(0.1, 9999.9, 2);  cv.setLocale(QLocale(QLocale.C))
        cov = QDoubleValidator(-99999.9, 99999.9, 1); cov.setLocale(QLocale(QLocale.C))

        dens_edit = _num_edit(p.get("density") or "30",  _WD,  dv)
        cell_edit = _num_edit(p.get("cell")    or "2.0", _WC,  cv)
        xs_edit   = _num_edit(p.get("x_start") or d_xs,  _WCO, cov)
        xe_edit   = _num_edit(p.get("x_end")   or d_xe,  _WCO, cov)
        ys_edit   = _num_edit(p.get("y_start") or d_ys,  _WCO, cov)
        ye_edit   = _num_edit(p.get("y_end")   or d_ye,  _WCO, cov)
        zs_edit   = _num_edit(p.get("z_start") or d_zs,  _WCO, cov)
        ze_edit   = _num_edit(p.get("z_end")   or d_ze,  _WCO, cov)

        merge_combo = builder._make_combo([])
        merge_combo.setFixedWidth(_WM)
        for dn in merge_method_options():
            merge_combo.addItem(builder._merge_method_short_label(dn), dn)
        sel = str(p.get("merge") or merge_method_options()[0])
        mi  = merge_combo.findData(sel)
        merge_combo.setCurrentIndex(mi if mi >= 0 else 0)
        fl.addWidget(merge_combo)
        fl.addStretch()

        def _on_fam(text):
            fk  = builder._family_key_from_text(text)
            cur = struct_combo.currentText()
            builder._replace_combo_items(struct_combo, builder._fusion_items_for_family(fk))
            i = struct_combo.findText(cur)
            struct_combo.setCurrentIndex(i if i >= 0 else 0)
        fam_combo.currentTextChanged.connect(_on_fam)

        winfo = {
            "frame": frame, "separator": separator, "name": name_edit,
            "shape": shape_combo, "family": fam_combo, "structure": struct_combo,
            "density": dens_edit, "cell": cell_edit,
            "x_start": xs_edit, "x_end": xe_edit,
            "y_start": ys_edit, "y_end": ye_edit,
            "z_start": zs_edit, "z_end": ze_edit,
            "merge": merge_combo, "merge_params": {}, "upload_label": QLabel(""),
        }
        body_widgets_list.append(winfo)
        rows_l.addWidget(frame)

        def _remove():
            body_widgets_list.remove(winfo)
            if separator is not None:
                separator.deleteLater()
            frame.deleteLater()
        del_btn.clicked.connect(_remove)

    # ── bottom bar ─────────────────────────────────────────────────────────
    add_btn = QPushButton("+ Add Shape")
    add_btn.setFixedHeight(26)
    add_btn.setStyleSheet(builder._action_button_style(C_BTN_BLUE))
    add_btn.clicked.connect(lambda: _make_row())

    outer_shell_chk = QCheckBox("Outer Shell")
    outer_shell_chk.setChecked(True)
    outer_shell_chk.setStyleSheet(f"font-size: {px}px; color: #5A5240;")
    outer_shell_chk.setToolTip(
        "When unchecked, removes the solid outer skin of each body, exposing the lattice cross-section."
    )
    builder.app.multibody_outer_shell_chk = outer_shell_chk

    bot = QHBoxLayout()
    bot.setSpacing(8)
    bot.addWidget(add_btn)
    bot.addWidget(outer_shell_chk)
    bot.addStretch()
    sg.addLayout(bot)

    # seed 3 default rows
    for i in range(3):
        _make_row()

    layout.addWidget(shapes_group)
    sandwich_group = builder._make_group("Sandwich")
    sandwich_group.layout().addWidget(builder._create_sandwich_row(mode, default_thickness=4.0))
    layout.addWidget(sandwich_group)

    # ── actions ────────────────────────────────────────────────────────────
    actions = builder._make_group(PAGE_TITLES["EN"]["actions"])
    ag = QGridLayout()
    ag.setHorizontalSpacing(6); ag.setVerticalSpacing(6)
    actions.layout().addLayout(ag)
    generate_btn = builder._make_action_button(UI_LABELS["EN"]["generate"],   C_BTN_GREEN)
    preview_btn  = builder._make_action_button(UI_LABELS["EN"]["preview"],    C_BTN_BLUE)
    save_btn     = builder._make_action_button(UI_LABELS["EN"]["save_stl"],   C_BTN_BEIGE)
    stop_btn     = builder._make_action_button(UI_LABELS["EN"]["reset_view"], C_BTN_RED)
    generate_btn.clicked.connect(lambda: builder.app.run_generator(mode))
    preview_btn.clicked.connect(lambda: builder.app.run_generator(mode, preview=True))
    save_btn.clicked.connect(builder.app.save_current_stl)
    stop_btn.clicked.connect(builder.app.clear_current_model)
    ag.addWidget(generate_btn, 0, 0); ag.addWidget(preview_btn, 0, 1)
    ag.addWidget(save_btn,     0, 2); ag.addWidget(stop_btn,    0, 3)
    layout.addWidget(actions)

    builder.app.page_meta[mode] = {
        "title": title, "subtitle": subtitle,
        "section_titles": {"shapes": shapes_group, "sandwich": sandwich_group, "actions": actions},
        "groups": [shapes_group, sandwich_group, actions],
    }
    layout.addStretch()
    return scroll


def _create_multibody_advanced_page(builder, mode: str):
    """Bi-material void-fill sub-tab (Advanced)."""
    scroll, _, layout = builder._make_scroll_page()
    title = QLabel(builder.app.mode_titles.get(mode, mode))
    title.setProperty("role", "heading")
    subtitle = QLabel(builder._subtitle_for_mode(mode))
    subtitle.setProperty("role", "subtle")
    layout.addWidget(title)
    layout.addWidget(subtitle)

    adv_intro = builder._make_group("Void Fill")
    adv_intro_label = QLabel(
        "Material 1 defines the primary lattice / TPMS structure.\n"
        "Material 2 is infilled into every void (pore) left by Material 1 — "
        "creating a bi-material interpenetrating structure.\n\n"
        "Both materials share the sample dimensions set below."
    )
    adv_intro_label.setWordWrap(True)
    adv_intro_label.setStyleSheet("color: #43566A; font-size: 10px;")
    adv_intro.layout().addWidget(adv_intro_label)
    layout.addWidget(adv_intro)

    mat_group = builder._make_group("Materials")
    mat_layout = mat_group.layout()
    items = builder._fusion_items_for_family("tpms")
    gyroid = items[0] if items else "Gyroid"
    card1, mat1_widgets = _make_advanced_material_card(
        builder,
        card_label="Material 1  —  Base Structure",
        family_default="tpms",
        structure_default=gyroid,
        density_default="30",
        cell_default="2.0",
    )
    card2, mat2_widgets = _make_advanced_material_card(
        builder,
        card_label="Material 2  —  Void Infill",
        family_default="tpms",
        structure_default=gyroid,
        density_default="30",
        cell_default="3.0",
    )
    mat_layout.addWidget(card1)
    mat_layout.addWidget(card2)

    builder.app.multibody_adv_widgets = {
        "family1":    mat1_widgets["family"],
        "structure1": mat1_widgets["structure"],
        "density1":   mat1_widgets["density"],
        "cell1":      mat1_widgets["cell"],
        "family2":    mat2_widgets["family"],
        "structure2": mat2_widgets["structure"],
        "density2":   mat2_widgets["density"],
        "cell2":      mat2_widgets["cell"],
    }

    # Hidden mesh widget so the sticky Mesh Density Points control can sync
    _adv_mesh_hidden = QLineEdit("28")
    _adv_mesh_hidden.setVisible(False)
    builder.app.inputs["Advanced_mesh"] = _adv_mesh_hidden

    layout.addWidget(mat_group)
    sandwich_group = builder._make_group("Sandwich")
    sandwich_group.layout().addWidget(builder._create_sandwich_row(mode, default_thickness=2.0))
    layout.addWidget(sandwich_group)
    actions = builder._make_group(PAGE_TITLES["EN"]["actions"])
    actions_grid = QGridLayout()
    actions_grid.setHorizontalSpacing(6)
    actions_grid.setVerticalSpacing(6)
    actions.layout().addLayout(actions_grid)
    generate_btn = builder._make_action_button(UI_LABELS["EN"]["generate"],  C_BTN_GREEN)
    preview_btn  = builder._make_action_button(UI_LABELS["EN"]["preview"],   C_BTN_BLUE)
    save_btn     = builder._make_action_button(UI_LABELS["EN"]["save_stl"],  C_BTN_BEIGE)
    stop_btn     = builder._make_action_button(UI_LABELS["EN"]["reset_view"], C_BTN_RED)
    generate_btn.clicked.connect(lambda: builder.app.run_generator(mode))
    preview_btn.clicked.connect(lambda: builder.app.run_generator(mode, preview=True))
    save_btn.clicked.connect(builder.app.save_current_stl)
    stop_btn.clicked.connect(builder.app.clear_current_model)
    actions_grid.addWidget(generate_btn, 0, 0)
    actions_grid.addWidget(preview_btn,  0, 1)
    actions_grid.addWidget(save_btn,     0, 2)
    actions_grid.addWidget(stop_btn,     0, 3)
    layout.addWidget(actions)

    equation_group, equation_box = builder._create_equation_group()
    equation_box.setPlainText(
        "solid_1  = {|F₁(x)| < τ₁}   (Material 1 solid voxels)\n"
        "void_1   = sample_mask & ~solid_1\n"
        "solid_2  = {|F₂(x)| < τ₂}  restricted to void_1\n"
        "Combined mesh = extract(solid_1) ∪ extract(solid_2)"
    )
    layout.addWidget(equation_group)

    builder.app.page_meta[mode] = {
        "title": title,
        "subtitle": subtitle,
        "section_titles": {
            "preview": adv_intro,
            "sandwich": sandwich_group,
            "actions": actions,
            "equation": equation_group,
        },
        "groups": [adv_intro, mat_group, sandwich_group, actions, equation_group],
        "equation_group": equation_group,
        "equation_box": equation_box,
    }
    layout.addStretch()
    return scroll


def _create_multibody_combined_page(builder, mode: str):
    """Legacy combined page with internal Standard/Advanced QTabWidget."""
    scroll, _, layout = builder._make_scroll_page()
    title = QLabel(builder.app.mode_titles[mode])
    title.setProperty("role", "heading")
    subtitle = QLabel(builder._subtitle_for_mode(mode))
    subtitle.setProperty("role", "subtle")
    layout.addWidget(title)
    layout.addWidget(subtitle)

    tab_widget = QTabWidget()
    tab_widget.setStyleSheet(
        "QTabBar::tab { padding: 4px 14px; font-size: 10px; font-weight: 600; }"
        "QTabBar::tab:selected { color: #2B3A55; }"
    )
    builder.app.multibody_tab_widget = tab_widget

    standard_widget = QWidget()
    standard_layout = QVBoxLayout(standard_widget)
    standard_layout.setContentsMargins(0, 6, 0, 0)
    standard_layout.setSpacing(6)

    intro = builder._make_group(PAGE_TITLES["EN"]["preview"])
    intro_label = QLabel(
        "Sandwich / layered structure: define layers from outside (Layer 1) to inside (Core).\n\n"
        "Each layer fills the zone between its own boundary and the next inner boundary. "
        "Layer 1 defines the outermost shell material; the last layer defines the core material.\n\n"
        "Example — 3 layers: Layer 1 (100×100×80) fills the outer ring, "
        "Layer 2 (50×50×40) fills the middle ring, Layer 3 / Core (10×10×5) fills the centre.\n\n"
        "W.X / W.Y / H.Z are the full absolute dimensions of each boundary in mm. "
        "Each inner boundary must be smaller than the one above it."
    )
    intro_label.setWordWrap(True)
    intro_label.setStyleSheet("color: #43566A; font-size: 10px;")
    intro.layout().addWidget(intro_label)
    standard_layout.addWidget(intro)

    standard_layout.addStretch()

    advanced_widget = QWidget()
    advanced_layout = QVBoxLayout(advanced_widget)
    advanced_layout.setContentsMargins(0, 6, 0, 0)
    advanced_layout.setSpacing(6)
    adv_intro = builder._make_group("Void Fill")
    adv_intro_label = QLabel(
        "Material 1 defines the primary lattice / TPMS structure.\n"
        "Material 2 is infilled into every void (pore) left by Material 1 — "
        "creating a bi-material interpenetrating structure.\n\n"
        "Both materials share the sample dimensions set below."
    )
    adv_intro_label.setWordWrap(True)
    adv_intro_label.setStyleSheet("color: #43566A; font-size: 10px;")
    adv_intro.layout().addWidget(adv_intro_label)
    advanced_layout.addWidget(adv_intro)

    mat_group = builder._make_group("Materials")
    mat_layout = mat_group.layout()
    items = builder._fusion_items_for_family("tpms")
    gyroid = items[0] if items else "Gyroid"
    card1, mat1_widgets = _make_advanced_material_card(
        builder, card_label="Material 1  —  Base Structure",
        family_default="tpms", structure_default=gyroid, density_default="30", cell_default="2.0",
    )
    card2, mat2_widgets = _make_advanced_material_card(
        builder, card_label="Material 2  —  Void Infill",
        family_default="tpms", structure_default=gyroid, density_default="30", cell_default="3.0",
    )
    mat_layout.addWidget(card1)
    mat_layout.addWidget(card2)
    advanced_layout.addWidget(mat_group)
    advanced_layout.addStretch()
    builder.app.multibody_adv_widgets = {
        "family1": mat1_widgets["family"], "structure1": mat1_widgets["structure"],
        "density1": mat1_widgets["density"], "cell1": mat1_widgets["cell"],
        "family2": mat2_widgets["family"], "structure2": mat2_widgets["structure"],
        "density2": mat2_widgets["density"], "cell2": mat2_widgets["cell"],
    }

    tab_widget.addTab(standard_widget, "Standard")
    tab_widget.addTab(advanced_widget, "Advanced")
    layout.addWidget(tab_widget)

    # Hidden mesh widget so the sticky Mesh Density Points control can sync
    _cmb_mesh_hidden = QLineEdit("28")
    _cmb_mesh_hidden.setVisible(False)
    builder.app.inputs["Multibody_mesh"] = _cmb_mesh_hidden

    sample = builder._make_group(PAGE_TITLES["EN"]["dimensions"])
    sample_layout = sample.layout()

    # Layer count + Apply
    _count_row2 = QHBoxLayout()
    _count_row2.setContentsMargins(0, 4, 0, 0)
    _count_row2.setSpacing(4)
    _count_lbl2 = QLabel("Layer Count")
    _count_lbl2.setStyleSheet(
        f"font-size: {builder._input_text_font_px()}px; font-weight: 600; "
        "color: #5A5240; border: none; background: transparent;"
    )
    count_input = QLineEdit("3")
    count_input.setFixedWidth(40)
    count_input.setAlignment(Qt.AlignLeft)
    _cv2 = QDoubleValidator(1, 8, 0)
    _cv2.setLocale(QLocale(QLocale.C))
    count_input.setValidator(_cv2)
    count_input.setStyleSheet(
        "background: white !important; background-color: white !important; color: #18160F;"
    )
    apply_btn = QPushButton("Apply")
    apply_btn.setFixedSize(64, 28)
    apply_btn.setStyleSheet(builder._action_button_style(C_BTN_BLUE))
    _outer_shell_chk2 = QCheckBox("Outer Shell")
    _outer_shell_chk2.setChecked(True)
    _outer_shell_chk2.setStyleSheet(
        f"font-size: {builder._input_text_font_px()}px; color: #5A5240;"
    )
    _outer_shell_chk2.setToolTip(
        "When unchecked, the solid outer skin of each body is removed, showing the internal lattice cross-section."
    )
    _count_row2.addWidget(_count_lbl2)
    _count_row2.addWidget(count_input)
    _count_row2.addWidget(apply_btn)
    _count_row2.addSpacing(12)
    _count_row2.addWidget(_outer_shell_chk2)
    _count_row2.addStretch()
    sample_layout.addLayout(_count_row2)

    # Layer dimension cards
    _cards_container2 = QWidget()
    _cards_layout2 = QVBoxLayout(_cards_container2)
    _cards_layout2.setContentsMargins(0, 0, 0, 0)
    _cards_layout2.setSpacing(4)
    sample_layout.addWidget(_cards_container2)

    builder.app.multibody_count_input = count_input
    builder.app.multibody_outer_shell_chk = _outer_shell_chk2
    builder.app.multibody_cards_layout = _cards_layout2
    builder.app.multibody_body_widgets = []
    apply_btn.clicked.connect(
        lambda: _rebuild_multibody_cards(builder, int(float(count_input.text() or "3")))
    )
    _rebuild_multibody_cards(builder, 3)

    layout.addWidget(sample)
    sandwich_group = builder._make_group("Sandwich")
    sandwich_group.layout().addWidget(builder._create_sandwich_row(mode, default_thickness=4.0))
    layout.addWidget(sandwich_group)

    actions = builder._make_group(PAGE_TITLES["EN"]["actions"])
    actions_grid = QGridLayout()
    actions_grid.setHorizontalSpacing(6)
    actions_grid.setVerticalSpacing(6)
    actions.layout().addLayout(actions_grid)
    generate_btn = builder._make_action_button(UI_LABELS["EN"]["generate"],  C_BTN_GREEN)
    preview_btn  = builder._make_action_button(UI_LABELS["EN"]["preview"],   C_BTN_BLUE)
    save_btn     = builder._make_action_button(UI_LABELS["EN"]["save_stl"],  C_BTN_BEIGE)
    stop_btn     = builder._make_action_button(UI_LABELS["EN"]["reset_view"], C_BTN_RED)
    generate_btn.clicked.connect(lambda: builder.app.run_generator(mode))
    preview_btn.clicked.connect(lambda: builder.app.run_generator(mode, preview=True))
    save_btn.clicked.connect(builder.app.save_current_stl)
    stop_btn.clicked.connect(builder.app.clear_current_model)
    actions_grid.addWidget(generate_btn, 0, 0)
    actions_grid.addWidget(preview_btn,  0, 1)
    actions_grid.addWidget(save_btn,     0, 2)
    actions_grid.addWidget(stop_btn,     0, 3)
    layout.addWidget(actions)

    equation_group, equation_box = builder._create_equation_group()
    equation_box.setPlainText(
        "[Standard tab]\n"
        "Shell 1 = Body1_mask − Body2_mask  (outermost shell)\n"
        "Shell 2 = Body2_mask − Body3_mask\n"
        "...\n"
        "Shell N = BodyN_mask              (innermost core)\n\n"
        "[Advanced tab — Void Fill]\n"
        "solid_1  = {|F₁(x)| < τ₁}   (Material 1 solid voxels)\n"
        "void_1   = sample_mask & ~solid_1\n"
        "solid_2  = {|F₂(x)| < τ₂}  restricted to void_1\n"
        "Combined mesh = extract(solid_1) ∪ extract(solid_2)"
    )
    layout.addWidget(equation_group)

    builder.app.page_meta[mode] = {
        "title": title,
        "subtitle": subtitle,
        "section_titles": {
            "preview": intro,
            "sample": sample,
            "sandwich": sandwich_group,
            "actions": actions,
            "equation": equation_group,
        },
        "groups": [intro, sample, sandwich_group, actions, equation_group],
        "equation_group": equation_group,
        "equation_box": equation_box,
    }
    layout.addStretch()
    return scroll


# ─────────────────────────────────────────────────────────────────────────────
# Hybrid: independent geometric solids at arbitrary positions, each lattice-filled
# ─────────────────────────────────────────────────────────────────────────────

_HYBRID_SHAPES = ["Cuboid", "Cylinder", "Sphere", "Cone", "Torus", "Imported"]


def _create_multibody_hybrid_page(builder, mode: str):
    """Hybrid: place any number of independent geometric bodies at arbitrary positions."""
    scroll, _, layout = builder._make_scroll_page()
    px = builder._input_text_font_px()

    title = QLabel(builder.app.mode_titles.get(mode, mode))
    title.setProperty("role", "heading")
    subtitle = QLabel(
        "Place independent geometric bodies anywhere in space. "
        "Each body has its own shape, size, position, and lattice fill."
    )
    subtitle.setProperty("role", "subtle")
    layout.addWidget(title)
    layout.addWidget(subtitle)

    _hyb_mesh_hidden = QLineEdit("28")
    _hyb_mesh_hidden.setVisible(False)
    builder.app.inputs["Hybrid_mesh"] = _hyb_mesh_hidden

    bodies_group = builder._make_group("Bodies")
    bg = bodies_group.layout()

    cards_container = QWidget()
    cards_layout = QVBoxLayout(cards_container)
    cards_layout.setContentsMargins(0, 2, 0, 2)
    cards_layout.setSpacing(6)
    bg.addWidget(cards_container)

    hybrid_body_widgets: list[dict] = []
    builder.app.multibody_hybrid_body_widgets = hybrid_body_widgets
    if not hasattr(builder.app, "multibody_imported_geometries"):
        builder.app.multibody_imported_geometries = {}

    def _lbl(text, w=None, bold=False):
        lb = QLabel(text)
        lb.setStyleSheet(
            f"font-size: {px}px; font-weight: {'700' if bold else '600'}; "
            "color: #5A5240; border: none; background: transparent;"
        )
        if w:
            lb.setFixedWidth(w)
        return lb

    _es = (
        "QLineEdit { background: white; background-color: white; color: #18160F; "
        "border: 1px solid #D0C8B0; border-radius: 2px; padding: 0 2px; }"
    )

    def _edit(val, w, h=22, validator=None):
        e = QLineEdit(str(val))
        e.setFixedWidth(w)
        e.setFixedHeight(h)
        if validator:
            e.setValidator(validator)
        e.setStyleSheet(_es)
        return e

    def _make_card(preserved: dict | None = None):
        idx = len(hybrid_body_widgets)
        p   = preserved or {}
        auto_name = f"Body {idx + 1}"

        card = QFrame()
        card.setStyleSheet(
            "QFrame { background: #FCFBF5; border: 1px solid #D6D0C0; border-radius: 6px; }"
        )
        cl = QVBoxLayout(card)
        cl.setContentsMargins(10, 8, 10, 8)
        cl.setSpacing(5)

        # ── header row: × | Name | ··· | Merge ──────────────────────────
        row_hdr = QHBoxLayout()
        row_hdr.setSpacing(4)
        del_btn = QPushButton("×")
        del_btn.setFixedSize(18, 18)
        del_btn.setStyleSheet(
            f"QPushButton {{ color: #A0766A; border: none; background: transparent; "
            f"font-size: {px + 2}px; font-weight: 700; padding: 0; }}"
            "QPushButton:hover { color: #C0504D; }"
        )
        row_hdr.addWidget(del_btn)
        name_edit = _EditableLabel(p.get("name") or auto_name)
        name_edit.setFixedWidth(140)
        row_hdr.addWidget(name_edit)
        row_hdr.addStretch()
        merge_combo = builder._make_combo([])
        merge_combo.setFixedWidth(100)
        for dn in merge_method_options():
            merge_combo.addItem(builder._merge_method_short_label(dn), dn)
        sel = str(p.get("merge") or merge_method_options()[0])
        mi  = merge_combo.findData(sel)
        merge_combo.setCurrentIndex(mi if mi >= 0 else 0)
        row_hdr.addWidget(_lbl("Merge:"))
        row_hdr.addWidget(merge_combo)
        cl.addLayout(row_hdr)

        # ── shape + position row ─────────────────────────────────────────
        dv_pos = QDoubleValidator(-99999.9, 99999.9, 2)
        dv_pos.setLocale(QLocale(QLocale.C))
        row_sp = QHBoxLayout()
        row_sp.setSpacing(4)
        row_sp.addWidget(_lbl("Shape:"))
        shape_combo = builder._make_combo(_HYBRID_SHAPES)
        shape_combo.setFixedWidth(88)
        shape_combo.setCurrentText(p.get("shape") or "Cuboid")
        row_sp.addWidget(shape_combo)
        row_sp.addSpacing(10)
        row_sp.addWidget(_lbl("Center X:"))
        pos_x = _edit(p.get("pos_x") or "0", 50, validator=dv_pos)
        row_sp.addWidget(pos_x)
        row_sp.addWidget(_lbl("Y:"))
        pos_y = _edit(p.get("pos_y") or "0", 50, validator=dv_pos)
        row_sp.addWidget(pos_y)
        row_sp.addWidget(_lbl("Z:"))
        pos_z = _edit(p.get("pos_z") or "0", 50, validator=dv_pos)
        row_sp.addWidget(pos_z)
        row_sp.addStretch()
        cl.addLayout(row_sp)

        # ── shape-specific parameter rows (one shown at a time) ──────────
        dv_sz = QDoubleValidator(0.001, 99999.9, 3)
        dv_sz.setLocale(QLocale(QLocale.C))

        def _se(val, w=55):
            return _edit(val, w, validator=dv_sz)

        # Cuboid: W(X), D(Y), H(Z)
        w_cuboid = QWidget()
        wl = QHBoxLayout(w_cuboid)
        wl.setContentsMargins(0, 0, 0, 0); wl.setSpacing(4)
        wl.addWidget(_lbl("W(X):"))
        dim_wx = _se(p.get("dim_wx") or "50")
        wl.addWidget(dim_wx)
        wl.addWidget(_lbl("D(Y):"))
        dim_dy = _se(p.get("dim_dy") or "50")
        wl.addWidget(dim_dy)
        wl.addWidget(_lbl("H(Z):"))
        dim_hz = _se(p.get("dim_hz") or "40")
        wl.addWidget(dim_hz)
        wl.addStretch()

        # Cylinder: Radius, Height
        w_cyl = QWidget()
        wcl = QHBoxLayout(w_cyl)
        wcl.setContentsMargins(0, 0, 0, 0); wcl.setSpacing(4)
        wcl.addWidget(_lbl("Radius:"))
        cyl_r = _se(p.get("cyl_r") or "25")
        wcl.addWidget(cyl_r)
        wcl.addWidget(_lbl("Height:"))
        cyl_h = _se(p.get("cyl_h") or "40")
        wcl.addWidget(cyl_h)
        wcl.addStretch()

        # Sphere: Radius
        w_sph = QWidget()
        wsl = QHBoxLayout(w_sph)
        wsl.setContentsMargins(0, 0, 0, 0); wsl.setSpacing(4)
        wsl.addWidget(_lbl("Radius:"))
        sph_r = _se(p.get("sph_r") or "25")
        wsl.addWidget(sph_r)
        wsl.addStretch()

        # Cone: R bottom, R top, Height
        w_cone = QWidget()
        wco = QHBoxLayout(w_cone)
        wco.setContentsMargins(0, 0, 0, 0); wco.setSpacing(4)
        wco.addWidget(_lbl("R bot:"))
        cone_r_bot = _se(p.get("cone_r_bot") or "25")
        wco.addWidget(cone_r_bot)
        wco.addWidget(_lbl("R top:"))
        cone_r_top = _se(p.get("cone_r_top") or "5")
        wco.addWidget(cone_r_top)
        wco.addWidget(_lbl("Height:"))
        cone_h = _se(p.get("cone_h") or "40")
        wco.addWidget(cone_h)
        wco.addStretch()

        # Torus: Major R, Minor R
        w_tor = QWidget()
        wtl = QHBoxLayout(w_tor)
        wtl.setContentsMargins(0, 0, 0, 0); wtl.setSpacing(4)
        wtl.addWidget(_lbl("Major R:"))
        tor_R = _se(p.get("tor_R") or "30")
        wtl.addWidget(tor_R)
        wtl.addWidget(_lbl("Minor R:"))
        tor_r = _se(p.get("tor_r") or "10")
        wtl.addWidget(tor_r)
        wtl.addStretch()

        # Imported: upload button + file label
        w_imp = QWidget()
        wil = QHBoxLayout(w_imp)
        wil.setContentsMargins(0, 0, 0, 0); wil.setSpacing(6)
        upload_btn = QPushButton("Upload STL / OBJ")
        upload_btn.setFixedHeight(24)
        _ubs = builder._action_button_style(C_BTN_BLUE)
        upload_btn.setStyleSheet(
            _ubs.replace("border-radius: 7px; }", "border-radius: 7px; padding: 0 6px; }")
        )
        upload_label = QLabel(p.get("upload_label") or "No file selected")
        upload_label.setStyleSheet(f"font-size: {px}px; color: #5A5240;")
        upload_label.setWordWrap(True)
        wil.addWidget(upload_btn)
        wil.addWidget(upload_label)
        wil.addStretch()

        _shape_widgets: dict[str, QWidget] = {
            "Cuboid":   w_cuboid,
            "Cylinder": w_cyl,
            "Sphere":   w_sph,
            "Cone":     w_cone,
            "Torus":    w_tor,
            "Imported": w_imp,
        }
        for sh, sw in _shape_widgets.items():
            cl.addWidget(sw)
            sw.setVisible(sh == (p.get("shape") or "Cuboid"))

        def _on_shape(text):
            for sh, sw in _shape_widgets.items():
                sw.setVisible(sh == text)

        shape_combo.currentTextChanged.connect(_on_shape)

        # ── fill row: Family | Structure | Dens% | Cell ──────────────────
        fam_val = str(p.get("family") or "tpms")
        row_fill = QHBoxLayout()
        row_fill.setSpacing(4)
        row_fill.addWidget(_lbl("Fill:"))
        fam_combo = builder._make_combo(["TPMS", "Lattice", "Auxetic", "Porous"])
        fam_combo.setFixedWidth(80)
        fam_combo.setCurrentText(builder._family_label_from_key(fam_val))
        row_fill.addWidget(fam_combo)
        struct_combo = builder._make_combo(builder._fusion_items_for_family(fam_val))
        struct_combo.setFixedWidth(120)
        struct_combo.setCurrentText(p.get("structure") or "")
        row_fill.addWidget(struct_combo)
        dv_d = QDoubleValidator(1.0, 99.0, 1)
        dv_d.setLocale(QLocale(QLocale.C))
        dv_c = QDoubleValidator(0.1, 9999.9, 2)
        dv_c.setLocale(QLocale(QLocale.C))
        dens_edit = _edit(p.get("density") or "30",  42, validator=dv_d)
        cell_edit = _edit(p.get("cell")    or "2.0", 46, validator=dv_c)
        row_fill.addWidget(_lbl("Dens%:"))
        row_fill.addWidget(dens_edit)
        row_fill.addWidget(_lbl("Cell:"))
        row_fill.addWidget(cell_edit)
        row_fill.addStretch()
        cl.addLayout(row_fill)

        def _on_fam(text):
            fk  = builder._family_key_from_text(text)
            cur = struct_combo.currentText()
            builder._replace_combo_items(struct_combo, builder._fusion_items_for_family(fk))
            i = struct_combo.findText(cur)
            struct_combo.setCurrentIndex(i if i >= 0 else 0)

        fam_combo.currentTextChanged.connect(_on_fam)
        upload_btn.clicked.connect(lambda: builder.app.upload_multibody_geometry(idx))

        winfo = {
            "frame":        card,
            "name":         name_edit,
            "shape":        shape_combo,
            "pos_x":        pos_x,
            "pos_y":        pos_y,
            "pos_z":        pos_z,
            "dim_wx":       dim_wx,
            "dim_dy":       dim_dy,
            "dim_hz":       dim_hz,
            "cyl_r":        cyl_r,
            "cyl_h":        cyl_h,
            "sph_r":        sph_r,
            "cone_r_bot":   cone_r_bot,
            "cone_r_top":   cone_r_top,
            "cone_h":       cone_h,
            "tor_R":        tor_R,
            "tor_r":        tor_r,
            "upload_label": upload_label,
            "family":       fam_combo,
            "structure":    struct_combo,
            "density":      dens_edit,
            "cell":         cell_edit,
            "merge":        merge_combo,
            "merge_params": {},
        }
        hybrid_body_widgets.append(winfo)
        cards_layout.addWidget(card)

        def _remove():
            hybrid_body_widgets.remove(winfo)
            card.deleteLater()

        del_btn.clicked.connect(_remove)

    # seed two default bodies
    _make_card({
        "name": "Body 1", "shape": "Cuboid",
        "pos_x": "50", "pos_y": "50", "pos_z": "40",
        "dim_wx": "100", "dim_dy": "100", "dim_hz": "80",
    })
    _make_card({
        "name": "Body 2", "shape": "Sphere",
        "pos_x": "50", "pos_y": "50", "pos_z": "40",
        "sph_r": "30",
    })

    # ── bottom bar ─────────────────────────────────────────────────────────
    add_btn = QPushButton("+ Add Body")
    add_btn.setFixedHeight(26)
    add_btn.setStyleSheet(builder._action_button_style(C_BTN_BLUE))
    add_btn.clicked.connect(_make_card)
    bg.addWidget(add_btn)

    layout.addWidget(bodies_group)
    sandwich_group = builder._make_group("Sandwich")
    sandwich_group.layout().addWidget(builder._create_sandwich_row(mode, default_thickness=4.0))
    layout.addWidget(sandwich_group)

    # ── actions ────────────────────────────────────────────────────────────
    actions = builder._make_group(PAGE_TITLES["EN"]["actions"])
    ag = QGridLayout()
    ag.setHorizontalSpacing(6)
    ag.setVerticalSpacing(6)
    actions.layout().addLayout(ag)
    generate_btn = builder._make_action_button(UI_LABELS["EN"]["generate"],   C_BTN_GREEN)
    preview_btn  = builder._make_action_button(UI_LABELS["EN"]["preview"],    C_BTN_BLUE)
    save_btn     = builder._make_action_button(UI_LABELS["EN"]["save_stl"],   C_BTN_BEIGE)
    stop_btn     = builder._make_action_button(UI_LABELS["EN"]["reset_view"], C_BTN_RED)
    generate_btn.clicked.connect(lambda: builder.app.run_generator(mode))
    preview_btn.clicked.connect(lambda: builder.app.run_generator(mode, preview=True))
    save_btn.clicked.connect(builder.app.save_current_stl)
    stop_btn.clicked.connect(builder.app.clear_current_model)
    ag.addWidget(generate_btn, 0, 0)
    ag.addWidget(preview_btn,  0, 1)
    ag.addWidget(save_btn,     0, 2)
    ag.addWidget(stop_btn,     0, 3)
    layout.addWidget(actions)

    builder.app.page_meta[mode] = {
        "title": title,
        "subtitle": subtitle,
        "section_titles": {"bodies": bodies_group, "sandwich": sandwich_group, "actions": actions},
        "groups": [bodies_group, sandwich_group, actions],
    }
    layout.addStretch()
    return scroll
