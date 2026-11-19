from services.wall_parameter_solver import run_calibration_task
from shiboken6 import isValid
from PySide6.QtCore import QLocale, Qt
from PySide6.QtGui import QColor, QDoubleValidator, QIntValidator, QPalette
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QVBoxLayout, QWidget,
)

from constants import (
    C_BTN_BLUE, C_BTN_GREEN, C_BTN_RED, AXES_ITEMS, MESH_SPACING_INPUT_DECIMALS,
    MESH_UNIT_COMBO_COMPACT_PROPERTY,
    MESH_UNIT_COMBO_WIDTH,
    DEFAULT_TPMS_ITEM,
    TRUSS_LATTICE_LABEL,
)
from services.mesh_spacing import mesh_spacing_unit_range
from services.fusion_mode_constants import FUSION_WORKSPACE_MODES
from services.multiple_design_constants import MULTIPLE_SPACING_INPUT_KEY
from services.structure_item_catalog import canonical_structure_item
from services.structure_equation_choice import items_with_equation_choice
from services.lattice_variant_constants import LATTICE_VARIANT_KEY
from services.z_origin import z_origin_input_key
from .inspector_control_heights import FORM_LABEL_MIN_WIDTH
from services.z_origin_constants import (
    Z_ORIGIN_LABEL,
    Z_ORIGIN_OPTIONS,
    Z_ORIGIN_POSITIVE_LABEL,
    Z_ORIGIN_TOOLTIP,
)
from ui_components.structure_combo_tooltips import apply_structure_item_tooltips
from ui_components.structure_equation_selection import sync_structure_equation_editor
from ui_components.unit_cell_geometry_controls import (
    unit_cell_metric_input_keys,
)
from services.model_service_constants import (
    CENTER_GAP_DEFAULT_MM,
    CENTER_GAP_INPUT_SUFFIX,
    CORE_LAYERS_MODE,
    HYBRID_MODE,
    WALL_LAYERS_COUNT_SUFFIX,
    WALL_LAYERS_DEFAULT_COUNT,
    WALL_LAYERS_DEFAULT_GAP,
    WALL_LAYERS_DEFAULT_THICKNESS,
    WALL_LAYERS_GAP_SUFFIX,
    WALL_LAYERS_LOCK_CELL_SUFFIX,
    WALL_LAYERS_LOCK_COUNT_SUFFIX,
    WALL_LAYERS_LOCK_DENSITY_SUFFIX,
    WALL_LAYERS_LOCK_THICKNESS_SUFFIX,
    WALL_LAYERS_MAX_COUNT,
    WALL_LAYERS_MODE,
    WALL_LAYERS_THICKNESS_SUFFIX,
)
from services.wall_layer_span import wall_layer_span
from services.wall_parameter_solver import (
    CELL as _WALL_CELL,
    COUNT as _WALL_COUNT,
    DENSITY as _WALL_DENSITY,
    THICKNESS as _WALL_THICKNESS,
    build_calibration,
    solve as _solve_wall_params,
)
from .custom_widgets import (
    _NoScrollComboBox,
)
from .dropdown_styles import TPMS_STRUCTURE_DROPDOWN_PROPERTY, TPMS_STRUCTURE_DROPDOWN_WIDTH
from .density_thickness_pair_constants import (
    DENSITY_SOURCE,
    DENSITY_THICKNESS_INPUT_SUFFIX,
    DENSITY_THICKNESS_SOURCE_PROPERTY,
    THICKNESS_SOURCE,
)
from .gradient_spatial_profile_editor import add_gradient_spatial_profile_editor_steps

from ui_components.node_sphere_controls import refresh_node_sphere_control

_UNIT_CELL_GROUP_BUILDING = object()

_SLIDER_MIN = -500   # → -5.00
_SLIDER_MAX = 500    # →  5.00
_SLIDER_SCALE = 100  # integer / scale = float value




class ModePageFieldsMixin:
        def _add_mode_specific_fields(self, mode, layout):
            from ui_components.gui_slices import drain_slices

            drain_slices(self._add_mode_specific_fields_steps(mode, layout))

        def _add_mode_specific_fields_steps(self, mode, layout):
            if mode == "Normal":
                self._add_density_mode_input(layout, "Normal", "Normal_dens", "Relative Density")
                yield
                self.add_input(layout, "Normal_cell", "Unit Cell Size", 1, "mm")
                yield
                self._connect_density_thickness_dependencies("Normal")
                yield

            elif mode == "Gradient":
                # ── Mode toggle ───────────────────────────────────────────────
                self.app._gradient_mode = "density"
                font_px = self._input_button_font_px()
                yield

                _style_active = (
                    f"QPushButton {{ background:{C_BTN_GREEN}; color:white; font-weight:700; "
                    f"border-radius:5px; border:1px solid #2A4810; font-size:{font_px}px; padding:0px 6px; }}"
                )
                _style_idle = (
                    f"QPushButton {{ background:#F0ECD8; color:#3A3020; font-weight:600; "
                    f"border-radius:5px; border:1px solid #C0AE7A; font-size:{font_px}px; padding:0px 6px; }}"
                    f"QPushButton:hover {{ background:#DED090; }}"
                )

                btn_dens = QPushButton("Density")
                yield
                btn_dens.setFixedSize(50, 24)
                btn_cell = QPushButton("Cell Pitch")
                yield
                btn_cell.setFixedSize(58, 24)
                btn_dens.setStyleSheet(_style_active)
                yield
                btn_cell.setStyleSheet(_style_idle)
                yield
                self.app._gradient_btn_density  = btn_dens
                self.app._gradient_btn_cell     = btn_cell
                gradient_host = self._make_group("Gradient")
                yield
                gradient_layout = gradient_host.layout()
                self.app._gradient_parameter_button = gradient_host

                # Cell Pitch density stays visible and is enabled with its mode.
                cp_wrap = QWidget()
                yield
                cp_wrap_lay = QHBoxLayout(cp_wrap)
                yield
                cp_wrap_lay.setContentsMargins(0, 0, 0, 0)
                cp_wrap_lay.setSpacing(4)
                cp_label = QLabel("R.Density")
                yield
                cp_input = QLineEdit("30")
                yield
                cp_input.setValidator(self._numeric_input_validator("g_cp_dens", "%"))
                yield
                cp_input.setFixedSize(52, 20)
                cp_input.setStyleSheet(self.app._global_line_edit_style())
                yield
                cp_unit = QLabel("%")
                yield
                cp_wrap_lay.addWidget(cp_label)
                yield
                cp_wrap_lay.addWidget(cp_input)
                yield
                cp_wrap_lay.addWidget(cp_unit)
                yield
                cp_wrap.setEnabled(False)
                self.app.inputs["g_cp_dens"] = cp_input
                self.app.input_meta["g_cp_dens"] = {
                    "label": cp_label, "unit": cp_unit,
                    "base_text": "Relative Density", "row": cp_wrap,
                }
                self.app._gradient_cp_widget = cp_wrap

                # ── Unit Cell Size (always visible) ──────────────────────────
                self.add_input(layout, "g_cell", "Unit Cell Size", 1, "mm")
                yield
                self.app._gradient_parameter_host = gradient_host

                mode_layout = QHBoxLayout()
                yield
                mode_layout.setContentsMargins(0, 0, 0, 0)
                mode_layout.setSpacing(4)
                mode_layout.addWidget(btn_dens)
                yield
                mode_layout.addWidget(btn_cell)
                yield
                mode_layout.addWidget(cp_wrap)
                yield
                mode_layout.addStretch()
                gradient_layout.addLayout(mode_layout)
                yield

                helical_layout = QHBoxLayout()
                yield
                helical_layout.setContentsMargins(0, 0, 0, 0)
                helical_layout.setSpacing(4)
                helical_toggle = QPushButton("Helical")
                yield
                helical_toggle.setCheckable(True)
                helical_toggle.setFixedSize(56, 24)
                helical_toggle.setStyleSheet(_style_idle)
                yield
                self.app.inputs["g_helical_en"] = helical_toggle
                self.app.input_meta["g_helical_en"] = {"label": None, "unit": None, "base_text": "Helical", "row": gradient_host}
                helical_layout.addWidget(helical_toggle)
                yield
                turns_label = QLabel("Helical Turns")
                yield
                turns_label.setFixedWidth(72)
                turns_label.setStyleSheet("font-size: 10px; color: #1E3018;")
                yield
                turns_field = QLineEdit("1.0")
                yield
                turns_field.setAlignment(Qt.AlignCenter)
                turns_field.setValidator(QDoubleValidator())
                yield
                turns_field.setFixedWidth(48)
                turns_field.setEnabled(False)
                self.app.inputs["g_helical_turns"] = turns_field
                self.app.input_meta["g_helical_turns"] = {"label": turns_label, "unit": None, "base_text": "Helical Turns", "row": gradient_host}
                helical_layout.addWidget(turns_label)
                yield
                helical_layout.addWidget(turns_field)
                yield
                helical_layout.addStretch()

                soft_row = QHBoxLayout()
                yield
                soft_row.setContentsMargins(0, 0, 0, 0)
                soft_row.setSpacing(4)
                soft_toggle = QPushButton("Soft")
                yield
                soft_toggle.setCheckable(True)
                soft_toggle.setFixedSize(56, 24)
                soft_toggle.setEnabled(False)
                soft_toggle.setStyleSheet(_style_idle)
                yield
                self.app.inputs["g_helical_soft"] = soft_toggle
                self.app.input_meta["g_helical_soft"] = {"label": None, "unit": None, "base_text": "Soft", "row": gradient_host}
                soft_row.addWidget(soft_toggle)
                yield
                softness_label = QLabel("Softness")
                yield
                softness_label.setFixedWidth(72)
                softness_label.setStyleSheet("font-size: 10px; color: #1E3018;")
                yield
                softness_label.setEnabled(False)
                soft_row.addWidget(softness_label)
                yield
                softness_field = QLineEdit("1.1")
                yield
                softness_validator = QDoubleValidator(0.1, 10.0, 2)
                yield
                softness_validator.setLocale(QLocale(QLocale.C))
                yield
                softness_field.setValidator(softness_validator)
                yield
                softness_field.setAlignment(Qt.AlignCenter)
                softness_field.setFixedWidth(48)
                softness_field.setEnabled(False)
                self.app.inputs["g_helical_softness"] = softness_field
                self.app.input_meta["g_helical_softness"] = {"label": softness_label, "unit": None, "base_text": "Softness", "row": gradient_host}
                soft_row.addWidget(softness_field)
                yield
                soft_row.addStretch()
                self.app._gradient_helical_button = helical_toggle
                self.app._gradient_soft_button = soft_toggle

                def _sync_helical_controls(checked: bool) -> None:
                    helical_toggle.setStyleSheet(_style_active if checked else _style_idle)
                    turns_label.setEnabled(checked)
                    turns_field.setEnabled(checked)
                    soft_toggle.setEnabled(checked)
                    soft_toggle.setStyleSheet(_style_active if checked and soft_toggle.isChecked() else _style_idle)
                    soft_enabled = checked and soft_toggle.isChecked()
                    softness_label.setEnabled(soft_enabled)
                    softness_field.setEnabled(soft_enabled)

                helical_toggle.toggled.connect(_sync_helical_controls)
                soft_toggle.toggled.connect(lambda _checked: _sync_helical_controls(helical_toggle.isChecked()))
                _sync_helical_controls(False)
                yield

                # ── Column headers ────────────────────────────────────────────
                hdr = QHBoxLayout()
                yield
                hdr.setContentsMargins(0, 0, 0, 0)
                hdr.setSpacing(4)
                hdr.addSpacing(86)
                yield
                self.app._gradient_hdr = []
                for lbl in ["Start (%)", "Middle (%)", "End (%)"]:
                    h = QLabel(lbl)
                    h.setStyleSheet("font-size: 9px; color: #2F2414; font-weight: 600;")
                    h.setFixedWidth(54)
                    h.setAlignment(Qt.AlignCenter)
                    hdr.addWidget(h)
                    self.app._gradient_hdr.append(h)
                yield
                hdr.addStretch()
                gradient_layout.addLayout(hdr)
                yield

                # ── Axis rows ─────────────────────────────────────────────────
                self.app._gradient_axis_fields = []
                self.app._gradient_axis_checks = {}
                self.app._gradient_axis_labels = {}
                self.app._gradient_axis_rows = {}
                for axis_key, axis_lbl, checked in [
                    ("x", "X Axis", False),
                    ("y", "Y Axis", False),
                    ("z", "Z Axis", True),
                ]:
                    row_widget = QWidget(gradient_layout.parentWidget())
                    row = QHBoxLayout(row_widget)
                    row.setContentsMargins(0, 4, 0, 4)
                    row.setSpacing(4)
                    check = QCheckBox("")
                    check.setChecked(checked)
                    check.setFixedSize(20, 22)
                    self.app.inputs[f"g_{axis_key}_en"] = check
                    self.app._gradient_axis_checks[axis_key] = check
                    row.addWidget(check)
                    axis_label = QLabel(axis_lbl)
                    axis_label.setFixedWidth(62)
                    axis_label.setStyleSheet("font-size: 10px; color: #1E3018;")
                    self.app._gradient_axis_labels[axis_key] = axis_label
                    row.addWidget(axis_label)
                    s_field = QLineEdit("80")
                    m_field = QLineEdit()
                    m_field.setPlaceholderText("Auto")
                    e_field = QLineEdit("15")
                    fields = (
                        (s_field, f"g_{axis_key}_s"),
                        (m_field, f"g_{axis_key}_m"),
                        (e_field, f"g_{axis_key}_e"),
                    )
                    for field, key in fields:
                        field.setAlignment(Qt.AlignCenter)
                        v = QDoubleValidator()
                        v.setLocale(QLocale(QLocale.C))
                        field.setValidator(v)
                        field.setFixedSize(54, 22)
                        self.app.inputs[key] = field
                        self.app.input_meta[key] = {"label": None, "unit": None, "base_text": key}
                        row.addWidget(field)
                    row.addStretch()
                    self.app._gradient_axis_fields.append((s_field, m_field, e_field))
                    self.app._gradient_axis_rows[axis_key] = row_widget
                    gradient_layout.addWidget(row_widget)
                    yield

                gradient_layout.addLayout(helical_layout)
                yield
                gradient_layout.addLayout(soft_row)
                yield
                yield from add_gradient_spatial_profile_editor_steps(self.app, gradient_layout)
                profile_editor = self.app._gradient_profile_editor

                # ── Toggle logic ──────────────────────────────────────────────
                def _set_gradient_mode(new_mode,
                                       _btn_dens=btn_dens, _btn_cell=btn_cell,
                                       _cp_wrap=cp_wrap,
                                       _sa=_style_active, _si=_style_idle):
                    changed = self.app._gradient_mode != new_mode
                    self.app._gradient_mode = new_mode
                    if new_mode == "density":
                        _btn_dens.setStyleSheet(_sa)
                        _btn_cell.setStyleSheet(_si)
                        _cp_wrap.setEnabled(False)
                        self.app._gradient_hdr[0].setText("Start (%)")
                        self.app._gradient_hdr[1].setText("Middle (%)")
                        self.app._gradient_hdr[2].setText("End (%)")
                        defaults = [(80, 15), (80, 15), (80, 15)]
                    else:
                        _btn_dens.setStyleSheet(_si)
                        _btn_cell.setStyleSheet(_sa)
                        _cp_wrap.setEnabled(True)
                        self.app._gradient_hdr[0].setText("Start (n)")
                        self.app._gradient_hdr[1].setText("Middle (n)")
                        self.app._gradient_hdr[2].setText("End (n)")
                        defaults = [(3, 9), (3, 9), (3, 9)]
                    self.app._gradient_hdr[1].setVisible(True)
                    profile_editor.set_available(
                        new_mode == "density"
                        and getattr(self.app, "_gradient_coord_system", "cartesian") == "cartesian"
                    )
                    for (sf, mf, ef), (ds, de) in zip(self.app._gradient_axis_fields, defaults):
                        if changed:
                            sf.setText(str(ds))
                            mf.clear()
                            ef.setText(str(de))
                        mf.setVisible(True)

                self.app._set_gradient_mode = _set_gradient_mode
                btn_dens.clicked.connect(lambda: _set_gradient_mode("density"))
                btn_cell.clicked.connect(lambda: _set_gradient_mode("cell_pitch"))
                self._set_gradient_coordinate_system("cartesian")
                yield

            elif mode == "Anisotropic":
                self.add_input(layout, "aniso_dens", "Relative Density", 30, "%")
                yield
                self.add_input(layout, "aniso_cx", "Unit Cell Size X", 1.5, "mm")
                yield
                self.add_input(layout, "aniso_cy", "Unit Cell Size Y", 1.0, "mm")
                yield
                self.add_input(layout, "aniso_cz", "Unit Cell Size Z", 0.5, "mm")
                yield

            elif mode == "Graded":
                self._add_graded_mode_selector(layout)
                yield
                hdr = QHBoxLayout()
                yield
                hdr.setContentsMargins(0, 4, 0, 0)
                hdr.setSpacing(3)
                hdr.addSpacing(27)
                yield
                for lbl in ["Start", "End"]:
                    h = QLabel(lbl)
                    h.setStyleSheet("font-size: 10px; color: #2F2414; font-weight: 600;")
                    h.setFixedWidth(46)
                    h.setAlignment(Qt.AlignCenter)
                    hdr.addWidget(h)
                yield
                hdr.addStretch()
                layout.addLayout(hdr)
                yield
                self.app._graded_unit_labels = []
                for axis_lbl, ks_key, ke_key in [
                    ("X", "gr_xs", "gr_xe"),
                    ("Y", "gr_ys", "gr_ye"),
                    ("Z", "gr_zs", "gr_ze"),
                ]:
                    row = QHBoxLayout()
                    row.setContentsMargins(0, 2, 0, 2)
                    row.setSpacing(3)
                    al = QLabel(axis_lbl)
                    al.setFixedWidth(24)
                    al.setStyleSheet("font-size: 10px; font-weight: 600; color: #1E3018;")
                    row.addWidget(al)
                    for key, default in [(ks_key, 0.5), (ke_key, 2.0)]:
                        field = QLineEdit(str(default))
                        field.setAlignment(Qt.AlignCenter)
                        v = QDoubleValidator()
                        v.setLocale(QLocale(QLocale.C))
                        field.setValidator(v)
                        field.setFixedSize(46, 22)
                        self.app.inputs[key] = field
                        self.app.input_meta[key] = {"label": None, "unit": None, "base_text": key}
                        row.addWidget(field)
                    unit_lbl = QLabel("mm")
                    unit_lbl.setFixedWidth(26)
                    unit_lbl.setStyleSheet("font-size: 10px; color: #1E3018;")
                    self.app._graded_unit_labels.append(unit_lbl)
                    row.addWidget(unit_lbl)
                    if axis_lbl == "X":
                        dens_label = QLabel("Relative Density")
                        dens_label.setFixedWidth(88)
                        dens_label.setStyleSheet("font-size: 10px; font-weight: 600; color: #1E3018;")
                        row.addSpacing(8)
                        row.addWidget(dens_label)
                        dens_field = QLineEdit("30")
                        dens_field.setAlignment(Qt.AlignCenter)
                        dens_validator = QDoubleValidator()
                        dens_validator.setLocale(QLocale(QLocale.C))
                        dens_field.setValidator(dens_validator)
                        dens_field.setFixedSize(46, 22)
                        dens_field.setStyleSheet(self.app._global_line_edit_style())
                        self.app.inputs["gr_dens"] = dens_field
                        self.app.input_meta["gr_dens"] = {"label": dens_label, "unit": None, "base_text": "Relative Density"}
                        row.addWidget(dens_field)
                        dens_unit = QLabel("%")
                        dens_unit.setFixedWidth(20)
                        dens_unit.setStyleSheet("font-size: 10px; color: #1E3018;")
                        self.app.input_meta["gr_dens"]["unit"] = dens_unit
                        row.addWidget(dens_unit)
                    row.addStretch()
                    layout.addLayout(row)
                yield
                self._on_graded_mode_changed(getattr(self.app, "graded_mode_value", "mm"))
                yield

            elif mode == "Shift":
                self._add_density_mode_input(layout, "Shift", "Shift_dens", "Relative Density")
                yield
                self.add_input(layout, "Shift_cell", "Unit Cell Size", 1, "mm")
                yield
                self._connect_density_thickness_dependencies("Shift")
                yield
                self.add_input(layout, "shift_axis", "Shift Axis", is_dropdown=True, combo_items=AXES_ITEMS, wide=196)
                yield
                self.add_input(layout, "shift_angle", "Shift Angle", 45, "deg")
                yield

            elif mode == WALL_LAYERS_MODE:
                self._add_density_mode_input(layout, mode, "Wall Layers_dens", "Relative Density")
                yield
                result = QLabel("Generated Thickness: -")
                yield
                result.setProperty("role", "subtle")
                yield
                result.hide()
                yield
                self.add_input(layout, "Wall Layers_cell", "Unit Cell Size", 1, "mm")
                yield
                self._connect_density_thickness_dependencies(mode)
                yield
                self.add_input(layout, f"{mode}{CENTER_GAP_INPUT_SUFFIX}", "Gap", CENTER_GAP_DEFAULT_MM, "mm")
                yield

            elif mode == "Hierarchic":
                self.add_input(layout, "hi_dens", "Relative Density", 30, "%")
                yield
                self.add_input(layout, "hi_c1", "Primary Cell Size", 2.0, "mm")
                yield
                self.add_input(layout, "hi_c2", "Secondary Cell Size", 0.5, "mm")
                yield
                self.add_input(layout, "hi_family2", "Secondary Family", is_dropdown=True, combo_items=["TPMS", TRUSS_LATTICE_LABEL, "Porous"], wide=196)
                yield
                self.add_input(layout, "hi_type2", "Secondary Structure", is_dropdown=True, combo_items=self._items_for_mode("Hierarchic"), wide=196)
                yield
                self.add_input(layout, "hi_blend", "Blend Strength", 0.35, "0-1")
                yield
                family_combo = self.app.inputs["hi_family2"]
                lattice_combo = self.app.inputs["hi_type2"]
                family_combo.setCurrentText(self._family_label_from_key(self._family_for_mode("Hierarchic")))
                yield

                def _on_secondary_family_change(text):
                    current = lattice_combo.currentText()
                    lattice_combo.blockSignals(True)
                    lattice_combo.clear()
                    lattice_combo.addItems(self._hierarchic_secondary_items())
                    idx = lattice_combo.findText(current)
                    lattice_combo.setCurrentIndex(idx if idx >= 0 else 0)
                    lattice_combo.blockSignals(False)

                family_combo.currentTextChanged.connect(_on_secondary_family_change)
                _on_secondary_family_change(family_combo.currentText())
                yield

        def _add_wall_layers_fields(self, layout) -> None:
            """Add Wall Layers mode parameters and layer controls."""
            self.add_input(layout, "Wall Layers_dens", "Relative Density", 30, "%")
            self.add_input(layout, "Wall Layers_cell", "Unit Cell Size", 1, "mm")
            self._attach_wall_lock("Wall Layers_dens", WALL_LAYERS_LOCK_DENSITY_SUFFIX)
            self._attach_wall_lock("Wall Layers_cell", WALL_LAYERS_LOCK_CELL_SUFFIX)
            layout.addWidget(self._create_wall_layer_row())
            self._connect_wall_param_coupling()

        def _attach_wall_lock(self, field_key: str, lock_suffix: str) -> None:
            """Insert a lock toggle next to an existing coupled-parameter field."""
            meta = self.app.input_meta.get(field_key)
            if meta is None or meta.get("row") is None:
                return
            row_layout = meta["row"].layout()
            if row_layout is None:
                return
            lock = self._wall_lock_button(lock_suffix, self.app.inputs.get(field_key))
            row_layout.insertWidget(max(row_layout.count() - 1, 0), lock)

        def _create_wall_layer_row(self) -> QWidget:
            """Create the compact wall-layer material control row."""
            row_widget, layout, row = self._wall_layer_layouts()
            thickness = self._wall_layer_input(WALL_LAYERS_DEFAULT_THICKNESS)
            gap = self._wall_layer_input(WALL_LAYERS_DEFAULT_GAP)
            count = self._wall_layer_count_input(WALL_LAYERS_DEFAULT_COUNT)
            total = self._wall_layer_total_result()
            thickness_lock = self._wall_lock_button(WALL_LAYERS_LOCK_THICKNESS_SUFFIX, thickness)
            count_lock = self._wall_lock_button(WALL_LAYERS_LOCK_COUNT_SUFFIX, count)
            self._register_wall_layer_inputs(row_widget, thickness, gap, count)
            self.app.wall_layer_total_result = total
            self._fill_wall_layer_row(row, thickness, thickness_lock, gap, count, count_lock)
            self._connect_wall_total_result(thickness, gap, count, total)
            layout.addWidget(total)
            return row_widget

        def _wall_layer_layouts(self) -> tuple[QWidget, QVBoxLayout, QHBoxLayout]:
            """Create stacked control and result layouts for Wall Layers."""
            widget = QWidget()
            layout = QVBoxLayout(widget)
            row = QHBoxLayout()
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(4)
            row.setSpacing(4)
            layout.addLayout(row)
            return widget, layout, row

        def _wall_layer_total_result(self) -> QLabel:
            """Create the non-editable total-thickness result."""
            result = QLabel()
            result.setObjectName("WallLayerTotalResult")
            result.setToolTip("Layers x thickness + gaps between adjacent layers.")
            return result

        def _wall_layer_count_input(self, default_value: int) -> QLineEdit:
            """Create the integer layer-count field for Wall Layers."""
            field = QLineEdit(str(default_value))
            field.setAlignment(Qt.AlignLeft)
            validator = QIntValidator(1, WALL_LAYERS_MAX_COUNT)
            validator.setLocale(QLocale(QLocale.C))
            field.setValidator(validator)
            field.setMinimumWidth(self._numeric_input_width_px())
            field.setMaximumWidth(self._numeric_input_width_px())
            field.setStyleSheet(self.app._global_line_edit_style())
            return field

        def _wall_layer_input(self, default_value: float) -> QLineEdit:
            """Create a millimeter thickness field for Wall Layers."""
            field = QLineEdit(str(default_value))
            field.setAlignment(Qt.AlignLeft)
            validator = QDoubleValidator(0.01, 99999.9, 3)
            validator.setLocale(QLocale(QLocale.C))
            field.setValidator(validator)
            field.setMinimumWidth(self._numeric_input_width_px())
            field.setMaximumWidth(self._numeric_input_width_px())
            field.setStyleSheet(self.app._global_line_edit_style())
            return field

        def _register_wall_layer_inputs(self, row_widget, thickness, gap, count) -> None:
            """Register Wall Layers widgets under the keys read by generation."""
            self.app.inputs[f"{WALL_LAYERS_MODE}{WALL_LAYERS_THICKNESS_SUFFIX}"] = thickness
            self.app.inputs[f"{WALL_LAYERS_MODE}{WALL_LAYERS_GAP_SUFFIX}"] = gap
            self.app.inputs[f"{WALL_LAYERS_MODE}{WALL_LAYERS_COUNT_SUFFIX}"] = count
            self._register_wall_layer_meta(row_widget)

        def _register_wall_layer_meta(self, row_widget) -> None:
            """Register metadata for left-panel persistence and measurement."""
            for key, text in self._wall_layer_meta_items():
                self.app.input_meta[key] = {"label": None, "unit": None, "base_text": text, "row": row_widget}

        def _wall_layer_meta_items(self) -> tuple[tuple[str, str], ...]:
            """Return Wall Layers metadata keys and display names."""
            return (
                (f"{WALL_LAYERS_MODE}{WALL_LAYERS_THICKNESS_SUFFIX}", "Thickness"),
                (f"{WALL_LAYERS_MODE}{WALL_LAYERS_GAP_SUFFIX}", "Gap"),
                (f"{WALL_LAYERS_MODE}{WALL_LAYERS_COUNT_SUFFIX}", "Layers"),
            )

        def _fill_wall_layer_row(self, row, thickness, thickness_lock, gap, count, count_lock) -> None:
            """Place the compact Wall Layers controls on one row."""
            row.addWidget(QLabel("Thickness"))
            row.addWidget(thickness)
            row.addWidget(QLabel("mm"))
            row.addWidget(thickness_lock)
            row.addWidget(QLabel("Gap"))
            row.addWidget(gap)
            row.addWidget(QLabel("mm"))
            row.addWidget(QLabel("Layers"))
            row.addWidget(count)
            row.addWidget(count_lock)
            row.addStretch()

        def _connect_wall_total_result(self, thickness, gap, count, result) -> None:
            """Keep the total-thickness result synchronized with its inputs."""
            def update() -> None:
                self._update_wall_total_result(thickness, gap, count, result)

            thickness.textChanged.connect(lambda _text: update())
            gap.textChanged.connect(lambda _text: update())
            count.textChanged.connect(lambda _text: update())
            update()

        def _update_wall_total_result(self, thickness, gap, count, result) -> None:
            """Render the nominal occupied span as a result, not an input."""
            try:
                total = wall_layer_span(float(thickness.text()), float(gap.text()), int(count.text()))
            except ValueError:
                result.setText("Total Thickness: -")
                return
            result.setText(f"Total Thickness: {total:.3g} mm")

        # ── Reactive parameter coupling (density ⇄ thickness ⇄ cell) ─────────
        def _connect_density_thickness_dependencies(self, mode: str) -> None:
            """Update the paired value after cell or structure changes."""
            cell = self.app.inputs.get(f"{mode}_cell")
            structure = self.app.inputs.get(f"{mode}_type")
            if cell is not None:
                cell.editingFinished.connect(lambda m=mode: self._recompute_density_thickness_pair(m))
            if structure is not None:
                structure.currentTextChanged.connect(lambda _text, m=mode: self._recompute_density_thickness_pair(m))

        def _recompute_density_thickness_pair(self, mode: str, source: str | None = None) -> None:
            """Recompute density or thickness from the edited paired input."""
            widgets = self._density_thickness_pair_widgets(mode)
            values = self._density_thickness_pair_values(widgets)
            if values is None:
                return
            source = source or self._density_thickness_source(widgets)
            structure = widgets.get("structure")
            if structure is None:
                return
            family = "lattice" if getattr(self.app, "current_main_tab", "tpms") == "lattice" else "tpms"
            name = structure.currentText()
            widgets[DENSITY_SOURCE].setProperty(DENSITY_THICKNESS_SOURCE_PROPERTY, source)
            for key in (DENSITY_SOURCE, THICKNESS_SOURCE):
                widgets[key].setProperty("calculating", False)
                widgets[key].setToolTip("")
            target = widgets[DENSITY_SOURCE if source == THICKNESS_SOURCE else THICKNESS_SOURCE]
            target.setProperty("calculating", True)
            target.setToolTip("Calculating...")

            def commit(calibration):
                if not all(isValid(widget) for widget in widgets.values() if widget is not None):
                    return
                target.setProperty("calculating", False)
                target.setToolTip("")
                if values == self._density_thickness_pair_values(widgets) and name == structure.currentText():
                    self._write_density_thickness_pair(widgets, calibration, values, source)

            def failed(reason):
                if not isValid(target):
                    return
                target.setProperty("calculating", False)
                target.setToolTip(str(reason))
                self.app.status.setText(f"Calibration failed: {reason}")

            self.app.submit_background(
                f"calibration:{mode}", lambda cancelled: run_calibration_task(lambda: build_calibration(family, name), cancelled), commit, failed,
                cancellable=True,
                status="Calculating density/thickness...",
            )

        def _density_thickness_pair_widgets(self, mode: str) -> dict:
            """Return widgets participating in a standard paired control."""
            return {
                DENSITY_SOURCE: self.app.inputs.get(f"{mode}_dens"),
                THICKNESS_SOURCE: self.app.inputs.get(f"{mode}{DENSITY_THICKNESS_INPUT_SUFFIX}"),
                _WALL_CELL: self.app.inputs.get(f"{mode}_cell"),
                "structure": self.app.inputs.get(f"{mode}_type"),
            }

        @staticmethod
        def _density_thickness_pair_values(widgets: dict) -> dict | None:
            """Parse paired input values, returning none while an edit is incomplete."""
            if any(widgets.get(key) is None for key in (DENSITY_SOURCE, THICKNESS_SOURCE, _WALL_CELL)):
                return None
            try:
                return {key: float(widgets[key].text()) for key in (DENSITY_SOURCE, THICKNESS_SOURCE, _WALL_CELL)}
            except ValueError:
                return None

        def _density_thickness_calibration(self, widgets: dict):
            """Build the selected structure's cached conversion calibration."""
            structure = widgets.get("structure")
            if structure is None:
                return None
            family = "lattice" if getattr(self.app, "current_main_tab", "tpms") == "lattice" else "tpms"
            try:
                return build_calibration(family, structure.currentText())
            except (KeyError, TypeError, ValueError):
                return None

        @staticmethod
        def _density_thickness_source(widgets: dict) -> str:
            source = widgets[DENSITY_SOURCE].property(DENSITY_THICKNESS_SOURCE_PROPERTY)
            return THICKNESS_SOURCE if source == THICKNESS_SOURCE else DENSITY_SOURCE

        def _write_density_thickness_pair(self, widgets, calibration, values, source: str) -> None:
            """Write the dependent paired value without triggering another edit."""
            density = widgets[DENSITY_SOURCE]
            density.setProperty(DENSITY_THICKNESS_SOURCE_PROPERTY, source)
            if source == THICKNESS_SOURCE:
                value = calibration.thickness_to_density(values[THICKNESS_SOURCE], values[_WALL_CELL])
                density.setText(f"{value:.3g}")
                return
            value = calibration.density_to_thickness(values[DENSITY_SOURCE], values[_WALL_CELL])
            widgets[THICKNESS_SOURCE].setText(f"{value:.3g}")

        def _wall_lock_button(self, lock_suffix: str, target) -> QPushButton:
            """Create a checkable lock toggle bound to a coupled-parameter field."""
            button = QPushButton("\U0001F513")
            button.setCheckable(True)
            button.setFixedSize(24, 24)
            button.setToolTip("Lock this value so it is not auto-recomputed.")
            button.toggled.connect(lambda checked, b=button, t=target: self._on_wall_lock_toggled(b, t, checked))
            self.app.inputs[f"{WALL_LAYERS_MODE}{lock_suffix}"] = button
            return button

        def _on_wall_lock_toggled(self, button, target, checked: bool) -> None:
            button.setText("\U0001F512" if checked else "\U0001F513")
            if target is not None and hasattr(target, "setReadOnly"):
                target.setReadOnly(bool(checked))

        def _wall_lock_state(self, lock_suffix: str) -> bool:
            widget = self.app.inputs.get(f"{WALL_LAYERS_MODE}{lock_suffix}")
            return bool(widget is not None and widget.isChecked())

        def _connect_wall_param_coupling(self) -> None:
            """Recompute unlocked dependents when a coupled field is edited."""
            self.app._wall_param_committed = {}
            bindings = (
                ("Wall Layers_dens", _WALL_DENSITY),
                (f"{WALL_LAYERS_MODE}{WALL_LAYERS_THICKNESS_SUFFIX}", _WALL_THICKNESS),
                ("Wall Layers_cell", _WALL_CELL),
                (f"{WALL_LAYERS_MODE}{WALL_LAYERS_COUNT_SUFFIX}", _WALL_COUNT),
            )
            for key, param in bindings:
                widget = self.app.inputs.get(key)
                if widget is not None and hasattr(widget, "editingFinished"):
                    widget.editingFinished.connect(lambda p=param: self._recompute_wall_params(p))
            self._capture_wall_committed()

        def _wall_param_widgets(self) -> dict:
            return {
                _WALL_DENSITY: self.app.inputs.get("Wall Layers_dens"),
                _WALL_THICKNESS: self.app.inputs.get(f"{WALL_LAYERS_MODE}{WALL_LAYERS_THICKNESS_SUFFIX}"),
                _WALL_CELL: self.app.inputs.get("Wall Layers_cell"),
                _WALL_COUNT: self.app.inputs.get(f"{WALL_LAYERS_MODE}{WALL_LAYERS_COUNT_SUFFIX}"),
            }

        def _capture_wall_committed(self) -> None:
            committed = {}
            for param, widget in self._wall_param_widgets().items():
                if widget is not None:
                    committed[param] = widget.text()
            self.app._wall_param_committed = committed

        def _recompute_wall_params(self, edited_key: str) -> None:
            if getattr(self.app, "_wall_param_sync_active", False):
                return
            widgets = self._wall_param_widgets()
            type_widget = self.app.inputs.get("Wall Layers_type")
            if type_widget is None or any(w is None for w in widgets.values()):
                return
            try:
                values = {
                    _WALL_DENSITY: float(widgets[_WALL_DENSITY].text()),
                    _WALL_THICKNESS: float(widgets[_WALL_THICKNESS].text()),
                    _WALL_CELL: float(widgets[_WALL_CELL].text()),
                    _WALL_COUNT: float(widgets[_WALL_COUNT].text() or 1),
                }
            except ValueError:
                return
            locks = {
                _WALL_DENSITY: self._wall_lock_state(WALL_LAYERS_LOCK_DENSITY_SUFFIX),
                _WALL_THICKNESS: self._wall_lock_state(WALL_LAYERS_LOCK_THICKNESS_SUFFIX),
                _WALL_CELL: self._wall_lock_state(WALL_LAYERS_LOCK_CELL_SUFFIX),
                _WALL_COUNT: self._wall_lock_state(WALL_LAYERS_LOCK_COUNT_SUFFIX),
            }
            family = "lattice" if getattr(self.app, "current_main_tab", "tpms") == "lattice" else "tpms"
            name = type_widget.currentText()
            for widget in widgets.values():
                widget.setProperty("calculating", True)
                widget.setToolTip("Calculating...")

            def compute():
                return _solve_wall_params(build_calibration(family, name), values, locks, edited_key)

            def finish(result):
                if not all(isValid(widget) for widget in widgets.values()):
                    return
                for widget in widgets.values():
                    widget.setProperty("calculating", False)
                    widget.setToolTip("")
                if name != type_widget.currentText():
                    return
                if any(widget.text() != snapshot[param] for param, widget in widgets.items()):
                    return
                if result.conflict:
                    self._revert_wall_param(edited_key, widgets)
                    return
                self._write_wall_changes(result.changes, widgets)
                self._capture_wall_committed()

            def failed(reason):
                if not all(isValid(widget) for widget in widgets.values()):
                    return
                for widget in widgets.values():
                    widget.setProperty("calculating", False)
                    widget.setToolTip(str(reason))
                self.app.status.setText(f"Calibration failed: {reason}")

            snapshot = {param: widget.text() for param, widget in widgets.items()}
            self.app.submit_background("calibration:Wall Layers", lambda cancelled: run_calibration_task(compute, cancelled), finish, failed,
                                       cancellable=True,
                                       status="Calculating density/thickness...")

        def _write_wall_changes(self, changes: dict, widgets: dict) -> None:
            self.app._wall_param_sync_active = True
            try:
                for param, value in changes.items():
                    widget = widgets.get(param)
                    if widget is None:
                        continue
                    widget.setText(str(int(round(value))) if param == _WALL_COUNT else f"{value:.3g}")
            finally:
                self.app._wall_param_sync_active = False

        def _revert_wall_param(self, edited_key: str, widgets: dict) -> None:
            committed = getattr(self.app, "_wall_param_committed", {})
            widget = widgets.get(edited_key)
            if widget is not None and edited_key in committed:
                self.app._wall_param_sync_active = True
                try:
                    widget.setText(committed[edited_key])
                finally:
                    self.app._wall_param_sync_active = False

        def add_input(self, layout, key, label_text, default_val="", unit_text="", is_dropdown=False, combo_items=None, wide=False):
            from ui_components.gui_slices import drain_slices

            drain_slices(self.add_input_steps(layout, key, label_text, default_val, unit_text, is_dropdown, combo_items, wide))

        def add_input_steps(self, layout, key, label_text, default_val="", unit_text="", is_dropdown=False, combo_items=None, wide=False):
            row_widget = QWidget(layout.parentWidget())
            row = QHBoxLayout(row_widget)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(self._form_row_spacing_px())
            label = QLabel(label_text, row_widget)
            label_width = self._form_label_min_width_px()
            label.setProperty(FORM_LABEL_MIN_WIDTH, label_width)
            label.setMinimumWidth(label_width)

            if is_dropdown:
                widget = QComboBox(row_widget)
                widget.addItems(combo_items or [])
                widget.setCurrentText(str(default_val))
                apply_structure_item_tooltips(widget)
                combo_width = self._combo_width_px()
                widget.setMinimumWidth(combo_width)
                widget.setMaximumWidth(combo_width)
                widget.setStyleSheet(self._combo_style())
                yield
                view = widget.view()
                view.setStyleSheet(
                    "background-color: #FFFFFF !important; color: #1F1F1F !important; "
                    f"background: #FFFFFF !important; font-size: {self._input_text_font_px()}px;"
                )
                pal = view.palette()
                pal.setColor(QPalette.Base, QColor("#FFFFFF"))
                pal.setColor(QPalette.Text, QColor("#1F1F1F"))
                view.setPalette(pal)
                if hasattr(view, "viewport") and view.viewport():
                    view.viewport().setStyleSheet("background: #FFFFFF !important;")
            else:
                widget = QLineEdit(str(default_val), row_widget)
                widget.setAlignment(Qt.AlignLeft)
                widget.setValidator(self._numeric_input_validator(key, unit_text))
                widget.setMinimumWidth(self._numeric_input_width_px())
                widget.setMaximumWidth(self._numeric_input_width_px())
                widget.setMinimumHeight(20)
                widget.setMaximumHeight(20)
                widget.setStyleSheet(self.app._global_line_edit_style())

            yield
            self.app.inputs[key] = widget
            self.app.input_meta[key] = {"label": label, "unit": None, "base_text": label_text, "row": row_widget}
            unit_label = self._mesh_unit_combo(key, unit_text)
            if unit_label is None:
                unit_label = QLabel(unit_text, row_widget)
                unit_label.setMinimumWidth(24)
            self.app.input_meta[key]["unit"] = unit_label
            auto_button = self._mesh_auto_button(key, unit_text)

            row.addWidget(label)
            row.addWidget(widget)
            yield
            row.addWidget(unit_label)
            if auto_button is not None:
                row.addWidget(auto_button)
            row.addStretch()
            layout.addWidget(row_widget)
            yield
            if auto_button is not None:
                self._connect_auto_mesh_dimensions(key)
                self._refresh_auto_mesh_value(key)
            if key.endswith("_lz"):
                yield from self._add_z_origin_selector_steps(layout, key[:-3])

        def _add_z_origin_input(self, layout, dimension_key: str) -> None:
            """Add the shared Z-range selector after a sample-height input."""
            if not dimension_key.endswith("_lz"):
                return
            self._add_z_origin_selector(layout, dimension_key[:-3])

        def _add_z_origin_selector(self, layout, mode: str) -> None:
            from ui_components.gui_slices import drain_slices

            drain_slices(self._add_z_origin_selector_steps(layout, mode))

        def _add_z_origin_selector_steps(self, layout, mode: str) -> None:
            """Add one shared Z-range selector for a generation mode."""
            key = z_origin_input_key(mode)
            if key in self.app.inputs:
                return
            yield from self.add_input_steps(
                layout, key, Z_ORIGIN_LABEL,
                Z_ORIGIN_POSITIVE_LABEL, is_dropdown=True,
                combo_items=list(Z_ORIGIN_OPTIONS), wide=196,
            )
            self.app.inputs[key].setToolTip(Z_ORIGIN_TOOLTIP)

        def _numeric_input_validator(self, key: str, unit_text: str) -> QDoubleValidator:
            if self._is_multiple_spacing_input(key):
                return self._signed_numeric_validator()
            if self._is_mesh_spacing_input(key, unit_text):
                return self._mesh_spacing_validator("mm")
            return self._signed_numeric_validator()

        def _signed_numeric_validator(self) -> QDoubleValidator:
            validator = QDoubleValidator()
            validator.setLocale(QLocale(QLocale.C))
            return validator

        def _mesh_spacing_validator(self, unit: str) -> QDoubleValidator:
            minimum, maximum = mesh_spacing_unit_range(unit)
            validator = QDoubleValidator(minimum, maximum, MESH_SPACING_INPUT_DECIMALS)
            validator.setLocale(QLocale(QLocale.C))
            return validator

        @staticmethod
        def _is_mesh_spacing_input(key: str, unit_text: str) -> bool:
            return str(key).endswith("_mesh") and unit_text == "mm"

        @staticmethod
        def _is_multiple_spacing_input(key: str) -> bool:
            return key == MULTIPLE_SPACING_INPUT_KEY

        def _mesh_unit_combo(self, key: str, unit_text: str):
            if not self._is_mesh_spacing_input(key, unit_text):
                return None
            from services.mesh_spacing import mesh_spacing_unit_items

            combo = QComboBox()
            combo.setProperty(MESH_UNIT_COMBO_COMPACT_PROPERTY, True)
            combo.addItems(list(mesh_spacing_unit_items()))
            combo.setCurrentText("mm")
            combo.setProperty("previous_unit", "mm")
            combo.currentTextChanged.connect(lambda _text, k=key, c=combo: self._on_mesh_unit_changed(k, c))
            combo.setFixedWidth(MESH_UNIT_COMBO_WIDTH)
            combo.setStyleSheet(
                "QComboBox { background: #FFFFFF; color: #18212F; border: 1px solid #D1D9E6; "
                "border-radius: 4px; padding: 0px 0px 0px 2px; }"
                "QComboBox::drop-down { width: 0px; border: none; background: transparent; }"
            )
            return combo

        def _mesh_auto_button(self, key: str, unit_text: str):
            if not self._is_mesh_spacing_input(key, unit_text):
                return None
            button = QPushButton("Auto")
            button.setCheckable(True)
            button.setChecked(True)
            button.setFixedSize(44, 20)
            button.toggled.connect(lambda checked, k=key: self._on_mesh_auto_toggled(k, checked))
            self.app.input_meta[key]["auto"] = button
            self._apply_mesh_auto_state(key, True)
            return button

        def _on_mesh_auto_toggled(self, key: str, checked: bool) -> None:
            self._apply_mesh_auto_state(key, checked)
            self._refresh_auto_mesh_value(key)
            self._sync_sticky_mesh_if_current(key)

        def _apply_mesh_auto_state(self, key: str, checked: bool) -> None:
            widget = self.app.inputs.get(key)
            button = self.app.input_meta.get(key, {}).get("auto")
            if widget is not None:
                widget.setEnabled(not checked)
            if button is not None:
                button.setStyleSheet(self._mesh_auto_style(checked))

        def _mesh_auto_style(self, checked: bool) -> str:
            color = C_BTN_RED if checked else C_BTN_GREEN
            return (
                f"QPushButton {{ background: {color}; color: white; border: none; "
                "border-radius: 4px; font-weight: 700; padding: 0px; }}"
            )

        def _connect_auto_mesh_dimensions(self, key: str) -> None:
            for dependency_key in self.app._auto_mesh_dependency_keys(key):
                widget = self.app.inputs.get(dependency_key)
                if widget is not None and hasattr(widget, "textChanged"):
                    widget.textChanged.connect(lambda _text, k=key: self._refresh_auto_mesh_value(k))

        def _refresh_auto_mesh_value(self, key: str) -> None:
            if not self._is_auto_mesh_enabled(key):
                return
            self.app._set_mesh_value_mm(key, self.app._auto_mesh_spacing_for_key(key))

        def _sync_sticky_mesh_if_current(self, key: str) -> None:
            if key == f"{getattr(self.app, 'current_mode', '')}_mesh" and hasattr(self.app, "_sync_sticky_mesh_control"):
                self.app._sync_sticky_mesh_control()

        def _auto_mesh_text(self, key: str) -> str:
            return f"{self.app._auto_mesh_spacing_for_key(key):.4g}"

        def _is_auto_mesh_enabled(self, key: str) -> bool:
            button = self.app.input_meta.get(key, {}).get("auto")
            return bool(button is not None and button.isChecked())

        def _on_mesh_unit_changed(self, key: str, combo: QComboBox) -> None:
            self._apply_mesh_validator(key, combo.currentText())
            self.app._on_mesh_unit_changed(key, combo)

        def _apply_mesh_validator(self, key: str, unit: str) -> None:
            widget = self.app.inputs.get(key)
            if widget is None or not hasattr(widget, "setValidator"):
                return
            widget.setValidator(self._mesh_spacing_validator(unit))

        def _replace_combo_items(self, combo, items, preferred_item=None):
            current = canonical_structure_item(preferred_item or combo.currentText())
            unchanged = combo.count() == len(items) and all(
                combo.itemText(index) == item for index, item in enumerate(items)
            )
            blocked = combo.blockSignals(True)
            try:
                if not unchanged:
                    combo.clear()
                    combo.addItems(items)
                if not unchanged or not combo.property("structure_tooltip_bound"):
                    apply_structure_item_tooltips(combo)
                idx = combo.findText(current)
                target = idx if idx >= 0 else 0
                if combo.currentIndex() != target:
                    combo.setCurrentIndex(target)
            finally:
                combo.blockSignals(blocked)

        def _replace_mode_structure_items(self, mode: str, preferred_item=None) -> None:
            combo = self.app.inputs.get(f"{mode}_type")
            if combo is None:
                return
            items = items_with_equation_choice(self._items_for_mode(mode))
            self._replace_combo_items(combo, items, preferred_item)
            is_tpms = self._family_for_mode(mode) == "tpms"
            combo.setProperty(TPMS_STRUCTURE_DROPDOWN_PROPERTY, is_tpms)
            combo.setFixedWidth(TPMS_STRUCTURE_DROPDOWN_WIDTH if is_tpms else self._combo_width_px())
            unit = self.app.input_meta.get(f"{mode}_type", {}).get("unit")
            if unit is not None:
                unit.setVisible(not is_tpms)
            meta = self.app.page_meta.get(mode, {})
            group = meta.get("section_titles", {}).get("custom")
            sync_structure_equation_editor(combo.currentText(), meta.get("custom_editor"), group)

        def _replace_region_structure_items(self, region: dict, family: str, preferred_item=None) -> None:
            items = items_with_equation_choice(self._fusion_items_for_family(family))
            self._replace_combo_items(region["tpms"], items, preferred_item)
            sync_structure_equation_editor(
                region["tpms"].currentText(),
                region["eq"],
                variant=region.get(LATTICE_VARIANT_KEY),
            )

        def refresh_lattice_family_ui(self):
            """Refresh controls while preserving valid explicit selections."""
            from ui_components.gui_slices import drain_slices

            drain_slices(self.refresh_lattice_family_ui_steps())

        def refresh_lattice_family_ui_steps(self, *, active_only=False):
            """Refresh controls while preserving valid explicit selections."""
            standard = ["Normal", "Gradient", "Anisotropic", "Graded", "Shift", "Hierarchic", "Wall Layers"]
            modes = [mode for mode in standard if not active_only or mode == self.app.current_mode]
            for mode in modes:
                self._refresh_family_specific_controls(mode)
                self._replace_mode_structure_items(mode)
                yield
            secondary = self.app.inputs.get("hi_type2")
            if secondary is not None and (not active_only or self.app.current_mode == "Hierarchic"):
                self._replace_combo_items(secondary, self._hierarchic_secondary_items())
                yield
            for mode_name in ("Hybrid", *FUSION_WORKSPACE_MODES):
                if active_only and mode_name != self.app.current_mode:
                    continue
                state = self.app.sequential_pages[mode_name]
                for region in state.structures:
                    if mode_name == "Hybrid":
                        family = self._family_for_mode("Hybrid")
                        region["family"].blockSignals(True)
                        region["family"].setCurrentText(self._family_label_from_key(family))
                        region["family"].blockSignals(False)
                    else:
                        family = self._family_key_from_text(region["family"].currentText())
                    self._replace_region_structure_items(region, family)
                    yield
            for mode in modes:
                box = self.app.page_meta.get(mode, {}).get("equation_box")
                if box is not None:
                    self._set_equation_text(box, self._mode_equation_text(mode))
                    yield
            hybrid_box = self.app.page_meta.get("Hybrid", {}).get("equation_box")
            if hybrid_box is not None and (not active_only or self.app.current_mode == "Hybrid"):
                self._set_equation_text(hybrid_box, self._hybrid_equation_text())
                yield
            for mode_name in FUSION_WORKSPACE_MODES:
                if active_only and mode_name != self.app.current_mode:
                    continue
                fusion_box = self.app.page_meta.get(mode_name, {}).get("equation_box")
                if fusion_box is not None:
                    self._set_equation_text(fusion_box, self._sequential_equation_text(mode_name))
                    yield

        def reset_tpms_mode_selection(self, mode: str) -> None:
            """Reset one newly restored TPMS page to the shared Gyroid default."""
            self._replace_mode_structure_items(mode, DEFAULT_TPMS_ITEM)
            if mode == "Hierarchic":
                secondary = self.app.inputs.get("hi_type2")
                if secondary is not None:
                    self._replace_combo_items(secondary, self._hierarchic_secondary_items(), DEFAULT_TPMS_ITEM)
            if mode in {HYBRID_MODE, CORE_LAYERS_MODE}:
                self._reset_tpms_sequential_selection(mode)

        def _reset_tpms_sequential_selection(self, mode: str) -> None:
            """Reset TPMS-family cards without changing mixed-family cards."""
            state = self.app.sequential_pages[mode]
            for region in state.structures:
                family = self._family_key_from_text(region["family"].currentText())
                if family == "tpms":
                    self._replace_region_structure_items(region, family, DEFAULT_TPMS_ITEM)

        def _refresh_family_specific_controls(self, mode: str) -> None:
            type_meta = self.app.input_meta.get(f"{mode}_type", {})
            label = type_meta.get("label")
            if label is not None:
                label.setText(self._structure_selector_label(mode))
            variant_row = self.app.input_meta.get(f"{mode}_{LATTICE_VARIANT_KEY}", {}).get("row")
            if variant_row is not None:
                variant_row.setVisible(self._family_for_mode(mode) == "lattice")
            refresh_node_sphere_control(self, mode)
            self._sync_unit_cell_geometry_group(mode)

        def _sync_unit_cell_geometry_group(self, mode: str) -> None:
            from ui_components.gui_slices import drain_slices

            drain_slices(self._sync_unit_cell_geometry_group_steps(mode))

        def _sync_unit_cell_geometry_group_steps(self, mode):
            if self._family_for_mode(mode) == "lattice":
                yield from self._add_unit_cell_geometry_group_steps(mode)
            else:
                self._remove_unit_cell_geometry_group(mode)

        def _add_unit_cell_geometry_group(self, mode: str) -> None:
            from ui_components.gui_slices import drain_slices

            drain_slices(self._add_unit_cell_geometry_group_steps(mode))

        def _add_unit_cell_geometry_group_steps(self, mode):
            from ui_components.unit_cell_geometry_controls import create_unit_cell_geometry_group_steps

            geometry = self.app.page_meta.get(mode, {}).get("unit_cell_geometry")
            if not geometry or geometry.get("group") is not None:
                return
            geometry["group"] = _UNIT_CELL_GROUP_BUILDING
            layout = geometry["layout"]
            group = yield from create_unit_cell_geometry_group_steps(self, mode, layout.parentWidget())
            group.hide()
            anchor = geometry["before"]
            sample = self.app.page_meta[mode].get("section_titles", {}).get("sample")
            index = layout.indexOf(anchor) + (1 if anchor is sample else 0)
            layout.insertWidget(index, group)
            yield
            geometry["group"] = group
            group.show()
            layout.activate()
            layout.parentWidget().update()

        def _remove_unit_cell_geometry_group(self, mode: str) -> None:
            geometry = self.app.page_meta.get(mode, {}).get("unit_cell_geometry")
            if not geometry or geometry.get("group") is None:
                return
            group = geometry["group"]
            if group is _UNIT_CELL_GROUP_BUILDING:
                return
            geometry["layout"].removeWidget(group)
            group.hide()
            group.deleteLater()
            geometry["group"] = None
            for key in unit_cell_metric_input_keys(mode):
                self.app.inputs.pop(key, None)
                self.app.input_meta.pop(key, None)

        def _add_graded_mode_selector(self, layout):
            mm_btn = QPushButton("Millimeters")
            mm_btn.setCheckable(True)
            mm_btn.setFixedSize(76, 28)
            count_btn = QPushButton("Unit Cell")
            count_btn.setCheckable(True)
            count_btn.setFixedSize(70, 28)

            self.app.graded_mode_buttons = {
                "mm": mm_btn,
                "count": count_btn,
            }
            self.app.graded_mode_value = "mm"

            def set_mode(mode_key):
                if mode_key == "count":
                    mm_btn.setChecked(False)
                    count_btn.setChecked(True)
                    self.app.graded_mode_value = "count"
                else:
                    mm_btn.setChecked(True)
                    count_btn.setChecked(False)
                    self.app.graded_mode_value = "mm"
                self._refresh_graded_mode_buttons()
                self._on_graded_mode_changed(self.app.graded_mode_value)

            mm_btn.clicked.connect(lambda: set_mode("mm"))
            count_btn.clicked.connect(lambda: set_mode("count"))

            button_wrap = QWidget()
            button_row = QHBoxLayout(button_wrap)
            button_row.setContentsMargins(0, 0, 0, 0)
            button_row.setSpacing(3)
            button_row.addSpacing(27)
            button_row.addWidget(mm_btn)
            button_row.addWidget(count_btn)
            button_row.addStretch()

            row_widget = QWidget()
            row = QHBoxLayout(row_widget)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(0)
            row.addWidget(button_wrap)
            row.addStretch()
            layout.addWidget(row_widget)
            self.app.graded_mode_row = row_widget
            set_mode("mm")

        def _refresh_graded_mode_buttons(self):
            buttons = getattr(self.app, "graded_mode_buttons", {})
            font_px = self._input_button_font_px()
            for mode_key, button in buttons.items():
                checked = button.isChecked()
                if checked:
                    button.setStyleSheet(
                        f"QPushButton {{ background: {C_BTN_BLUE}; color: white; font-weight: 700; "
                        f"border-radius: 6px; border: 1px solid rgba(0,0,0,0.08); font-size: {font_px}px; }}"
                    )
                else:
                    button.setStyleSheet(
                        "QPushButton { background: white; color: #3A3424; font-weight: 600; "
                        f"border-radius: 6px; border: 1px solid #CDBE90; font-size: {font_px}px; }}"
                        "QPushButton:hover { border: 1px solid #9A8754; background: #F8F3E3; }"
                    )

        def _make_combo(self, items):
            widget = _NoScrollComboBox()
            widget.addItems(items)
            widget.setMinimumWidth(self._combo_width_px())
            widget.setMaximumWidth(self._combo_width_px())
            widget.setStyleSheet(self._combo_style())
            view = widget.view()
            view.setStyleSheet(
                "background-color: #FFFFFF !important; color: #1F1F1F !important; "
                f"font-size: {self._input_text_font_px()}px;"
            )
            pal = view.palette()
            pal.setColor(QPalette.Base, QColor("#FFFFFF"))
            pal.setColor(QPalette.Text, QColor("#1F1F1F"))
            view.setPalette(pal)
            if hasattr(view, "viewport") and view.viewport():
                view.viewport().setStyleSheet("background: #FFFFFF !important;")
            return widget

        def _on_graded_mode_changed(self, text):
            unit = "cells" if text in {"count", "Unit Cell"} else "mm"
            for lbl in getattr(self.app, "_graded_unit_labels", []):
                lbl.setText(unit)

        def _default_region_name(self, index):
            prefix = "Bolge" if self.app.current_language == "TR" else "Region"
            return f"{prefix} {index}"
