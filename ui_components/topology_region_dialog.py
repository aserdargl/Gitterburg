"""Coordinate and model-entity editor for topology boundary conditions."""
from dataclasses import replace

from PyQt6.QtCore import Qt, pyqtSignal as Signal
from PyQt6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QGridLayout, QHBoxLayout,
    QLabel, QPushButton, QVBoxLayout,
)

from services.topology_models import COORDINATE_SELECTION, REGION_KINDS, TOPOLOGY_SELECTION_MODES, TopologyRegion


class TopologyNumberInput(QDoubleSpinBox):
    """Keep scrolling the inspector from changing engineering parameters."""

    def wheelEvent(self, event):
        event.ignore()


class TopologyRegionDialog(QDialog):
    """Modeless editor that keeps the 3D viewport available while picking."""

    selection_mode_changed = Signal(str)
    picking_changed = Signal(bool)
    selection_cleared = Signal()

    def __init__(self, parent=None, region=None):
        super().__init__(parent)
        self.setWindowFlag(Qt.WindowType.Tool, True)
        self.setWindowModality(Qt.WindowModality.NonModal)
        self._selection = region or TopologyRegion("Fixed", (0, 0.1, 0, 1, 0, 1))
        self.setWindowTitle("Topology region")
        self.setMinimumWidth(360)
        layout = QVBoxLayout(self)
        method_row = QHBoxLayout()
        method_row.addWidget(QLabel("Selection"))
        self.selection_method = QComboBox()
        self.selection_method.addItems(TOPOLOGY_SELECTION_MODES)
        self.selection_method.setCurrentText(self._selection.selection)
        method_row.addWidget(self.selection_method)
        layout.addLayout(method_row)
        pick_row = QHBoxLayout()
        self.pick_button = QPushButton("Pick on model")
        self.pick_button.setCheckable(True)
        self.clear_button = QPushButton("Clear selection")
        pick_row.addWidget(self.pick_button)
        pick_row.addWidget(self.clear_button)
        layout.addLayout(pick_row)
        self.selection_summary = QLabel()
        self.selection_summary.setMinimumHeight(20)
        layout.addWidget(self.selection_summary)
        grid = QGridLayout()
        layout.addLayout(grid)
        self.kind = QComboBox()
        self.kind.addItems(REGION_KINDS)
        self.kind.setCurrentText(region.kind if region else "Fixed")
        grid.addWidget(QLabel("Region"), 0, 0)
        grid.addWidget(self.kind, 0, 1, 1, 2)
        grid.addWidget(QLabel("From (%)"), 1, 1)
        grid.addWidget(QLabel("To (%)"), 1, 2)
        self.bounds = []
        values = region.bounds if region else (0, 0.1, 0, 1, 0, 1)
        for axis in range(3):
            grid.addWidget(QLabel("XYZ"[axis]), axis + 2, 0)
            for side in range(2):
                field = self._number(0, 100, values[axis * 2 + side] * 100)
                field.setDecimals(2)
                grid.addWidget(field, axis + 2, side + 1)
                self.bounds.append(field)
        self.forces = []
        for axis in range(3):
            grid.addWidget(QLabel(f"F{'xyz'[axis]} (N)"), axis + 5, 0)
            field = self._number(-1e9, 1e9, region.force[axis] if region else (0, 0, -100)[axis])
            field.setDecimals(3)
            grid.addWidget(field, axis + 5, 1, 1, 2)
            self.forces.append(field)
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setMinimumHeight(58)
        layout.addWidget(self.note)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self.kind.currentTextChanged.connect(self._sync_force)
        self.selection_method.currentTextChanged.connect(self._change_method)
        self.pick_button.toggled.connect(self.picking_changed.emit)
        self.clear_button.clicked.connect(self._clear_selection)
        self._sync_force()
        self._sync_selection()

    @staticmethod
    def _number(lower, upper, value):
        field = TopologyNumberInput()
        field.setRange(lower, upper)
        field.setValue(value)
        field.setMinimumWidth(92)
        return field

    def _sync_force(self):
        for field in self.forces:
            field.setEnabled(self.kind.currentText() == "Force")

    def region(self):
        """Return the edited selection for service-level validation."""
        return replace(self._selection, kind=self.kind.currentText(),
                       bounds=tuple(field.value() / 100 for field in self.bounds),
                       force=tuple(field.value() for field in self.forces), selection=self.selection_method.currentText())

    def set_selection(self, region):
        """Receive a viewport selection without changing load type or force values."""
        self._selection = region
        for field, value in zip(self.bounds, region.bounds):
            field.setValue(value * 100)
        self._sync_selection()

    def _change_method(self, method):
        self._selection = replace(self._selection, selection=method, point_ids=(), edges=(), face_ids=())
        self._sync_selection()
        self.selection_mode_changed.emit(method)

    def _clear_selection(self):
        self._selection = replace(self._selection, point_ids=(), edges=(), face_ids=())
        self._sync_selection()
        self.selection_cleared.emit()

    def _sync_selection(self):
        coordinate_mode = self.selection_method.currentText() == COORDINATE_SELECTION
        for field in self.bounds:
            field.setEnabled(coordinate_mode)
        self.pick_button.setEnabled(not coordinate_mode)
        self.clear_button.setEnabled(not coordinate_mode)
        count = len(self._selection.point_ids) + len(self._selection.edges) + len(self._selection.face_ids)
        nouns = {"Point": ("point", "points"), "Line": ("edge segment", "edge segments"), "Surface": ("surface triangle", "surface triangles")}
        noun = nouns.get(self._selection.selection, ("", ""))[count != 1]
        self.selection_summary.setText("Source bounds (%)" if coordinate_mode else f"Selected: {count} {noun}")
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(coordinate_mode or count > 0)
        self.note.setText(
            "Bounds follow the source XYZ box. Fixed/Force select boundary nodes within half a cell; Preserve/Exclude select cell centers. Force is the total for this region."
            if coordinate_mode else
            "Click to add/remove model entities; drag to rotate. Points snap to mesh vertices. Lines follow model edges. Surfaces stop at CAD face boundaries or sharp edges. Force is the total for this region.")
