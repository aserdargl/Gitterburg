from __future__ import annotations

import unittest
from pathlib import Path
from unittest.mock import patch

from mode_catalog import MODE_TITLES, SUB_TABS
from services.application_edition_constants import (
    PUBLIC_RELEASE_CAD_MAIN_TAB_ID,
    PUBLIC_RELEASE_CAD_STUDIO_MODE,
)
from ui_components.main_window_mode_state_mixin import MainWindowModeStateMixin


ROOT = Path(__file__).resolve().parents[1]


class CadNavigationLayoutTest(unittest.TestCase):
    """Regression checks for CAD sub-tab navigation layout."""

    def test_cad_modes_use_standard_feature_catalog_path(self) -> None:
        """CAD modes must use the shared feature catalog without a local fork."""
        source = (ROOT / "ui_components" / "feature_catalog.py").read_text(encoding="utf-8")
        self.assertNotIn("CADSubTabGroup", source)
        self.assertNotIn("CAD Settings", source)
        self.assertNotIn("CAD_SUB_TAB_HEIGHT", source)
        self.assertNotIn('current_main_tab == "regions"', source)
        self.assertIn("for main_tab_id, category_label in app.main_tabs", source)
        self.assertIn("app.sub_tabs_by_main.get(main_tab_id", source)
        self.assertNotIn("QComboBox", source)

    def test_cad_catalog_keeps_expected_sub_tabs(self) -> None:
        """CAD must expose only Studio and Contacts."""
        self.assertEqual(["Region Studio", "Contacts"], SUB_TABS["regions"])

    def test_region_studio_uses_compact_display_name(self) -> None:
        """CAD navigation must display the Region Studio mode as Studio."""
        self.assertEqual("Studio", MODE_TITLES["Region Studio"])

    def test_removed_cad_sub_tabs_have_no_registry_or_page_fallback(self) -> None:
        """Removed CAD modes must not return through a hidden route."""
        registry = (ROOT / "ui_components" / "mode_page_registry.py").read_text(encoding="utf-8")
        pages = (ROOT / "ui_components" / "mode_pages.py").read_text(encoding="utf-8")
        self.assertNotIn("CAD_STRUCTURE", registry + pages)
        self.assertNotIn("_create_cad_structure_page", registry + pages)
        self.assertNotIn("_create_cad_sketch_page", registry + pages)

    def test_region_family_selection_uses_one_dropdown_path(self) -> None:
        """Studio family selection must not restore the duplicate quick buttons."""
        source = (ROOT / "ui_components" / "region_studio_contacts_mixin.py").read_text(encoding="utf-8")
        self.assertIn("family = _LightPopupComboBox()", source)
        self.assertIn("family.addItem(label, key)", source)
        self.assertNotIn("quick_buttons", source)
        self.assertNotIn("quick_btn", source)

    def test_regions_command_routes_inside_shared_workbench(self) -> None:
        """Regions must navigate to Studio instead of opening a dialog window."""
        toolbar = (ROOT / "ui_components" / "workbench_toolbar.py").read_text(encoding="utf-8")
        geometry = (ROOT / "ui_components" / "main_window_geometry_project_mixin.py").read_text(encoding="utf-8")
        self.assertIn("self.app.open_region_studio", toolbar)
        self.assertNotIn("btn_region_designer.setVisible(enabled)", toolbar)
        self.assertIn("QPushButton(text, self.app.header_frame)", toolbar)
        self.assertNotIn("open_region_designer", toolbar + geometry)
        self.assertNotIn("RegionDesignerDialog", geometry)
        self.assertNotIn("Region Designer...", toolbar)

    def test_region_studio_route_selects_cad_and_studio(self) -> None:
        """The central command must select the CAD family and embedded Studio page."""
        probe = _RegionRouteProbe()
        MainWindowModeStateMixin.open_region_studio(probe)
        self.assertEqual([PUBLIC_RELEASE_CAD_MAIN_TAB_ID], probe.main_tabs)
        self.assertEqual([PUBLIC_RELEASE_CAD_STUDIO_MODE], probe.modes)

    def test_region_project_route_reuses_embedded_studio(self) -> None:
        """Region project loading must not restore the separate dialog path."""
        probe = _RegionProjectRouteProbe()
        project = object()
        with patch("services.region_project_repository.load_region_project", return_value=project):
            MainWindowModeStateMixin.open_region_studio_project(probe, "sample.json")
        self.assertIs(project, probe.region_studio_project)
        self.assertEqual(["studio", "regions", "contacts", "preview"], probe.calls)


class _RegionRouteProbe:
    def __init__(self) -> None:
        self.main_tabs: list[str] = []
        self.modes: list[str] = []

    def switch_main_tab(self, value: str) -> None:
        self.main_tabs.append(value)

    def switch_sub_tab(self, value: str) -> None:
        self.modes.append(value)


class _RegionProjectRouteProbe(_RegionRouteProbe):
    def __init__(self) -> None:
        super().__init__()
        self.calls: list[str] = []
        self.page_builder = _RegionProjectPageBuilder(self.calls)
        self.status = _StatusProbe()

    def open_region_studio(self) -> None:
        self.calls.append("studio")


class _RegionProjectPageBuilder:
    def __init__(self, calls: list[str]) -> None:
        self.calls = calls

    def _region_studio_refresh_table(self) -> None:
        self.calls.append("regions")

    def _region_contacts_refresh(self) -> None:
        self.calls.append("contacts")

    def _show_region_import_preview(self) -> None:
        self.calls.append("preview")


class _StatusProbe:
    def setText(self, value: str) -> None:
        self.value = value


if __name__ == "__main__":
    unittest.main()
