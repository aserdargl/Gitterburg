from __future__ import annotations

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QTableWidgetItem, QTableWidgetSelectionRange

from ui_components.copyable_table_widget import CopyableTableWidget


class CopyableTableWidgetTest(unittest.TestCase):
    """Regression checks for spreadsheet-style table copying."""

    @classmethod
    def setUpClass(cls) -> None:
        """Ensure Qt widgets can be created during tests."""
        if QApplication.instance() is None:
            QApplication([])

    def test_selected_cells_text_uses_tab_separated_rows(self) -> None:
        """Selected rectangular ranges should copy in spreadsheet format."""
        table = CopyableTableWidget(2, 2)
        table.setItem(0, 0, QTableWidgetItem("0%"))
        table.setItem(0, 1, QTableWidgetItem("10.0"))
        table.setItem(1, 0, QTableWidgetItem("50%"))
        table.setItem(1, 1, QTableWidgetItem("20.0"))
        table.setRangeSelected(QTableWidgetSelectionRange(0, 0, 1, 1), True)
        self.assertEqual(table.selected_cells_text(), "0%\t10.0\n50%\t20.0")


if __name__ == "__main__":
    unittest.main()

