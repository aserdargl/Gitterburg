from __future__ import annotations

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from types import SimpleNamespace

import pyvista as pv
from PySide6.QtWidgets import QApplication, QDialogButtonBox, QGroupBox, QSplitter, QTextEdit
from source_behavior_fixtures import behavior_window  # noqa: F401

from ui_components.status_message_dialog import StatusMessageDialog
from ui_components.status_message_dialog_constants import (
    STATUS_MESSAGE_NOTIFICATIONS_TITLE,
    STATUS_MESSAGE_PRODUCT_TITLE,
)
from ui_components.status_product_information import format_status_product_information


class StatusMessageDialogTest(unittest.TestCase):
    """Regression checks for complete status-message display."""

    @classmethod
    def setUpClass(cls) -> None:
        """Create the shared offscreen Qt application."""
        cls.app = QApplication.instance() or QApplication([])

    def test_dialog_preserves_complete_message(self) -> None:
        """The old scrolling-bar truncation path must not affect dialog text."""
        message = "Detailed generation result " * 40
        dialog = StatusMessageDialog(message)
        self.assertEqual(message, dialog.message_view.toPlainText())
        self.assertTrue(dialog.message_view.isReadOnly())

    def test_dialog_places_each_status_section_on_its_own_line(self) -> None:
        """The full-message dialog must not retain the yellow bar's inline layout."""
        message = "Model: Gyroid | Density: 30% | Academic record: Operation=Normal"
        dialog = StatusMessageDialog(message)

        self.assertEqual(
            "Model: Gyroid\nDensity: 30%\nAcademic record: Operation=Normal",
            dialog.message_view.toPlainText(),
        )

    def test_dialog_removes_empty_legacy_sections(self) -> None:
        """Repeated separators must not recreate blank legacy rows."""
        dialog = StatusMessageDialog("Model: Gyroid |  | Equation: F=0")

        self.assertEqual("Model: Gyroid\nEquation: F=0", dialog.message_view.toPlainText())

    def test_dialog_shows_both_sections_with_a_central_divider(self) -> None:
        """The old single-pane path must not return after the split layout."""
        dialog = StatusMessageDialog("[WARNING] Mesh is open.", product_information="Product: Gyroid")
        splitter = dialog.findChild(QSplitter)
        titles = {panel.title() for panel in dialog.findChildren(QGroupBox)}

        self.assertIsNotNone(splitter)
        self.assertEqual(2, splitter.count())
        self.assertGreater(splitter.handleWidth(), 0)
        self.assertEqual({STATUS_MESSAGE_PRODUCT_TITLE, STATUS_MESSAGE_NOTIFICATIONS_TITLE}, titles)
        self.assertEqual(2, len(dialog.findChildren(QTextEdit)))

    def test_product_information_uses_current_model_properties(self) -> None:
        """The product panel must use model data instead of status-message parsing."""
        stats = SimpleNamespace(relative_density=0.3, porosity=0.7, surface_area=12.5, solid_volume=4.25)
        model = SimpleNamespace(
            title="Gyroid",
            description="Normal",
            stats=stats,
            grid_shape=(20, 21, 22),
            vertices=[1, 2, 3],
            faces=[1, 2],
        )

        text = format_status_product_information(model)

        self.assertIn("Product: Gyroid", text)
        self.assertIn("Relative Density: 30.00%", text)
        self.assertIn("Grid: 20 × 21 × 22", text)
        self.assertIn("Faces: 2", text)

    def test_product_information_separates_cad_density_and_stl_volume(self) -> None:
        surface = pv.Box(bounds=(0, 2, 0, 3, 0, 4)).triangulate()
        model = SimpleNamespace(
            stats=SimpleNamespace(relative_density=0.3, porosity=0.7, solid_volume=25.0),
            profile={"geometry_backend": "Native CAD"},
            step_native_source=SimpleNamespace(kind="brep"),
            vertices=surface.points,
            faces=surface.regular_faces,
        )

        text = format_status_product_information(model)

        self.assertIn("Volume Fraction: 0.3000", text)
        self.assertIn("Relative Density: 30.00%", text)
        self.assertIn("Porosity: 70.00%", text)
        self.assertIn("CAD Relative Density: 30.00%", text)
        self.assertIn("STL Solid Material Volume: 24.0000 mm", text)

    def test_open_stl_surface_has_no_solid_material_volume(self) -> None:
        surface = pv.Plane().triangulate()

        text = format_status_product_information(None, surface)

        self.assertIn("STL Solid Material Volume: -", text)


def test_information_button_toggles_dialog_and_all_close_paths_can_reopen(window):
    button = window.status_message_button
    assert not button.isChecked()
    for close_dialog in (
        lambda dialog: button.click(),
        lambda dialog: dialog.close(),
        lambda dialog: dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Close).click(),
    ):
        button.click()
        dialog = window._status_message_dialog
        assert dialog.isVisible()
        assert not dialog.isModal()
        assert button.isChecked()
        close_dialog(dialog)
        assert window._status_message_dialog is None
        assert not button.isChecked()


if __name__ == "__main__":
    unittest.main()
