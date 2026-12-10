from __future__ import annotations

from source_behavior_fixtures import select_mode

import unittest

import numpy as np

from services.model_physical_thickness import (
    physical_thickness_for_threshold,
    threshold_for_physical_thickness,
)
from services.reported_physical_thickness import reported_physical_thickness
from services.model_service_constants import (
    FIELD_THICKNESS_KEY,
    THICKNESS_CONTROL_MODE_KEY,
)
from services.model_service_fields import _build_sequential_merge
from services.model_value_validator import validate_model_values
from ui_components.mode_value_collectors import (
    STRUCTURE_DENSITY_PROPERTY,
    collect_structure_values,
    structure_density_value,
)


import pytest
from source_behavior_fixtures import behavior_window  # noqa: F401


class HybridDensityThicknessTest(unittest.TestCase):
    """Regression checks for Hybrid density and thickness control."""

    @pytest.fixture(autouse=True)
    def _behavior_host(self, window):
        self.window = window

    def test_physical_thickness_conversion_round_trips(self) -> None:
        """The shared density/thickness conversion must use one gradient model."""
        grids = _regular_grids()
        field = grids[0]
        mask = np.ones(field.shape, dtype=bool)
        threshold = threshold_for_physical_thickness(field, mask, *grids, 0.8)
        result = physical_thickness_for_threshold(field, mask, *grids, threshold)
        self.assertAlmostEqual(0.8, result)

    def test_reported_thickness_uses_user_value_in_thickness_mode(self) -> None:
        """Status thickness must preserve the physical value entered by the user."""
        grids = _regular_grids()
        values = {THICKNESS_CONTROL_MODE_KEY: "thickness", FIELD_THICKNESS_KEY: 0.72}

        result = reported_physical_thickness(
            values, grids[0], 0.0, np.ones(grids[0].shape, dtype=bool), *grids
        )

        self.assertEqual(0.72, result)

    def test_reported_thickness_is_derived_from_density_threshold(self) -> None:
        """Density mode must report a physical thickness instead of zero timing data."""
        grids = _regular_grids()
        mask = np.ones(grids[0].shape, dtype=bool)
        threshold = threshold_for_physical_thickness(grids[0], mask, *grids, 0.8)

        result = reported_physical_thickness(
            {THICKNESS_CONTROL_MODE_KEY: "density"}, grids[0], threshold, mask, *grids
        )

        self.assertAlmostEqual(0.8, result)

    def test_hybrid_card_values_include_thickness_without_cell_control(self) -> None:
        """Hybrid cards must carry thickness mode even without per-card Cell input."""
        region = _hybrid_region()
        values = collect_structure_values(
            [region],
            lambda _region: "tpms",
            lambda *_args: "#fff",
            structure_density_value,
        )
        self.assertEqual("thickness", values[0][THICKNESS_CONTROL_MODE_KEY])
        self.assertEqual(0.6, values[0][FIELD_THICKNESS_KEY])
        self.assertNotIn("cell", values[0])

    def test_hybrid_description_lists_each_structure_thickness(self) -> None:
        """Density and thickness generated structures must both report thickness."""
        description = _hybrid_description()
        self.assertIn("S1 (tpms, thickness~", description)
        self.assertIn("S2 (tpms, thickness=0.4 mm)", description)

    def test_hybrid_validator_uses_thickness_instead_of_stale_density(self) -> None:
        """Thickness mode must not return to the old density-only validation path."""
        values = _hybrid_values()
        validate_model_values("Hybrid", values)
        values["structures"][0][FIELD_THICKNESS_KEY] = 0.0
        with self.assertRaisesRegex(ValueError, "Structure 1 thickness"):
            validate_model_values("Hybrid", values)

    def test_hybrid_card_renders_shared_mode_control(self):
        w = self.window
        select_mode(w, "lattice", "Hybrid")
        region = w.sequential_pages["Hybrid"].structures[0]
        button = region["density_mode"]
        self.assertTrue(button.isCheckable())
        button.setChecked(False)
        self.assertEqual("Thickness", button.text())
        # Compact Hybrid cards drop the separate label; the mode button and
        # the field placeholder carry the active quantity.
        self.assertIsNone(region["density_label"])
        self.assertEqual("Thick.", region["density"].placeholderText())
        button.setChecked(True)
        self.assertEqual("Density", button.text())
        self.assertEqual("Density", region["density"].placeholderText())

    def test_fusion_structure_rows_identify_density_and_cell_controls(self):
        from PySide6.QtWidgets import QLabel, QCheckBox

        w = self.window
        select_mode(w, "fusion", "Fusion")
        region = w.sequential_pages["Fusion"].structures[0]
        density = region["density"]
        cell = region["cell"]
        from source_behavior_fixtures import containing_layout

        row = containing_layout(density.parentWidget().layout(), density)
        self.assertLess(row.indexOf(region["density_mode"]), row.indexOf(density))
        labels = [
            x for x in cell.parentWidget().findChildren(QLabel) if x.text() == "Cell"
        ]
        self.assertEqual(1, len(labels))
        self.assertLess(row.indexOf(labels[0]), row.indexOf(cell))
        self.assertFalse(
            any(
                "equation" in c.text().lower()
                for c in region["frame"].findChildren(QCheckBox)
            )
        )

    def test_fusion_equation_choice_uses_structure_dropdown(self):
        w = self.window
        select_mode(w, "fusion", "Fusion")
        region = w.sequential_pages["Fusion"].structures[0]
        combo = region["tpms"]
        editor = region["eq"]
        self.assertEqual("Equation", combo.itemText(combo.count() - 1))
        combo.setCurrentIndex(0)
        self.assertTrue(editor.isHidden())
        combo.setCurrentIndex(combo.count() - 1)
        self.assertFalse(editor.isHidden())
        combo.setCurrentIndex(0)
        self.assertTrue(editor.isHidden())

    def test_standard_mode_equation_choice_uses_structure_dropdown(self):
        w = self.window
        select_mode(w, "lattice", "Normal")
        combo = w.inputs["Normal_type"]
        editor = w.inputs["Normal_custom_eq"]
        self.assertEqual("Equation", combo.itemText(combo.count() - 1))
        combo.setCurrentIndex(combo.count() - 1)
        self.assertFalse(editor.isHidden())
        combo.setCurrentIndex(0)
        self.assertTrue(editor.isHidden())

    def test_fusion_ignores_removed_contact_tolerance_value(self) -> None:
        """Old Fusion contact_tolerance data must not change generated fields."""
        x_grid, y_grid, z_grid = _regular_grids()
        mask = np.ones(x_grid.shape, dtype=bool)
        structures = [
            _structure("S1", "density", 35.0, 1.0),
            _structure("S2", "density", 55.0, 1.0),
        ]
        base = _build_sequential_merge(
            "Fusion",
            structures,
            [{"method": "smoothstep"}],
            "Z",
            x_grid,
            y_grid,
            z_grid,
            x_grid,
            y_grid,
            z_grid,
            [2.0, 2.0, 2.0],
            mask,
        )
        stale = _build_sequential_merge(
            "Fusion",
            structures,
            [{"method": "smoothstep", "contact_tolerance": 0.9}],
            "Z",
            x_grid,
            y_grid,
            z_grid,
            x_grid,
            y_grid,
            z_grid,
            [2.0, 2.0, 2.0],
            mask,
        )

        np.testing.assert_allclose(stale[0], base[0])


class _TextControl:
    def __init__(self, text: str, properties: dict[str, object] | None = None) -> None:
        self._text = text
        self._properties = properties or {}

    def text(self) -> str:
        return self._text

    def property(self, key: str) -> object:
        return self._properties.get(key)


class _ToggleControl:
    def __init__(self, checked: bool) -> None:
        self._checked = checked

    def isChecked(self) -> bool:
        return self._checked


class _ComboControl:
    def currentData(self) -> None:
        return None

    def currentText(self) -> str:
        return "Gyroid"


class _EquationControl:
    def toPlainText(self) -> str:
        return ""


def _hybrid_region() -> dict[str, object]:
    density = _TextControl(
        "0.6", {STRUCTURE_DENSITY_PROPERTY: "35", FIELD_THICKNESS_KEY: "0.6"}
    )
    return {
        "name": _TextControl("S1"),
        "tpms": _ComboControl(),
        "density_mode": _ToggleControl(False),
        "density": density,
        "custom": _ToggleControl(False),
        "eq": _EquationControl(),
    }


def _regular_grids() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    axis = np.linspace(-1.0, 1.0, 5, dtype=np.float32)
    return np.meshgrid(axis, axis, axis, indexing="ij")


def _hybrid_description() -> str:
    x_grid, y_grid, z_grid = _regular_grids()
    structures = [
        _structure("S1", "density", 50.0, 1.0),
        _structure("S2", "thickness", 0.0, 0.4),
    ]
    result = _build_sequential_merge(
        "Hybrid",
        structures,
        [{"method": "smoothstep"}],
        "Z",
        x_grid,
        y_grid,
        z_grid,
        x_grid,
        y_grid,
        z_grid,
        [2.0, 2.0, 2.0],
        np.ones(x_grid.shape, dtype=bool),
    )
    return result[3]


def _structure(
    name: str, mode: str, density: float, thickness: float
) -> dict[str, object]:
    return {
        "name": name,
        "family": "tpms",
        "tpms": "Gyroid",
        "density": density,
        THICKNESS_CONTROL_MODE_KEY: mode,
        FIELD_THICKNESS_KEY: thickness,
    }


def _hybrid_values() -> dict[str, object]:
    structures = [
        _structure("S1", "thickness", 0.0, 0.6),
        _structure("S2", "density", 35.0, 1.0),
    ]
    return {
        "length": 10.0,
        "width": 10.0,
        "height": 10.0,
        "mesh": 1.0,
        "cell": 5.0,
        "boundary": "Cuboid",
        "radius": 0.0,
        "structures": structures,
        "merge_regions": [{"method": "smoothstep"}],
    }


if __name__ == "__main__":
    unittest.main()
