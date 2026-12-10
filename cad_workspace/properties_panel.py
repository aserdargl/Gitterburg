"""PropertyManager panel for the isolated CAD prototype."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import (
    QComboBox, QDoubleSpinBox, QGridLayout, QHBoxLayout, QLabel, QPushButton,
    QVBoxLayout, QWidget,
)

from ui_components.form_controls import with_stepper_unit

from .command_registry import ParameterDefinition, ParameterField
from .constants import MAX_EXTRUDE_DEPTH_MM


class PropertiesPanel(QWidget):
    """Show command guidance and accept or cancel feature parameters."""

    def __init__(self, on_accept: Callable[[], None], on_cancel: Callable[[], None]) -> None:
        super().__init__()
        self._on_accept = on_accept
        self._on_cancel = on_cancel
        self._inputs: dict[str, QDoubleSpinBox] = {}
        self._build_ui()
        self.show_hint("Properties", "Select a plane or feature.")

    def show_hint(self, title: str, message: str) -> None:
        """Display contextual guidance without parameter controls."""
        self.title.setText(title)
        self.message.setText(message)
        self.parameter_widget.setVisible(False)
        self.sketch_row.setVisible(False)
        self.result_row.setVisible(False)
        self.action_row.setVisible(False)

    def show_parameter(
        self, definition: ParameterDefinition,
        sketches: tuple[tuple[str, str], ...] = (), selected_sketch: str | None = None,
    ) -> None:
        """Display all numeric inputs for one CAD command."""
        self.title.setText(definition.title)
        self.message.setText(definition.message)
        self._show_fields(definition.fields)
        self._show_sketches(sketches, selected_sketch)
        self._show_result_modes(definition.result_modes)
        self.action_row.setVisible(True)

    def selected_sketch_identifier(self) -> str | None:
        """Return the sketch selected for the pending feature command."""
        return self.sketch_choice.currentData() if not self.sketch_row.isHidden() else None

    def parameter_value(self) -> float:
        """Return the requested scalar feature parameter."""
        return next(iter(self.parameter_values().values()))

    def parameter_values(self) -> dict[str, float]:
        """Return all currently visible numeric command parameters."""
        return {name: float(widget.value()) for name, widget in self._inputs.items()}

    def result_mode(self) -> str:
        """Return the selected primitive result operation."""
        return self.result_choice.currentText()

    def set_parameter_values(self, values: dict[str, float]) -> None:
        """Load saved feature values into the visible editors."""
        for name, value in values.items():
            if name in self._inputs:
                self._inputs[name].setValue(value)

    def set_result_mode(self, mode: str) -> None:
        """Load a saved primitive result operation."""
        index = self.result_choice.findText(mode)
        if index >= 0:
            self.result_choice.setCurrentIndex(index)

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(7)
        self._add_header(layout)
        self._add_sketch_editor(layout)
        self._add_parameter_editor(layout)
        self._add_result_editor(layout)
        self._add_actions(layout)
        layout.addStretch(1)

    def _add_header(self, layout: QVBoxLayout) -> None:
        self.title = QLabel()
        self.title.setObjectName("PaneTitle")
        self.message = QLabel()
        self.message.setWordWrap(True)
        layout.addWidget(self.title)
        layout.addWidget(self.message)

    def _add_parameter_editor(self, layout: QVBoxLayout) -> None:
        self.parameter_widget = QWidget()
        self.parameter_grid = QGridLayout(self.parameter_widget)
        self.parameter_grid.setContentsMargins(0, 0, 0, 0)
        self.parameter_grid.setSpacing(5)
        layout.addWidget(self.parameter_widget)

    def _add_sketch_editor(self, layout: QVBoxLayout) -> None:
        self.sketch_row = QWidget()
        row = QHBoxLayout(self.sketch_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(QLabel("Sketch"))
        self.sketch_choice = QComboBox()
        row.addWidget(self.sketch_choice, 1)
        layout.addWidget(self.sketch_row)

    def _add_result_editor(self, layout: QVBoxLayout) -> None:
        self.result_row = QWidget()
        row = QHBoxLayout(self.result_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(QLabel("Result"))
        self.result_choice = QComboBox()
        row.addWidget(self.result_choice, 1)
        layout.addWidget(self.result_row)

    def _add_actions(self, layout: QVBoxLayout) -> None:
        self.action_row = QWidget()
        row = QHBoxLayout(self.action_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self._button("Accept", self._on_accept))
        row.addWidget(self._button("Cancel", self._on_cancel))
        layout.addWidget(self.action_row)

    def _show_fields(self, fields: tuple[ParameterField, ...]) -> None:
        self._clear_parameter_grid()
        for row, field in enumerate(fields):
            self._add_field(row, field)
        self.parameter_widget.setVisible(bool(fields))

    def _add_field(self, row: int, field: ParameterField) -> None:
        widget = QDoubleSpinBox()
        widget.setRange(-MAX_EXTRUDE_DEPTH_MM, MAX_EXTRUDE_DEPTH_MM)
        widget.setValue(field.default_value)
        widget.setSuffix(" mm")
        self.parameter_grid.addWidget(QLabel(field.label), row, 0)
        self.parameter_grid.addWidget(with_stepper_unit(widget), row, 1)
        self._inputs[field.identifier] = widget

    def _clear_parameter_grid(self) -> None:
        self._inputs.clear()
        while self.parameter_grid.count():
            item = self.parameter_grid.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()

    def _show_result_modes(self, modes: tuple[str, ...]) -> None:
        self.result_choice.clear()
        self.result_choice.addItems(modes)
        self.result_row.setVisible(bool(modes))

    def _show_sketches(self, sketches: tuple[tuple[str, str], ...], selected: str | None) -> None:
        self.sketch_choice.clear()
        for identifier, name in sketches:
            self.sketch_choice.addItem(name, identifier)
        index = self.sketch_choice.findData(selected)
        self.sketch_choice.setCurrentIndex(index if index >= 0 else 0)
        self.sketch_row.setVisible(bool(sketches))

    @staticmethod
    def _button(text: str, callback: Callable[[], None]) -> QPushButton:
        button = QPushButton(text)
        button.clicked.connect(callback)
        return button
