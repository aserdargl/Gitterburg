from __future__ import annotations

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QComboBox

from services.tpms_morphology import TPMS_PHASE_A, TPMS_PHASE_B, TPMS_SHEET, TPMS_SOLID, TPMS_SURFACE
from ui_components.icon_button_constants import COORDINATE_ICON_BUTTON_SIZE, COORDINATE_SELECTOR_SPACING
from ui_components.tpms_morphology_selector import TpmsMorphologySelector

LABEL_COLUMN_WIDTH = 108
ROW_SPACING = 1


class TpmsMorphologySelectorTest(unittest.TestCase):
    """Behavior checks for the shared TPMS icon selector."""

    @classmethod
    def setUpClass(cls) -> None:
        """Create the Qt application required by selector widgets."""
        cls.application = QApplication.instance() or QApplication([])

    def test_morphologies_use_three_icon_buttons_without_dropdown(self) -> None:
        """The removed morphology dropdown must not return."""
        selector = self._selector(TPMS_SHEET)
        self.assertEqual({TPMS_SURFACE, TPMS_SHEET, TPMS_SOLID}, set(selector._morphology_buttons))
        self.assertEqual([], selector.findChildren(QComboBox))
        self.assertTrue(all(not button.icon().isNull() for button in selector._morphology_buttons.values()))

    def test_morphology_icons_share_coordinate_row_columns(self) -> None:
        """Morphology icons must use the coordinate row's size, gap, and left column."""
        selector = self._selector(TPMS_SHEET)
        buttons = list(selector._morphology_buttons.values())
        self.assertEqual(LABEL_COLUMN_WIDTH, selector._label.minimumWidth())
        self.assertTrue(all(button.width() == COORDINATE_ICON_BUTTON_SIZE for button in buttons))
        self.assertEqual(COORDINATE_SELECTOR_SPACING, buttons[1].x() - buttons[0].x() - buttons[0].width())

    def test_morphology_buttons_are_mutually_exclusive(self) -> None:
        """Selecting Solid must deactivate the previous Sheet choice."""
        changes = []
        selector = self._selector(TPMS_SHEET, changes)
        selector._morphology_buttons[TPMS_SOLID].click()
        self.assertFalse(selector._morphology_buttons[TPMS_SHEET].isChecked())
        self.assertEqual((TPMS_SOLID, TPMS_PHASE_A), changes[-1])

    def test_phase_button_is_only_visible_for_solid(self) -> None:
        """Surface and Sheet must not expose the Solid phase switch."""
        selector = self._selector(TPMS_SOLID)
        self.assertTrue(selector._phase_button.isVisibleTo(selector))
        selector._morphology_buttons[TPMS_SURFACE].click()
        self.assertFalse(selector._phase_button.isVisibleTo(selector))

    def test_phase_button_switches_between_phase_a_and_phase_b(self) -> None:
        """The compact phase control must emit the selected Solid network."""
        changes = []
        selector = self._selector(TPMS_SOLID, changes)
        selector._phase_button.click()
        self.assertEqual((TPMS_SOLID, TPMS_PHASE_B), changes[-1])

    def _selector(self, morphology: str, changes: list | None = None) -> TpmsMorphologySelector:
        changes = changes if changes is not None else []
        selector = TpmsMorphologySelector(
            morphology,
            TPMS_PHASE_A,
            lambda selected, phase: changes.append((selected, phase)),
            LABEL_COLUMN_WIDTH,
            ROW_SPACING,
        )
        selector.show()
        self.application.processEvents()
        return selector


if __name__ == "__main__":
    unittest.main()
