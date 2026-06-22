from PySide6.QtCore import QLocale, Qt
from PySide6.QtGui import QDoubleValidator
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QHBoxLayout, QLabel,
    QLineEdit, QWidget,
)

from localization import PAGE_TITLES
from .button_styles import (
    lattice_variant_button_style,
)
from .button_factory import make_lattice_variant_button
from .parameter_menu_group import create_parameter_menu_group

_SLIDER_MIN = -500   # → -5.00
_SLIDER_MAX = 500    # →  5.00
_SLIDER_SCALE = 100  # integer / scale = float value



class ModePageVariantMixin:
        def _add_hierarchic_secondary_variant_selector(self, layout):
            row_widget = QWidget()
            row = QHBoxLayout(row_widget)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(1)
            label = QLabel("Secondary Form")
            label.setMinimumWidth(108)
            button_wrap = QWidget()
            button_row = QHBoxLayout(button_wrap)
            button_row.setContentsMargins(0, 0, 0, 0)
            button_row.setSpacing(4)
            font_px = self._input_button_font_px()
            strut_btn = make_lattice_variant_button("Strut", True, font_px=font_px, width=58, height=28)
            sheet_btn = make_lattice_variant_button("Sheet", False, font_px=font_px, width=58, height=28)

            variant_combo = QComboBox()
            variant_combo.addItems(["Strut", "Sheet"])
            variant_combo.setMinimumWidth(self._combo_width_px())
            variant_combo.setMaximumWidth(self._combo_width_px())
            variant_combo.setStyleSheet(self._combo_style())
            variant_combo.setVisible(False)
            current_variant = "Strut"
            strut_btn.setChecked(True)

            def _apply_variant_button_styles():
                current_font_px = self._input_button_font_px()
                strut_btn.setStyleSheet(lattice_variant_button_style(strut_btn.isChecked(), current_font_px))
                sheet_btn.setStyleSheet(lattice_variant_button_style(sheet_btn.isChecked(), current_font_px))

            def _set_variant(variant: str):
                variant_combo.blockSignals(True)
                variant_combo.setCurrentText(variant)
                variant_combo.blockSignals(False)
                strut_btn.setChecked(variant == "Strut")
                sheet_btn.setChecked(variant == "Sheet")
                _apply_variant_button_styles()
                secondary_combo = self.app.inputs.get("hi_type2")
                if secondary_combo is not None:
                    self._replace_combo_items(secondary_combo, self._hierarchic_secondary_items())

            strut_btn.clicked.connect(lambda: _set_variant("Strut"))
            sheet_btn.clicked.connect(lambda: _set_variant("Sheet"))
            variant_combo.currentTextChanged.connect(_set_variant)
            _set_variant(current_variant)

            button_row.addWidget(strut_btn)
            button_row.addWidget(sheet_btn)

            self.app.inputs["hi_variant2"] = variant_combo
            self.app.input_meta["hi_variant2"] = {
                "label": label,
                "unit": None,
                "base_text": "Secondary Form",
                "row": row_widget,
            }
            self.app.hierarchic_secondary_variant_buttons = {
                "strut": strut_btn,
                "sheet": sheet_btn,
                "apply_styles": _apply_variant_button_styles,
            }

            row.addWidget(label)
            row.addWidget(button_wrap)
            row.addWidget(QLabel(""))
            row.addStretch()
            layout.addWidget(row_widget)

        def _build_unit_cell_group(self, mode, keys):
            rows = [self.app.input_meta[key]["row"] for key in keys if key in self.app.input_meta]
            if not rows:
                return None
            group = self._make_group(PAGE_TITLES["EN"]["unit_cell"])
            for row in rows:
                for key in keys:
                    meta = self.app.input_meta.get(key, {})
                    if meta.get("label") is not None:
                        meta["label"].show()
                    if meta.get("unit") is not None:
                        meta["unit"].show()
                    editor = self.app.inputs.get(key)
                    if editor is not None:
                        editor.setAlignment(Qt.AlignLeft)
                        editor.setMinimumWidth(self._numeric_input_width_px())
                        editor.setMaximumWidth(self._numeric_input_width_px())
                        editor.setMinimumHeight(20)
                        editor.setMaximumHeight(20)
                group.layout().addWidget(row)
            return group

        def _update_twist_ui_for_mode(self, mode):
            controls = getattr(self.app, "twist_controls", {}).get(mode)
            if not controls:
                return
            is_tr = self.app.current_language == "TR"
            label_sets = {
                "EN": {
                    "Twist X": "Twist X",
                    "Twist Y": "Twist Y",
                    "Twist Z": "Twist Z",
                    "Twist Radial": "Twist Radial",
                    "Twist Axial": "Twist Axial",
                    "Twist Angular": "Twist Angular",
                    "Twist Polar": "Twist Polar",
                    "Twist Azimuth": "Twist Azimuth",
                },
                "TR": {
                    "Twist X": "Twist X",
                    "Twist Y": "Twist Y",
                    "Twist Z": "Twist Z",
                    "Twist Radial": "Radyal Twist",
                    "Twist Axial": "Eksenel Twist",
                    "Twist Angular": "Acisal Twist",
                    "Twist Polar": "Polar Twist",
                    "Twist Azimuth": "Azimut Twist",
                },
            }
            controls["group"].setTitle("Twist Parametreleri" if is_tr else "Twist Parameters")
            if "button" in controls:
                controls["button"].setText("Twist")
            controls["toggle"].setText("Twist")
            if "after_toggle" in controls:
                controls["after_toggle"].setText("Generated Twist" if not is_tr else "Generated Twist")
            for row, (_axis_key, label_key) in zip(controls["rows"], self._twist_axes_for_system(self._coordinate_system_for_mode(mode))):
                row["label"].setText(label_sets["TR" if is_tr else "EN"][label_key])

        def _add_twist_fields(self, mode):
            host, menu_layout, menu_button = create_parameter_menu_group("Twist")
            group = self._make_group(PAGE_TITLES["EN"]["twist"])
            menu_layout.addWidget(group)
            toggles_row = QWidget()
            toggles_layout = QHBoxLayout(toggles_row)
            toggles_layout.setContentsMargins(0, 0, 0, 0)
            toggles_layout.setSpacing(14)
            toggle = QCheckBox("Twist")
            after_toggle = QCheckBox("Generated Twist")
            toggles_layout.addWidget(toggle)
            toggles_layout.addWidget(after_toggle)
            toggles_layout.addStretch()
            group.layout().addWidget(toggles_row)

            rows = []
            for index in range(3):
                row_widget = QWidget()
                row = QHBoxLayout(row_widget)
                row.setContentsMargins(0, 0, 0, 0)
                row.setSpacing(1)
                label = QLabel(f"Twist {index + 1}")
                label.setMinimumWidth(108)
                field = QLineEdit("0")
                field.setAlignment(Qt.AlignLeft)
                validator = QDoubleValidator()
                validator.setLocale(QLocale(QLocale.C))
                field.setValidator(validator)
                field.setMinimumWidth(self._numeric_input_width_px())
                field.setMaximumWidth(self._numeric_input_width_px())
                field.setEnabled(False)
                unit = QLabel("deg")
                row.addWidget(label)
                row.addWidget(field)
                row.addWidget(unit)
                row.addStretch()
                group.layout().addWidget(row_widget)
                self.app.inputs[f"{mode}_twist_{index}"] = field
                self.app.input_meta[f"{mode}_twist_{index}"] = {
                    "label": label,
                    "unit": unit,
                    "base_text": f"Twist {index + 1}",
                    "row": row_widget,
                }
                rows.append({"label": label, "field": field, "unit": unit})

            self.app.inputs[f"{mode}_twist_enabled"] = toggle
            self.app.inputs[f"{mode}_twist_after_generated"] = after_toggle
            self.app.input_meta[f"{mode}_twist_enabled"] = {
                "label": None,
                "unit": None,
                "base_text": "Enable Twist",
                "row": None,
            }
            self.app.input_meta[f"{mode}_twist_after_generated"] = {
                "label": None,
                "unit": None,
                "base_text": "Twist After Generated",
                "row": None,
            }

            def _sync_twist_rows():
                enabled = toggle.isChecked() or after_toggle.isChecked()
                for row in rows:
                    row["field"].setEnabled(enabled)

            toggle.toggled.connect(lambda _checked: _sync_twist_rows())
            after_toggle.toggled.connect(lambda _checked: _sync_twist_rows())
            _sync_twist_rows()
            if not hasattr(self.app, "twist_controls"):
                self.app.twist_controls = {}
            self.app.twist_controls[mode] = {
                "group": group,
                "button": menu_button,
                "toggle": toggle,
                "after_toggle": after_toggle,
                "rows": rows,
            }
            self._update_twist_ui_for_mode(mode)
            return host
