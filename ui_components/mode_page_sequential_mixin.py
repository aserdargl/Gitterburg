from PySide6.QtCore import QLocale, Qt
from PySide6.QtGui import QDoubleValidator
from PySide6.QtWidgets import (
    QGridLayout, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QVBoxLayout, QWidget,
)
from shiboken6 import isValid

from constants import (
    C_BTN_BLUE, C_BTN_GREEN,
)
from services.merge_methods import merge_method_by_display_name
from .custom_widgets import (
    _ChoiceButtonGroup,
)
from .fusion_pages import (
    collect_sequential_merge_parameters as _collect_sequential_merge_parameters_helper,
    capture_sequential_state as _capture_sequential_state_helper,
    hybrid_structure_items as _hybrid_structure_items_helper,
    make_merge_card as _make_merge_card_helper,
    make_structure_card as _make_structure_card_helper,
    rebuild_sequential_live_controls as _rebuild_sequential_live_controls_helper,
    rebuild_sequential_regions as _rebuild_sequential_regions_helper,
    refresh_sequential_merge_labels as _refresh_sequential_merge_labels_helper,
    refresh_sequential_ui as _refresh_sequential_ui_helper,
    sequential_mode_state as _sequential_mode_state_helper,
    sequential_structure_defaults as _sequential_structure_defaults_helper,
)
from .region_designer_dialog import RegionDesignerDialog

_SLIDER_MIN = -500   # → -5.00
_SLIDER_MAX = 500    # →  5.00
_SLIDER_SCALE = 100  # integer / scale = float value


def _checked_existing_widget(widget) -> bool:
    return bool(widget is not None and isValid(widget) and widget.isChecked())


class ModePageSequentialMixin:
        def _sequential_mode_state(self, mode: str) -> dict:
            return _sequential_mode_state_helper(self, mode)

        def _sequential_structure_defaults(self, mode: str, index: int) -> tuple[str, str]:
            return _sequential_structure_defaults_helper(self, mode, index)

        def _hybrid_structure_items(self) -> list[str]:
            return _hybrid_structure_items_helper(self)

        def _capture_sequential_state(self, mode: str) -> tuple[list[dict], list[dict]]:
            return _capture_sequential_state_helper(self, mode)

        def _make_structure_card(self, mode: str, index: int, preserved: dict | None):
            return _make_structure_card_helper(self, mode, index, preserved)

        def _compact_merge_parameter_caption(self, parameter_key: str, fallback: str) -> str:
            mapping = {
                "blend_width": "Blend W.",
                "center_shift": "T.Center S.",
                "profile_power": "S.Profile.",
                "smoothing_k": "S. Fact.",
                "grading_width": "Grade W.",
                "start_scale": "Start Th.",
                "end_scale": "End Th.",
                "center_x": "Center X",
                "center_y": "Center Y",
                "center_z": "Center Z",
                "sigma": "Sigma",
                "strength": "Strength",
                "anisotropy_x": "Aniso X",
                "anisotropy_y": "Aniso Y",
                "anisotropy_z": "Aniso Z",
                "operator_type": "Operator",
                "sharpness": "Sharpness",
                "boundary_emphasis": "B.Emph.",
            }
            return mapping.get(parameter_key, fallback)

        def _merge_parameter_tooltip(self, parameter) -> str:
            pieces = [parameter.label]
            range_text = RegionDesignerDialog._parameter_range_text(parameter)
            if range_text:
                pieces.append(f"Min-max: {range_text}")
            if parameter.tooltip:
                pieces.append(parameter.tooltip)
            return "\n".join(pieces)

        def _merge_parameter_slider_spec(self, parameter) -> tuple[float, float, int, bool] | None:
            if parameter.kind == "choice":
                return None
            minimum = float(parameter.minimum if parameter.minimum is not None else 0.0)
            maximum = float(parameter.maximum if parameter.maximum is not None else max(minimum + 1.0, 1.0))
            integer = parameter.kind == "int"
            scale = 1 if integer else max(10, 10 ** max(1, int(parameter.decimals)))
            return minimum, maximum, scale, integer

        def _populate_merge_parameter_panel(self, mode: str, merge_widget: dict, preserved: dict | None = None):
            container = merge_widget["params_container"]
            layout = merge_widget["params_layout"]
            while layout.count():
                item = layout.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()
            merge_widget["param_widgets"] = {}

            method = merge_method_by_display_name(self._selected_merge_display_name(merge_widget["method"]))
            preserved_values = (preserved or {}).get("parameters", {})
            definitions = method.parameter_definitions()
            if not definitions:
                container.setVisible(False)
                return

            max_columns = 6
            compact_width = 54
            input_width = 54
            label_height = 16
            control_height = 24
            unit_height = 12
            label_style = "font-size: 10px; font-weight: 600; color: #5A5240; border: none; background: transparent;"

            choice_defs = [p for p in definitions if p.kind == "choice"]
            grid_defs = [p for p in definitions if p.kind != "choice"]

            if choice_defs:
                choice_row = QWidget()
                choice_layout = QHBoxLayout(choice_row)
                choice_layout.setContentsMargins(0, 0, 0, 0)
                choice_layout.setSpacing(6)
                for parameter in choice_defs:
                    tooltip = self._merge_parameter_tooltip(parameter)
                    lbl = QLabel(self._compact_merge_parameter_caption(parameter.key, parameter.label) + ":")
                    lbl.setStyleSheet(label_style)
                    lbl.setToolTip(tooltip)
                    choice_layout.addWidget(lbl)
                    control = _ChoiceButtonGroup(list(parameter.options))
                    control.setCurrentText(str(preserved_values.get(parameter.key, parameter.default)))
                    control.setFixedHeight(control_height)
                    control.setToolTip(tooltip)
                    control.currentTextChanged.connect(lambda _text, m=mode: self._refresh_sequential_ui(m))
                    merge_widget["param_widgets"][parameter.key] = control
                    choice_layout.addWidget(control)
                choice_layout.addStretch()
                layout.addWidget(choice_row, alignment=Qt.AlignLeft)

            if grid_defs:
                row = QWidget()
                grid = QGridLayout(row)
                grid.setContentsMargins(0, 0, 0, 0)
                grid.setHorizontalSpacing(1)
                grid.setVerticalSpacing(3)
                for grid_index, parameter in enumerate(grid_defs):
                    tooltip = self._merge_parameter_tooltip(parameter)
                    col = QWidget()
                    col_layout = QVBoxLayout(col)
                    col_layout.setContentsMargins(0, 0, 0, 0)
                    col_layout.setSpacing(1)
                    col.setFixedWidth(compact_width)
                    label = QLabel(self._compact_merge_parameter_caption(parameter.key, parameter.label))
                    label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
                    label.setToolTip(tooltip)
                    label.setStyleSheet(label_style)
                    label.setFixedWidth(compact_width)
                    label.setFixedHeight(label_height)
                    control = QLineEdit(str(preserved_values.get(parameter.key, parameter.default)))
                    control.setAlignment(Qt.AlignRight)
                    control.setStyleSheet(self.app._global_line_edit_style())
                    control.setFixedWidth(input_width)
                    control.setFixedHeight(20)
                    if parameter.kind == "int":
                        validator = QDoubleValidator(
                            parameter.minimum if parameter.minimum is not None else -999999,
                            parameter.maximum if parameter.maximum is not None else 999999,
                            0,
                        )
                    else:
                        validator = QDoubleValidator(
                            parameter.minimum if parameter.minimum is not None else -999999.0,
                            parameter.maximum if parameter.maximum is not None else 999999.0,
                            parameter.decimals,
                        )
                    validator.setLocale(QLocale(QLocale.C))
                    control.setValidator(validator)
                    control.textChanged.connect(lambda _text, m=mode: self._refresh_sequential_ui(m))
                    control.setToolTip(tooltip)
                    merge_widget["param_widgets"][parameter.key] = control
                    col_layout.addWidget(label)
                    col_layout.addWidget(control)
                    unit = QLabel(parameter.unit if parameter.unit else "")
                    unit.setAlignment(Qt.AlignCenter)
                    unit.setFixedHeight(unit_height)
                    unit.setStyleSheet("font-size: 9px; color: #7A6E52; border: none; background: transparent;")
                    col_layout.addWidget(unit)
                    grid.addWidget(col, grid_index // max_columns, grid_index % max_columns, alignment=Qt.AlignLeft)
                layout.addWidget(row, alignment=Qt.AlignLeft)

            container.setVisible(True)

        def _make_merge_card(self, mode: str, index: int, preserved: dict | None):
            return _make_merge_card_helper(self, mode, index, preserved)

        def _refresh_sequential_merge_labels(self, mode: str):
            return _refresh_sequential_merge_labels_helper(self, mode)

        def _rebuild_sequential_regions(self, mode: str, count: int):
            return _rebuild_sequential_regions_helper(self, mode, count)

        def _refresh_sequential_ui(self, mode: str):
            return _refresh_sequential_ui_helper(self, mode)

        def _rebuild_sequential_live_controls(self, mode: str):
            return _rebuild_sequential_live_controls_helper(self, mode)

        def _toggle_hybrid_field_view(self, button: QPushButton, checked: bool) -> None:
            self.app.field_view_enabled = bool(checked)
            if checked and getattr(self.app, "gradient_enabled", False):
                self.app.gradient_enabled = False
                if hasattr(self.app, "gradient_button"):
                    self.app.gradient_button.blockSignals(True)
                    self.app.gradient_button.setChecked(False)
                    self.app.gradient_button.blockSignals(False)
            if hasattr(self.app, "field_view_button"):
                self.app.field_view_button.blockSignals(True)
                self.app.field_view_button.setChecked(bool(checked))
                self.app.field_view_button.blockSignals(False)
            button.setStyleSheet(self._action_button_style(C_BTN_GREEN if checked else C_BTN_BLUE))
            if getattr(self.app, "current_model", None) is not None:
                self.app.apply_render_settings(reset_camera=False)

        def _collect_sequential_merge_parameters(self, merge_widget: dict) -> dict:
            return _collect_sequential_merge_parameters_helper(self, merge_widget)

        def _twist_note_text(self, mode: str) -> str:
            twist_toggle = self.app.inputs.get(f"{mode}_twist_enabled")
            generated_toggle = self.app.inputs.get(f"{mode}_twist_after_generated")
            if hasattr(self.app, "_is_twist_parameter_menu_active") and not self.app._is_twist_parameter_menu_active(mode):
                return ""
            twist_enabled = _checked_existing_widget(twist_toggle)
            generated_enabled = _checked_existing_widget(generated_toggle)
            if not twist_enabled and not generated_enabled:
                return ""

            notes = []
            if twist_enabled and not generated_enabled:
                notes.append(
                    "Twist (Field-Space Deformation)\n"
                    "The implicit field is evaluated in a torsionally deformed coordinate frame before iso-surface extraction.\n"
                    "Academic note: This is a spatial warping of the scalar field, so local unit-cell orientation and phase evolve continuously along the selected axis while preserving the implicit-surface workflow."
                )
            elif twist_enabled and generated_enabled:
                notes.append(
                    "Generated Twist (Post-Generation Dominant)\n"
                    "The generated-twist option is active, so the final surface is twisted after geometry extraction rather than twisting the scalar field beforehand.\n"
                    "Academic note: In this configuration, the post-generation geometric deformation dominates the applied torsion, which is useful when the intent is to preserve the original field construction and twist the realized shape itself."
                )

            if generated_enabled:
                notes.append(
                    "Generated Twist (Post-Mesh Geometric Deformation)\n"
                    "The extracted mesh is rotated progressively along the selected axis after generation.\n"
                    "Academic note: This is a geometric post-processing transform applied to the realized surface, analogous to torsional morphing of the final architecture rather than modifying the underlying implicit field."
                )
            return "\n\n".join(notes)
