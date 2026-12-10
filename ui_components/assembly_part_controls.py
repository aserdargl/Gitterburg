"""Editable face attachments for independent Assembly parts."""

from __future__ import annotations

import json

from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from ui_components.form_controls import with_stepper_unit

from services.advanced_assembly_constants import ADVANCED_ASSEMBLY_MODE
from services.model_service_constants import CORE_LAYER_HEIGHT_KEY, CORE_LAYER_LENGTH_X_KEY, CORE_LAYER_WIDTH_Y_KEY
from ui_components.fusion_card_builders import make_structure_card
from ui_components.fusion_structure_size_controls import attach_fusion_structure_size_controls
from ui_components.mode_value_collectors import collect_structure_values, family_from_main_tab, structure_density_value
from ui_components.numeric_stepper import NumericStepper


PART_STATE_INPUT_KEY = "Advanced_parts_state"
PART_DIRECTIONS = ("Right", "Left", "Above", "Below", "Front", "Back")
PART_SIZE_KEYS = (CORE_LAYER_LENGTH_X_KEY, CORE_LAYER_WIDTH_Y_KEY, CORE_LAYER_HEIGHT_KEY)


class AssemblyPartControls:
    """Own the part editor, attachment hierarchy, and persisted part settings."""

    def __init__(self, builder, layout, button_row) -> None:
        self.builder = builder
        self.app = builder.app
        self.parts: list[dict] = []
        self._loading = False
        self.state_field = QLineEdit("[]")
        self.state_field.hide()
        self.app.inputs[PART_STATE_INPUT_KEY] = self.state_field
        self.state_field.textChanged.connect(self._restore)

        self.add_button = QPushButton("Add Part")
        self.add_button.setFixedHeight(28)
        self.add_button.clicked.connect(self.add_part)
        button_row.insertWidget(1, self.add_button)

        self.container = QWidget()
        self.layout = QVBoxLayout(self.container)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(6)
        layout.addWidget(self.container)
        self.container.hide()

    def add_part(self, saved: dict | None = None) -> None:
        """Append one independently editable part below the Assembly features."""
        index = len(self.parts)
        state = dict(saved or {})
        state.setdefault("name", f"Part {index + 1}")
        for key, sample_key in zip(PART_SIZE_KEYS, ("lx", "ly", "lz")):
            state.setdefault(key, float(self.app.get_val(f"Advanced_{sample_key}")))
        frame, structure = make_structure_card(self.builder, ADVANCED_ASSEMBLY_MODE, index + 1, state)
        attach_fusion_structure_size_controls([structure], purpose="Assembly")
        target = QComboBox()
        target.addItem("Base sample", 0)
        for prior in range(index):
            target.addItem(f"Part {prior + 1}", prior + 1)
        target.setCurrentIndex(min(max(int(state.get("attach_to", 0)), 0), index))
        direction = QComboBox()
        direction.addItems(PART_DIRECTIONS)
        direction.setCurrentText(str(state.get("direction", "Right")))
        self._add_attachment_row(structure["layout"], target, direction, index)
        cell = NumericStepper(0.01, 1000.0, 2, 0.1)
        cell.setFixedSize(80, 25)
        cell.setValue(float(state.get("cell", self.app.get_val("Advanced_cell"))))
        self._add_cell_row(structure["layout"], cell)
        structure.update({"cell": cell, "attach_to": target, "direction": direction})
        self.parts.append(structure)
        self.layout.addWidget(frame)
        self.container.show()
        self._connect_changes(structure)
        self._save()

    def _add_attachment_row(self, layout, target: QComboBox, direction: QComboBox, index: int) -> None:
        row = QHBoxLayout()
        row.setSpacing(4)
        target.setFixedWidth(96)
        direction.setFixedWidth(78)
        row.addWidget(QLabel("Attach to"))
        row.addWidget(target)
        row.addWidget(QLabel("Side"))
        row.addWidget(direction)
        row.addStretch()
        layout.insertLayout(1, row)
        remove = QPushButton("Remove")
        remove.setFixedSize(72, 25)
        remove.clicked.connect(lambda _checked=False, part=index: self.remove_part(part))
        remove_row = QHBoxLayout()
        remove_row.addStretch()
        remove_row.addWidget(remove)
        layout.insertLayout(0, remove_row)

    @staticmethod
    def _add_cell_row(layout, cell: NumericStepper) -> None:
        row = QHBoxLayout()
        row.addWidget(QLabel("Unit Cell Size"))
        row.addWidget(with_stepper_unit(cell, "mm"))
        row.addStretch()
        layout.insertLayout(4, row)

    def _connect_changes(self, part: dict) -> None:
        for key in ("name", "density", "cell"):
            part[key].textChanged.connect(lambda _value: self._save())
        part["tpms"].currentTextChanged.connect(lambda _value: self._save())
        part["color_chip"].clicked.connect(self._save)
        if part.get("lattice_variant") is not None:
            part["lattice_variant"].currentTextChanged.connect(lambda _value: self._save())
        part["direction"].currentTextChanged.connect(lambda _value: self._save())
        part["attach_to"].currentIndexChanged.connect(lambda _value: self._save())
        part["eq"].textChanged.connect(self._save)
        part["density_mode"].toggled.connect(lambda _value: self._save())
        for key in PART_SIZE_KEYS:
            part[key].textChanged.connect(lambda _value: self._save())

    def values(self) -> list[dict]:
        """Collect the current independent structure, size, and attachment values."""
        structures = collect_structure_values(
            self.parts, lambda _part: family_from_main_tab(self.app.current_main_tab),
            self.app._sequential_structure_color, structure_density_value,
        )
        for part, value in zip(self.parts, structures):
            value["attach_to"] = int(part["attach_to"].currentData())
            value["direction"] = part["direction"].currentText()
        return structures

    def remove_part(self, index: int) -> None:
        states = self.values()
        states.pop(index)
        for state in states:
            parent = int(state["attach_to"])
            state["attach_to"] = 0 if parent == index + 1 else parent - 1 if parent > index + 1 else parent
        self.set_parts(states)
        self._save()

    def set_parts(self, states: list[dict]) -> None:
        """Rebuild part controls from saved values in attachment order."""
        self._loading = True
        while self.layout.count():
            item = self.layout.takeAt(0)
            if item.widget() is not None:
                item.widget().hide()
                item.widget().deleteLater()
        self.parts = []
        for state in states:
            self.add_part(state)
        self.container.setVisible(bool(self.parts))
        self._loading = False

    def _save(self) -> None:
        if self._loading:
            return
        text = json.dumps(self.values(), separators=(",", ":"))
        self.state_field.blockSignals(True)
        self.state_field.setText(text)
        self.state_field.blockSignals(False)
        schedule = getattr(self.app, "_schedule_left_panel_state_save", None)
        if schedule is not None:
            schedule()

    def _restore(self, text: str) -> None:
        try:
            states = json.loads(text)
        except (TypeError, ValueError):
            return
        if isinstance(states, list) and all(isinstance(item, dict) for item in states):
            self.set_parts(states)
