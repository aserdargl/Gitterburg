from __future__ import annotations

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QToolButton
from ui_components.custom_widgets import _NoScrollComboBox

from services.tpms_morphology import TPMS_PHASE_A, TPMS_PHASE_B, TPMS_SHEET, TPMS_SOLID, TPMS_SURFACE
from ui_components.tpms_morphology_selector import MORPHOLOGY_OPTIONS, TpmsMorphologySelector

class TpmsMorphologySelectorTest(unittest.TestCase):
    """Behavior checks for the shared TPMS morphology dropdown button."""

    @classmethod
    def setUpClass(cls) -> None:
        """Create the Qt application required by selector widgets."""
        cls.application = QApplication.instance() or QApplication([])

    def test_menu_exposes_sheet_networks_and_zero_thickness_surface(self) -> None:
        """The menu must expose both structural forms and the non-solid reference."""
        selector = self._selector(TPMS_SHEET)
        labels = [label for label, _morphology, _phase in MORPHOLOGY_OPTIONS]
        self.assertEqual(labels, [selector._combo.itemText(index) for index in range(selector._combo.count())])
        self.assertEqual(0, len(selector.findChildren(QToolButton)))
        self.assertIsInstance(selector._combo, _NoScrollComboBox)

    def test_network_a_maps_to_existing_solid_phase_a_contract(self) -> None:
        """The renamed Network choice must preserve the established generator contract."""
        changes = []
        selector = self._selector(TPMS_SHEET, changes)
        selector._combo.setCurrentText("Network A")
        self.assertEqual("Network A", selector._combo.currentText())
        self.assertEqual((TPMS_SOLID, TPMS_PHASE_A), changes[-1])

    def test_network_b_selects_the_complementary_labyrinth(self) -> None:
        """Network B must retain the complementary solid phase selection."""
        changes = []
        selector = self._selector(TPMS_SOLID, changes)
        selector._combo.setCurrentText("Network B")
        self.assertEqual((TPMS_SOLID, TPMS_PHASE_B), changes[-1])

    def test_zero_thickness_surface_selects_existing_surface_mode(self) -> None:
        """The displayed label must select the existing zero-thickness Surface mode."""
        changes = []
        selector = self._selector(TPMS_SHEET, changes)
        selector._combo.setCurrentText("Zero-Thickness Surface")
        self.assertEqual("Zero-Thickness Surface", selector._combo.currentText())
        self.assertEqual((TPMS_SURFACE, TPMS_PHASE_A), changes[-1])

    def test_restoring_selection_does_not_emit_change(self) -> None:
        """Restoring saved morphology must not trigger generation callbacks."""
        changes = []
        selector = self._selector(TPMS_SHEET, changes)
        selector.set_selection(TPMS_SOLID, TPMS_PHASE_B)
        self.assertEqual("Network B", selector._combo.currentText())
        self.assertEqual([], changes)

    def _selector(self, morphology: str, changes: list | None = None) -> TpmsMorphologySelector:
        changes = changes if changes is not None else []
        selector = TpmsMorphologySelector(
            morphology,
            TPMS_PHASE_A,
            lambda selected, phase: changes.append((selected, phase)),
            _NoScrollComboBox(),
        )
        selector.show()
        self.application.processEvents()
        return selector


if __name__ == "__main__":
    unittest.main()
