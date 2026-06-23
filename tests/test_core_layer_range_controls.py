import os
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

from services.model_service_constants import CORE_LAYER_DISTANCE_MAX_MM, CORE_LAYER_HEIGHT_Z_KEY
from ui_components.core_layer_range_controls import (
    CoreBoundaryInput,
    attach_core_structure_range_controls,
    core_structure_range_bounds,
)
from ui_components.core_layer_volume_controls import CoreVolumeInput


def _ensure_app() -> QApplication:
    """Return the existing Qt app or create one for widget tests."""
    app = QApplication.instance()
    return app if app is not None else QApplication([])


class CoreLayerRangeControlsTest(unittest.TestCase):
    """Regression checks for visible Core Layers structure ranges."""

    def test_structure_ranges_are_derived_from_merge_boundaries(self) -> None:
        """Structure ranges must map each merge boundary to adjacent cards."""
        ranges = core_structure_range_bounds([10.0, 20.0], 3)

        self.assertEqual([(0.0, 10.0), (10.0, 20.0), (20.0, 30.0)], ranges)

    def test_fusion_core_range_controls_use_existing_boundary_source(self) -> None:
        """Fusion Core ranges must keep using the existing boundary source."""
        fusion_source = Path("ui_components/fusion_pages.py").read_text(encoding="utf-8")
        card_source = Path("ui_components/fusion_card_builders.py").read_text(encoding="utf-8")

        self.assertIn("elif fusion_core_layers_enabled(builder, mode):", fusion_source)
        self.assertIn("attach_core_structure_range_controls(structure_widgets, merge_widgets, mode != CORE_LAYERS_MODE)", fusion_source)
        self.assertIn('"boundary_position": boundary_position', card_source)
        self.assertNotIn("boundary_row.addWidget(boundary_position)", card_source)

    def test_core_layers_use_volume_controls_not_range_controls(self) -> None:
        """Core Layers page must not reattach the old From/To range controls."""
        fusion_source = Path("ui_components/fusion_pages.py").read_text(encoding="utf-8")

        self.assertIn("attach_core_structure_volume_controls(structure_widgets)", fusion_source)
        self.assertIn("elif fusion_core_layers_enabled(builder, mode):", fusion_source)

    def test_boundary_input_displays_and_returns_millimeters(self) -> None:
        """Boundary input must keep physical millimeter values."""
        _ensure_app()
        field = CoreBoundaryInput(10.0, 0.0, 9999.0)

        self.assertEqual(field.text(), "10")
        field.setText("35")

        self.assertAlmostEqual(field.value(), 35.0)

    def test_boundary_input_accepts_values_greater_than_one(self) -> None:
        """Boundary input must accept millimeter values above one."""
        _ensure_app()
        field = CoreBoundaryInput(10.0, 0.0, 9999.0)

        field.setText("20")

        self.assertTrue(field.hasAcceptableInput())
        self.assertAlmostEqual(field.value(), 20.0)

    def test_core_volume_center_input_accepts_negative_coordinates(self) -> None:
        """Core volume center fields must support real coordinate positions."""
        _ensure_app()
        field = CoreVolumeInput(0.0, -CORE_LAYER_DISTANCE_MAX_MM)
        field.setText("-5")

        self.assertTrue(field.hasAcceptableInput())
        self.assertAlmostEqual(field.value(), -5.0)

    def test_core_boundary_source_is_plain_input_not_stepper(self) -> None:
        """Core boundary source must be the shared line-edit input."""
        range_source = Path("ui_components/core_layer_range_controls.py").read_text(encoding="utf-8")
        card_source = Path("ui_components/fusion_card_builders.py").read_text(encoding="utf-8")

        self.assertIn("class CoreBoundaryInput(QLineEdit)", range_source)
        self.assertIn("CoreBoundaryInput(value, CORE_LAYER_DISTANCE_MIN_MM, CORE_LAYER_DISTANCE_MAX_MM)", card_source)
        self.assertNotIn("QDoubleSpinBox()", card_source[card_source.index("def _make_boundary_position_spin"):])

    def test_boundary_inputs_chain_to_next_structure_from_field(self) -> None:
        """Each editable To boundary must drive the next read-only From field."""
        structures = _structure_widgets(3)
        merges = _merge_widgets([10.0, 20.0])

        attach_core_structure_range_controls(structures, merges)
        structures[0]["range_to"].setText("12")
        structures[1]["range_to"].setText("24")

        self.assertFalse(structures[0]["range_from"].isReadOnly())
        self.assertFalse(structures[0]["range_to"].isReadOnly())
        self.assertTrue(structures[1]["range_from"].isReadOnly())
        self.assertEqual("12", structures[1]["range_from"].text())
        self.assertFalse(structures[1]["range_to"].isReadOnly())
        self.assertTrue(structures[2]["range_from"].isReadOnly())
        self.assertEqual("24", structures[2]["range_from"].text())
        self.assertFalse(structures[2]["range_to"].isReadOnly())

    def test_first_from_and_final_to_fields_remain_editable(self) -> None:
        """Open endpoints must remain editable while middle From mirrors previous To."""
        structures = _structure_widgets(2)
        merges = _merge_widgets([10.0])

        attach_core_structure_range_controls(structures, merges)

        self.assertFalse(structures[0]["range_from"].isReadOnly())
        self.assertFalse(structures[0]["range_to"].isReadOnly())
        self.assertTrue(structures[1]["range_from"].isReadOnly())
        self.assertFalse(structures[1]["range_to"].isReadOnly())
        self.assertEqual("20", structures[1]["range_to"].text())

    def test_z_height_field_is_attached_to_each_structure(self) -> None:
        """Core ranges must expose a per-structure Z height input."""
        structures = _structure_widgets(2)
        merges = _merge_widgets([10.0])

        attach_core_structure_range_controls(structures, merges)

        self.assertIn(CORE_LAYER_HEIGHT_Z_KEY, structures[0])
        self.assertFalse(structures[0][CORE_LAYER_HEIGHT_Z_KEY].isReadOnly())

    def test_core_layers_can_skip_per_structure_z_height(self) -> None:
        """Core Layers must use the global Z height input instead of card-local Z."""
        structures = _structure_widgets(2)
        merges = _merge_widgets([10.0])

        attach_core_structure_range_controls(structures, merges, include_height_input=False)

        self.assertNotIn(CORE_LAYER_HEIGHT_Z_KEY, structures[0])


def _structure_widgets(count: int) -> list[dict[str, object]]:
    _ensure_app()
    widgets = []
    for _index in range(count):
        container = QWidget()
        widgets.append({"container": container, "layout": QVBoxLayout(container)})
    return widgets


def _merge_widgets(boundaries: list[float]) -> list[dict[str, object]]:
    _ensure_app()
    return [{"boundary_position": CoreBoundaryInput(value, 0.0, 9999.0)} for value in boundaries]


if __name__ == "__main__":
    unittest.main()
