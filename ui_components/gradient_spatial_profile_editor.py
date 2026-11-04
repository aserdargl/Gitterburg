"""Compact table editor for Cartesian Gradient density profiles."""

from __future__ import annotations

import json
from typing import Any, Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QFrame, QHBoxLayout, QHeaderView,
    QLabel, QLineEdit, QPushButton, QTableWidget, QTableWidgetItem,
    QSizePolicy, QVBoxLayout, QWidget,
)

from services.gradient_spatial_profile_constants import GRADIENT_PROFILE_AXES


class _TableResizeHandle(QFrame):
    """Let the user adjust the profile table height by dragging its lower edge."""

    def __init__(self, resize_by: Callable[[int], None]) -> None:
        super().__init__()
        self._resize_by = resize_by
        self._drag_y: int | None = None
        self.setFixedHeight(8)
        self.setCursor(Qt.CursorShape.SizeVerCursor)
        self.setToolTip("Drag to resize the profile table")
        self.setStyleSheet("QFrame { border-top: 1px solid #9BAA93; }")

    def mousePressEvent(self, event: Any) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_y = event.globalPosition().toPoint().y()
            event.accept()

    def mouseMoveEvent(self, event: Any) -> None:
        if self._drag_y is None:
            return
        y = event.globalPosition().toPoint().y()
        self._resize_by(y - self._drag_y)
        self._drag_y = y
        event.accept()

    def mouseReleaseEvent(self, event: Any) -> None:
        self._drag_y = None
        event.accept()


class GradientSpatialProfileEditor(QWidget):
    """Edit and persist per-axis position-density control points."""

    def __init__(self, dimensions: dict[str, float], parent=None, *, defer_build=False) -> None:
        super().__init__(parent)
        self._dimensions = dimensions
        self._profiles: dict[str, list[dict[str, float]]] = {}
        self._loading = False
        self._table_extra_height = 0
        if not defer_build:
            from ui_components.gui_slices import drain_slices
            drain_slices(self._initialize_steps())

    @classmethod
    def create_steps(cls, dimensions, parent=None):
        """Construct the real editor incrementally on the GUI thread."""
        editor = cls(dimensions, parent, defer_build=True)
        yield
        yield from editor._initialize_steps()
        return editor

    def _initialize_steps(self):
        yield from self._build_ui_steps()
        self._load_axis("z")
        yield
        self.enabled.toggled.connect(self._sync_enabled)
        self._sync_enabled(False)

    def profile_points(self) -> list[dict[str, float]]:
        """Return points for the currently selected axis."""
        self._save_axis()
        return list(self._profiles[self.axis.currentData()])

    def set_axis_length(self, axis: str, length: float) -> None:
        """Update a sample dimension shown by the editor."""
        self._dimensions[axis] = max(float(length), 0.0)
        if self.axis.currentData() == axis:
            self._refresh_length_label()

    def set_assembly_axis_length(self, axis: str, length: float) -> None:
        """Keep an untouched default profile aligned with Assembly dimensions."""
        previous = self._dimensions[axis]
        self._save_axis()
        updated = max(float(length), 0.0)
        for key in (axis, "xyz"):
            points = self._profiles.get(key)
            if not points or len(points) != 2:
                continue
            coordinate = "position" if key == axis else axis
            if (points[0].get(coordinate) == 0.0
                    and points[0].get("density") == 80.0
                    and points[1].get("density") == 15.0
                    and points[1].get(coordinate) == previous):
                points[1][coordinate] = updated
                if self.axis.currentData() == key:
                    self._load_axis(key)
        self.set_axis_length(axis, updated)

    def set_available(self, available: bool) -> None:
        """Allow activation only for Cartesian Density mode."""
        if not available:
            self.enabled.setChecked(False)
        self.enabled.setEnabled(available)
        self._sync_enabled(self.enabled.isChecked())

    def _build_ui(self):
        from ui_components.gui_slices import drain_slices

        drain_slices(self._build_ui_steps())

    def _build_ui_steps(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)
        axis_row = self._build_axis_row()
        yield
        layout.addWidget(self.enabled)
        layout.addLayout(axis_row)
        yield
        self.table = yield from self._build_table_steps()
        yield
        layout.addWidget(self.table)
        yield
        self.resize_handle = _TableResizeHandle(self._resize_table_by)
        layout.addWidget(self.resize_handle)
        yield
        layout.addLayout(self._build_actions())

    def _build_axis_row(self) -> QHBoxLayout:
        row = QHBoxLayout()
        self.enabled = QCheckBox("Enable Advanced Gradient", self)
        self.axis = QComboBox(self)
        for axis in GRADIENT_PROFILE_AXES:
            self.axis.addItem(axis.upper(), axis)
        self.axis.addItem("XYZ (3D)", "xyz")
        self.axis.setCurrentIndex(2)
        self.length_label = QLabel(self)
        row.addWidget(QLabel("Axis", self))
        row.addWidget(self.axis)
        row.addWidget(self.length_label)
        row.addStretch()
        self.axis.currentIndexChanged.connect(self._axis_changed)
        return row

    def _build_table(self) -> QTableWidget:
        from ui_components.gui_slices import drain_slices

        return drain_slices(self._build_table_steps())

    def _build_table_steps(self):
        # Build Qt's internal item-view tree before inheriting the window's
        # stylesheet; propagating it once avoids styling every child twice.
        table = QTableWidget(0, 2)
        yield
        table.setParent(self)
        yield
        table.setHorizontalHeaderLabels(["Position (mm)", "Target Density (%)"])
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        table.horizontalHeader().setStretchLastSection(False)
        table.horizontalHeader().resizeSection(0, 135)
        table.horizontalHeader().resizeSection(1, 155)
        table.verticalHeader().setVisible(False)
        table.verticalHeader().setDefaultSectionSize(28)
        yield
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setAlternatingRowColors(True)
        table.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        table.setMinimumWidth(0)
        table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        yield
        table.setStyleSheet(
            "QTableWidget { gridline-color: #D5DDD0; alternate-background-color: #F3F6F1; }"
            "QHeaderView::section { padding: 4px 6px; font-weight: 600; }"
        )
        table.itemChanged.connect(self._table_changed)
        return table

    def _configure_columns(self, axis: str) -> None:
        spatial = axis == "xyz"
        headers = (["X (mm)", "Y (mm)", "Z (mm)", "Target Density (%)"]
                   if spatial else ["Position (mm)", "Target Density (%)"])
        self.table.setColumnCount(len(headers))
        self.table.setHorizontalHeaderLabels(headers)
        for column in range(len(headers)):
            self.table.setColumnWidth(column, 95 if spatial else 145)
        self.table.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded if spatial
            else Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )

    def _fit_table_height(self) -> None:
        header = self.table.horizontalHeader().height()
        rows = sum(self.table.rowHeight(row) for row in range(self.table.rowCount()))
        frame = 2 * self.table.frameWidth()
        scrollbar = (self.table.horizontalScrollBar().sizeHint().height()
                     if self.axis.currentData() == "xyz" else 0)
        self.table.setFixedHeight(header + rows + frame + scrollbar + self._table_extra_height)

    def _resize_table_by(self, delta: int) -> None:
        base_height = self.table.height() - self._table_extra_height
        self._table_extra_height = max(72 - base_height, self._table_extra_height + delta)
        self._fit_table_height()

    def _build_actions(self) -> QHBoxLayout:
        row = QHBoxLayout()
        self.add_button = QPushButton("+ Point")
        self.remove_button = QPushButton("Remove")
        self.add_button.clicked.connect(self._add_point)
        self.remove_button.clicked.connect(self._remove_point)
        row.addWidget(self.add_button)
        row.addWidget(self.remove_button)
        row.addStretch()
        return row

    def _axis_changed(self) -> None:
        previous = self.property("loaded_axis")
        if previous:
            self._save_axis(str(previous))
        self._load_axis(str(self.axis.currentData()))

    def _load_axis(self, axis: str) -> None:
        self._loading = True
        self.table.setRowCount(0)
        self._configure_columns(axis)
        points = self._profiles.setdefault(axis, self._default_points(axis))
        for point in points:
            self._append_row(point)
        self.setProperty("loaded_axis", axis)
        self._loading = False
        self._fit_table_height()
        self._refresh_length_label()

    def _save_axis(self, axis: str | None = None) -> None:
        if self._loading:
            return
        key = axis or str(self.axis.currentData())
        self._profiles[key] = self._table_points(key)

    def _table_points(self, axis: str) -> list[dict[str, float]]:
        points = []
        for row in range(self.table.rowCount()):
            if axis == "xyz":
                points.append({key: self._cell_float(row, column) for column, key in
                               enumerate(("x", "y", "z", "density"))})
            else:
                points.append({"position": self._cell_float(row, 0),
                               "density": self._cell_float(row, 1)})
        return points

    def _cell_float(self, row: int, column: int) -> float:
        item = self.table.item(row, column)
        try:
            return float(item.text()) if item is not None else 0.0
        except ValueError:
            return 0.0

    def _append_row(self, point: dict[str, float]) -> None:
        row = self.table.rowCount()
        self.table.insertRow(row)
        keys = (("x", "y", "z", "density") if self.axis.currentData() == "xyz"
                else ("position", "density"))
        for column, key in enumerate(keys):
            self.table.setItem(row, column, QTableWidgetItem(f"{point[key]:g}"))
        self._fit_table_height()

    def _add_point(self) -> None:
        axis = str(self.axis.currentData())
        if axis == "xyz":
            point = {key: self._dimensions[key] * 0.5 for key in GRADIENT_PROFILE_AXES}
            point["density"] = 50.0
        else:
            point = {"position": self._dimensions[axis] * 0.5, "density": 50.0}
        self._append_row(point)
        if axis != "xyz":
            self.table.sortItems(0, Qt.SortOrder.AscendingOrder)
        self._save_axis()

    def _remove_point(self) -> None:
        if self.table.rowCount() <= 2:
            return
        row = self.table.currentRow()
        self.table.removeRow(row if row >= 0 else self.table.rowCount() - 1)
        self._fit_table_height()
        self._save_axis()

    def _table_changed(self) -> None:
        self._save_axis()

    def _default_points(self, axis: str) -> list[dict[str, float]]:
        if axis == "xyz":
            return [
                {"x": 0.0, "y": 0.0, "z": 0.0, "density": 80.0},
                {**self._dimensions, "density": 15.0},
            ]
        return [
            {"position": 0.0, "density": 80.0},
            {"position": self._dimensions[axis], "density": 15.0},
        ]

    def _refresh_length_label(self) -> None:
        axis = str(self.axis.currentData())
        self.length_label.setText("" if axis == "xyz" else f"{self._dimensions[axis]:g} mm")

    def _sync_enabled(self, enabled: bool) -> None:
        for widget in (self.axis, self.table, self.add_button, self.remove_button):
            widget.setEnabled(enabled)


def bind_profile_storage(editor: GradientSpatialProfileEditor) -> QLineEdit:
    """Return an invisible project-storage field synchronized with the editor."""
    storage = QLineEdit()
    storage.hide()
    editor.table.itemChanged.connect(lambda: _write_storage(editor, storage))
    editor.axis.currentIndexChanged.connect(lambda: _write_storage(editor, storage))
    storage.textChanged.connect(lambda text: _restore_storage(editor, text))
    _write_storage(editor, storage)
    return storage


def add_gradient_spatial_profile_editor(app: Any, layout: QVBoxLayout) -> None:
    """Attach the Advanced Gradient editor to the existing Gradient group."""
    from ui_components.gui_slices import drain_slices

    drain_slices(add_gradient_spatial_profile_editor_steps(app, layout))


def add_gradient_spatial_profile_editor_steps(app: Any, layout: QVBoxLayout) -> None:
    """Attach the Advanced Gradient editor to the existing Gradient group."""
    title = QLabel("Advanced Gradient Settings")
    title.setStyleSheet("font-size: 10px; color: #1E3018; font-weight: 700; margin-top: 4px;")
    layout.addWidget(title)
    yield
    editor = yield from GradientSpatialProfileEditor.create_steps(
        {"x": 5.0, "y": 5.0, "z": 5.0}, layout.parentWidget(),
    )
    app._gradient_profile_editor = editor
    _register_profile_inputs(app, editor)
    layout.addWidget(editor)


def connect_gradient_spatial_profile_dimensions(app: Any) -> None:
    """Connect the editor after the shared sample controls exist."""
    editor = getattr(app, "_gradient_profile_editor", None)
    if editor is not None:
        _connect_dimension_fields(app, editor)


def _register_profile_inputs(app: Any, editor: GradientSpatialProfileEditor) -> None:
    app.inputs["g_profile_enabled"] = editor.enabled
    app.inputs["g_profile_axis"] = editor.axis
    app.inputs["g_profile_data"] = bind_profile_storage(editor)


def _connect_dimension_fields(app: Any, editor: GradientSpatialProfileEditor) -> None:
    for axis, key in (("x", "Gradient_lx"), ("y", "Gradient_ly"), ("z", "Gradient_lz")):
        field = app.inputs[key]
        field.textChanged.connect(
            lambda _text, selected=axis, source=field: editor.set_axis_length(
                selected, _field_float(source),
            )
        )


def _field_float(field: QLineEdit) -> float:
    try:
        return float(field.text())
    except ValueError:
        return 0.0


def _write_storage(editor: GradientSpatialProfileEditor, storage: QLineEdit) -> None:
    if editor._loading:
        return
    editor._save_axis()
    encoded = json.dumps(editor._profiles, sort_keys=True, separators=(",", ":"))
    if storage.text() != encoded:
        storage.setText(encoded)


def _restore_storage(editor: GradientSpatialProfileEditor, encoded: str) -> None:
    try:
        profiles = json.loads(encoded)
    except (TypeError, ValueError):
        return
    if not isinstance(profiles, dict):
        return
    editor._profiles = profiles
    editor._load_axis(str(editor.axis.currentData()))
