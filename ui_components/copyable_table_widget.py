from __future__ import annotations

from PySide6.QtGui import QKeyEvent, QKeySequence
from PySide6.QtWidgets import QApplication, QAbstractItemView, QTableWidget

from constants import TABLE_COPY_COLUMN_SEPARATOR, TABLE_COPY_ROW_SEPARATOR


class CopyableTableWidget(QTableWidget):
    """Table widget with range selection and spreadsheet-style copy support."""

    def __init__(self, rows: int, columns: int) -> None:
        super().__init__(rows, columns)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectItems)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """Copy selected cells when the standard Copy shortcut is pressed."""
        if event.matches(QKeySequence.StandardKey.Copy):
            self.copy_selection_to_clipboard()
            return
        super().keyPressEvent(event)

    def copy_selection_to_clipboard(self) -> None:
        """Copy the selected table range to the application clipboard."""
        text = self.selected_cells_text()
        if text:
            QApplication.clipboard().setText(text)

    def selected_cells_text(self) -> str:
        """Return selected cells as tab-separated rows."""
        selected = self.selectedIndexes()
        if not selected:
            return ""
        rows = range(min(index.row() for index in selected), max(index.row() for index in selected) + 1)
        columns = range(min(index.column() for index in selected), max(index.column() for index in selected) + 1)
        return TABLE_COPY_ROW_SEPARATOR.join(self._row_text(row, columns) for row in rows)

    def _row_text(self, row: int, columns: range) -> str:
        return TABLE_COPY_COLUMN_SEPARATOR.join(self._cell_text(row, column) for column in columns)

    def _cell_text(self, row: int, column: int) -> str:
        item = self.item(row, column)
        return "" if item is None else item.text()
