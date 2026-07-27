from __future__ import annotations

import unittest
from pathlib import Path

from services.cad_structure_modes import (
    CAD_LATTICE_MODE,
    CAD_STRUCTURE_MODE_DEFINITIONS,
    CAD_TPMS_MODE,
    cad_structure_mode_definition,
)


ROOT = Path(__file__).resolve().parents[1]
MODE_STATE_PATH = ROOT / "ui_components" / "main_window_mode_state_mixin.py"
MODE_VALUE_PATH = ROOT / "ui_components" / "main_window_mode_value_mixin.py"
MODE_PAGES_PATH = ROOT / "ui_components" / "mode_pages.py"
GENERATION_CONSTANTS_PATH = ROOT / "ui_components" / "main_window_generation_constants.py"


class CadStructureModeTests(unittest.TestCase):
    """Regression checks for simple CAD structure tabs."""

    def test_cad_lattice_does_not_fallback_to_tpms_family(self) -> None:
        definition = cad_structure_mode_definition(CAD_LATTICE_MODE)
        self.assertEqual("lattice", definition.family)

    def test_cad_tpms_keeps_tpms_family(self) -> None:
        definition = cad_structure_mode_definition(CAD_TPMS_MODE)
        self.assertEqual("tpms", definition.family)

    def test_collector_uses_cad_definition_before_generic_family_path(self) -> None:
        source = MODE_VALUE_PATH.read_text(encoding="utf-8")
        cad_branch = source.index("if mode in CAD_STRUCTURE_MODE_DEFINITIONS:")
        generic_branch = source.index("self._collect_family_mode_values(mode)")
        self.assertLess(cad_branch, generic_branch)
        self.assertIn('"lattice_family": definition.family', source)
        self.assertIn("CAD_STRUCTURE_MODE_DEFINITIONS", source)
        self.assertIn(CAD_LATTICE_MODE, CAD_STRUCTURE_MODE_DEFINITIONS)

    def test_cad_tabs_do_not_restore_sample_geometry_inputs(self) -> None:
        source = MODE_PAGES_PATH.read_text(encoding="utf-8")
        cad_block = source.split("def _create_cad_structure_page", 1)[1].split("def _append_twist_note", 1)[0]

        self.assertNotIn("_add_cad_structure_dimensions", cad_block)
        self.assertNotIn("Sample Length", cad_block)
        self.assertNotIn("Boundary Shape", cad_block)

    def test_cad_tabs_generate_from_imported_region_project(self) -> None:
        source = GENERATION_CONSTANTS_PATH.read_text(encoding="utf-8")
        state_source = MODE_VALUE_PATH.read_text(encoding="utf-8")

        self.assertIn("*CAD_STRUCTURE_MODES", source)
        self.assertIn("def _prepare_cad_region_generation", state_source)
        self.assertIn("def _apply_cad_structure_mode_to_regions", state_source)

    def test_cad_auto_mesh_uses_imported_region_extents(self) -> None:
        source = MODE_STATE_PATH.read_text(encoding="utf-8")

        self.assertIn("return auto_mesh_spacing(*self._cad_region_project_extents())", source)
        self.assertIn("_load_imported_geometry(recipe.input)", source)

    def test_each_cad_structure_tab_has_import_button(self) -> None:
        source = MODE_PAGES_PATH.read_text(encoding="utf-8")
        cad_block = source.split("def _add_cad_structure_header", 1)[1].split("def _add_cad_structure_parameters", 1)[0]

        self.assertIn('self._region_studio_button("Import"', cad_block)
        self.assertIn("self._cad_structure_import(m)", cad_block)
        self.assertIn("def _ensure_cad_region_studio_state", cad_block)

    def test_cad_structure_tabs_use_density_thickness_toggle(self) -> None:
        page_source = MODE_PAGES_PATH.read_text(encoding="utf-8")
        state_source = MODE_VALUE_PATH.read_text(encoding="utf-8")
        cad_block = page_source.split("def _add_cad_structure_parameters", 1)[1].split("def _register_cad_structure_live_widgets", 1)[0]
        apply_block = state_source.split("def _apply_cad_structure_mode_to_regions", 1)[1]

        self.assertIn("_add_density_mode_input", cad_block)
        self.assertNotIn('self.add_input(group_layout, f"{mode}_dens"', cad_block)
        self.assertIn("self._with_density_thickness_control(mode", state_source)
        self.assertIn("recipe.thickness_control_mode", apply_block)
        self.assertIn("recipe.field_thickness", apply_block)


if __name__ == "__main__":
    unittest.main()
