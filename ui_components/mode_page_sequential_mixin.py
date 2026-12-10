from contextlib import contextmanager

from PySide6.QtCore import QLocale, Qt
from PySide6.QtGui import QDoubleValidator
from PySide6.QtWidgets import (
    QGridLayout, QHBoxLayout, QLabel,
    QLineEdit, QVBoxLayout, QWidget,
)
from shiboken6 import isValid

from services.merge_methods import merge_method_by_display_name
from services.merge_parameter_presentation import (
    compact_merge_parameter_label,
    merge_parameter_detail,
    merge_parameter_equation_symbol,
)
from services.model_service_constants import HYBRID_MODE
from services.fusion_mode_constants import (
    FUSION_NESTED_MODE,
    FUSION_NESTED_PARTITION_CENTER_DEFAULT,
    FUSION_NESTED_PARTITION_CENTER_KEY,
    is_fusion_mode,
)
from .custom_widgets import (
    _ChoiceButtonGroup,
)
from .fusion_pages import (
    capture_sequential_state as _capture_sequential_state_helper,
    make_merge_card as _make_merge_card_helper,
    rebuild_sequential_regions as _rebuild_sequential_regions_helper,
    refresh_sequential_ui as _refresh_sequential_ui_helper,
)
from .region_designer_dialog import RegionDesignerDialog

_SLIDER_MIN = -500   # → -5.00
_SLIDER_MAX = 500    # →  5.00
_SLIDER_SCALE = 100  # integer / scale = float value


def _checked_existing_widget(widget) -> bool:
    return bool(widget is not None and isValid(widget) and widget.isChecked())


class ModePageSequentialMixin:
        def _capture_sequential_state(self, mode: str) -> tuple[list[dict], list[dict]]:
            return _capture_sequential_state_helper(self, mode)

        def _compact_merge_parameter_caption(self, parameter_key: str, fallback: str) -> str:
            return compact_merge_parameter_label(parameter_key, fallback)

        def _merge_parameter_tooltip(self, parameter) -> str:
            pieces = [parameter.label]
            range_text = RegionDesignerDialog._parameter_range_text(parameter)
            if range_text:
                pieces.append(f"Min-max: {range_text}")
            detail = merge_parameter_detail(parameter)
            if detail:
                pieces.append(detail)
            return "\n".join(pieces)

        def _merge_parameter_slider_spec(self, parameter) -> tuple[float, float, int, bool] | None:
            if parameter.kind == "choice":
                return None
            minimum = float(parameter.minimum if parameter.minimum is not None else 0.0)
            maximum = float(parameter.maximum if parameter.maximum is not None else max(minimum + 1.0, 1.0))
            integer = parameter.kind == "int"
            scale = 1 if integer else max(10, 10 ** max(1, int(parameter.decimals)))
            return minimum, maximum, scale, integer

        def _merge_parameter_default(self, mode: str, parameter) -> object:
            if mode == FUSION_NESTED_MODE and parameter.key == FUSION_NESTED_PARTITION_CENTER_KEY:
                return FUSION_NESTED_PARTITION_CENTER_DEFAULT
            return parameter.default

        def _populate_merge_parameter_panel(self, mode: str, merge_widget: dict, preserved: dict | None = None):
            container = merge_widget["params_container"]
            layout = merge_widget["params_layout"]
            while layout.count():
                item = layout.takeAt(0)
                if item.widget():
                    item.widget().hide()
                    item.widget().deleteLater()
            merge_widget["param_widgets"] = {}
            merge_widget["param_labels"] = {}

            method = merge_method_by_display_name(self._selected_merge_display_name(merge_widget["method"]))
            preserved_values = (preserved or {}).get("parameters", {})
            definitions = method.parameter_definitions()
            if not definitions:
                container.setVisible(False)
                return

            max_columns = 4
            show_symbols = mode != HYBRID_MODE and not is_fusion_mode(mode)
            compact_width = 74
            input_width = 54
            label_height = 18
            control_height = 24
            unit_height = 18
            label_style = "font-size: 10pt; font-weight: 600; color: #5A5240; border: none; background: transparent;"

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
                    default = self._merge_parameter_default(mode, parameter)
                    control.setCurrentText(str(preserved_values.get(parameter.key, default)))
                    control.setFixedHeight(control_height)
                    control.setToolTip(tooltip)
                    control.currentTextChanged.connect(lambda _text, m=mode: self._refresh_sequential_ui(m))
                    merge_widget["param_widgets"][parameter.key] = control
                    merge_widget["param_labels"][parameter.key] = lbl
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
                    default = self._merge_parameter_default(mode, parameter)
                    control = QLineEdit(str(preserved_values.get(parameter.key, default)))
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
                    merge_widget["param_labels"][parameter.key] = label
                    col_layout.addWidget(label)
                    col_layout.addWidget(control)
                    if show_symbols:
                        unit = QLabel(merge_parameter_equation_symbol(parameter))
                        unit.setAlignment(Qt.AlignCenter)
                        unit.setFixedHeight(unit_height)
                        unit.setStyleSheet("font-size: 9px; color: #7A6E52; border: none; background: transparent;")
                        col_layout.addWidget(unit)
                    grid.addWidget(col, grid_index // max_columns, grid_index % max_columns, alignment=Qt.AlignLeft)
                    self._bind_dynamic_merge_slider(mode, merge_widget, parameter, label, control)
                layout.addWidget(row, alignment=Qt.AlignLeft)

            container.setVisible(True)

        def _bind_dynamic_merge_slider(self, mode, merge_widget, parameter, label, control) -> None:
            toggle = self.app.inputs.get(self.app.live_preview_policy.toggle_key(mode))
            spec = self._merge_parameter_slider_spec(parameter)
            if toggle is None or spec is None or not isinstance(control, QLineEdit):
                return
            text = self._compact_merge_parameter_caption(parameter.key, parameter.label)
            self._bind_external_inline_live_slider(mode, label, control, text, spec, toggle)

        def _make_merge_card(self, mode: str, index: int, preserved: dict | None):
            return _make_merge_card_helper(self, mode, index, preserved)

        def _rebuild_sequential_regions(self, mode: str, count: int):
            return _rebuild_sequential_regions_helper(self, mode, count)

        def _refresh_sequential_ui(self, mode: str):
            if mode not in getattr(self, "_deferred_sequential_refresh", ()):
                _refresh_sequential_ui_helper(self, mode)

        @contextmanager
        def _defer_sequential_refresh(self, mode: str):
            """Let dependent input signals run while delaying the form summary."""
            deferred = self.__dict__.setdefault("_deferred_sequential_refresh", set())
            if mode in deferred:
                yield
                return
            deferred.add(mode)
            try:
                yield
            finally:
                deferred.remove(mode)
            self._refresh_sequential_ui(mode)

        def _uncheck_scalar_buttons(self, button_names: tuple[str, ...]) -> None:
            for button_name in button_names:
                button = getattr(self.app, button_name, None)
                if button is None:
                    continue
                button.blockSignals(True)
                button.setChecked(False)
                button.blockSignals(False)

        def _twist_note_text(self, mode: str) -> str:
            from services.transformation_equation_notes import twist_equation_note

            twist_toggle = self.app.inputs.get(f"{mode}_twist_enabled")
            generated_toggle = self.app.inputs.get(f"{mode}_twist_after_generated")
            if hasattr(self.app, "_is_twist_parameter_menu_active") and not self.app._is_twist_parameter_menu_active(mode):
                return ""
            twist_enabled = _checked_existing_widget(twist_toggle)
            generated_enabled = _checked_existing_widget(generated_toggle)
            if not twist_enabled and not generated_enabled:
                return ""

            system = self._coordinate_system_for_mode(mode)
            return twist_equation_note(twist_enabled, generated_enabled, system)
