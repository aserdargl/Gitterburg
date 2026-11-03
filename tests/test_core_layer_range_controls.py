
from source_behavior_fixtures import behavior_window  # noqa: F401
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QGridLayout, QLabel, QVBoxLayout, QWidget

from services.model_service_constants import (
    CORE_LAYER_CENTER_X_KEY,
    CORE_LAYER_DISTANCE_MAX_MM,
    CORE_LAYER_HEIGHT_KEY,
    CORE_LAYER_HEIGHT_Z_KEY,
    CORE_LAYER_LENGTH_X_KEY,
    CORE_LAYER_RANGE_FROM_KEY,
    CORE_LAYER_VOLUME_SHAPE_KEY,
)
from ui_components.core_layer_range_controls import (
    CoreBoundaryInput,
    attach_core_structure_range_controls,
    core_structure_range_bounds,
)
from ui_components.core_layer_volume_controls import CoreVolumeInput, attach_core_structure_volume_controls
from ui_components.fusion_structure_size_controls import attach_fusion_structure_size_controls
from services.fusion_mode_constants import nested_volume_default_size
from services.nested_fusion_constants import NESTED_FUSION_VOLUME_SHAPES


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


    def test_fusion_size_controls_are_left_aligned_and_compact(self) -> None:
        """Fusion XYZ controls must start at the card edge with tight gaps."""
        _ensure_app()
        structures = _structure_widgets(1)

        attach_fusion_structure_size_controls(structures)
        layout = structures[0]["layout"]
        row = layout.itemAt(layout.count() - 1).widget()
        grid = row.layout()
        labels = row.findChildren(QLabel)

        self.assertIsInstance(grid, QGridLayout)
        from ui_components.fusion_layout_constants import FUSION_CARD_SPACING, FUSION_SIZE_FIELD_WIDTH
        self.assertEqual(FUSION_CARD_SPACING, grid.horizontalSpacing())
        self.assertLessEqual(grid.horizontalSpacing(), 8)
        from ui_components.fusion_structure_size_controls import fusion_structure_size_widget_keys
        for key in fusion_structure_size_widget_keys():
            self.assertEqual(FUSION_SIZE_FIELD_WIDTH, structures[0][key].width())
        self.assertTrue(grid.alignment() & Qt.AlignLeft)
        self.assertTrue(all(label.alignment() & Qt.AlignLeft for label in labels))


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

    def test_coordinate_off_uses_size_controls_without_old_ranges(self) -> None:
        """Coordinate Off must expose size-only volumes and omit the old From path."""
        structures = _structure_widgets(2)

        attach_core_structure_volume_controls(structures, False, False, False)

        self.assertEqual(0.0, structures[0][CORE_LAYER_CENTER_X_KEY].value())
        self.assertEqual(10.0, structures[0][CORE_LAYER_LENGTH_X_KEY].value())
        self.assertFalse(structures[0][CORE_LAYER_CENTER_X_KEY].isVisible())
        self.assertNotIn(CORE_LAYER_RANGE_FROM_KEY, structures[0])

    def test_nested_controls_start_with_distinct_inner_to_outer_sizes(self) -> None:
        """Nested cards must start with a core and incremental outer layer sizes."""
        structures = _structure_widgets(3)

        attach_core_structure_volume_controls(
            structures, False, True, False, nested_volume_default_size,
        )

        sizes = [structure[CORE_LAYER_LENGTH_X_KEY].value() for structure in structures]
        self.assertEqual([10.0, 5.0, 5.0], sizes)

    def test_nested_controls_expose_each_z_height_and_xy_shapes(self) -> None:
        """Nested UI must expose one height for every XY-nested object."""
        structures = _structure_widgets(3)

        attach_core_structure_volume_controls(
            structures, False, True, False, nested_volume_default_size,
            NESTED_FUSION_VOLUME_SHAPES,
        )

        self.assertFalse(structures[0][CORE_LAYER_HEIGHT_KEY].isHidden())
        self.assertFalse(structures[1][CORE_LAYER_HEIGHT_KEY].isHidden())
        self.assertFalse(structures[2][CORE_LAYER_HEIGHT_KEY].isHidden())
        self.assertEqual(list(NESTED_FUSION_VOLUME_SHAPES), [structures[0][CORE_LAYER_VOLUME_SHAPE_KEY].itemText(index) for index in range(2)])

    def test_range_labels_keep_one_pixel_before_inputs(self) -> None:
        from ui_components.core_layer_range_controls import _make_structure_range_row
        row, start, end, height = _make_structure_range_row((0.0, 10.0), 10.0, None, None, True)
        layout = row.layout()
        self.assertEqual(1, layout.spacing())
        self.assertEqual(["From", "To", "Z"], [label.text() for label in row.findChildren(QLabel)])
        for index, field in ((1, start), (3, end), (5, height)):
            self.assertIs(layout.itemAt(index).widget(), field)
            label = layout.itemAt(index - 1).widget()
            self.assertNotEqual(label.minimumWidth(), label.maximumWidth())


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


def test_fusion_uses_only_per_structure_size_controls(window):
    window.switch_main_tab("fusion")
    mode = window.current_mode
    state = window._sequential_mode_state(mode)
    structures = getattr(window, state["structure_widgets_attr"])
    assert structures
    for structure in structures:
        assert CORE_LAYER_LENGTH_X_KEY in structure
        assert CORE_LAYER_HEIGHT_KEY in structure
        assert "range_from" not in structure
        assert "range_to" not in structure
        assert CORE_LAYER_CENTER_X_KEY not in structure
    assert f"{mode}_fusion_coordinates_enabled" not in window.inputs
    for merge in getattr(window, state["merge_widgets_attr"]):
        assert "boundary_position" not in merge


def test_fusion_cards_do_not_restore_manual_boundary_inputs(window):
    window.switch_main_tab("fusion")
    state = window._sequential_mode_state(window.current_mode)
    for merge in getattr(window, state["merge_widgets_attr"]):
        assert "boundary_position" not in merge
    for structure in getattr(window, state["structure_widgets_attr"]):
        assert not structure["layout"].parentWidget().findChildren(CoreBoundaryInput)


def test_core_layers_use_volume_controls_not_range_controls(window):
    from services.model_service_constants import CORE_LAYERS_MODE
    window.switch_main_tab("fusion")
    window.switch_sub_tab(CORE_LAYERS_MODE)
    state = window._sequential_mode_state(CORE_LAYERS_MODE)
    structures = getattr(window, state["structure_widgets_attr"])
    assert structures
    for structure in structures:
        assert isinstance(structure[CORE_LAYER_CENTER_X_KEY], CoreVolumeInput)
        assert isinstance(structure[CORE_LAYER_HEIGHT_KEY], CoreVolumeInput)
        assert "range_from" not in structure
        assert "range_to" not in structure
