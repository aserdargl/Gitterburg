from __future__ import annotations

from source_behavior_fixtures import behavior_window  # noqa: F401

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


    def test_cad_catalog_keeps_expected_sub_tabs(self) -> None:
        """CAD must expose only Studio and Contacts."""
        self.assertEqual(["Region Studio", "Contacts"], SUB_TABS["regions"])

    def test_region_studio_uses_compact_display_name(self) -> None:
        """CAD navigation must display the Region Studio mode as Studio."""
        self.assertEqual("Studio", MODE_TITLES["Region Studio"])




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
            task, commit = probe.pending
            self.assertEqual(["studio"], probe.calls)
            commit(task())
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


class _RegionProjectRouteProbe(_RegionRouteProbe, MainWindowModeStateMixin):
    def __init__(self) -> None:
        super().__init__()
        self.calls: list[str] = []
        self.page_builder = _RegionProjectPageBuilder(self.calls)
        self.status = _StatusProbe()

    def submit_background(self, _key, task, commit):
        self.pending = task, commit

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


def test_cad_modes_use_standard_feature_catalog_path():
    from types import SimpleNamespace
    from ui_components.feature_catalog import build_feature_routes
    host = SimpleNamespace(main_tabs=[("regions", "CAD"), ("lattice", "Lattice")], sub_tabs_by_main={"regions": ["Region Studio", "Contacts"], "lattice": ["Normal"]}, mode_titles={"Region Studio": "Studio"})
    routes = build_feature_routes(host)
    assert [(r.main_tab_id, r.category_label, r.mode, r.display_label) for r in routes] == [("regions", "CAD", "Region Studio", "Studio"), ("regions", "CAD", "Contacts", "Contacts"), ("lattice", "Lattice", "Normal", "Normal")]


def test_removed_cad_sub_tabs_have_no_registry_or_page_fallback(window):
    from types import SimpleNamespace
    from ui_components.mode_page_registry import DEFAULT_MODE_PAGE_REGISTRY
    owner = SimpleNamespace(app=SimpleNamespace(placeholder_modes=set()), _is_fusion_mode=lambda mode: False)
    for mode in ("CAD Structure", "CAD Sketch", "CAD_STRUCTURE"):
        assert not DEFAULT_MODE_PAGE_REGISTRY.resolve(owner, mode).matched
    assert not hasattr(window.page_builder, "_create_cad_structure_page")
    assert not hasattr(window.page_builder, "_create_cad_sketch_page")


def test_regions_command_routes_inside_shared_workbench(window):
    from PySide6.QtWidgets import QDialog
    before = set(window.findChildren(QDialog))
    window.btn_region_designer.click()
    assert window.current_main_tab == PUBLIC_RELEASE_CAD_MAIN_TAB_ID
    assert window.current_mode == PUBLIC_RELEASE_CAD_STUDIO_MODE
    assert window.btn_region_designer.parentWidget() is window.header_frame
    assert set(window.findChildren(QDialog)) == before


def test_region_family_selection_uses_one_dropdown_path(window):
    from services.region_project_domain import RegionRecipe
    from services.structure_family_visibility import VISIBLE_REGION_FAMILIES
    from PySide6.QtWidgets import QPushButton
    window.switch_main_tab("regions")
    window.switch_sub_tab("Region Studio")
    recipe = RegionRecipe("Region 1", "")
    window.region_studio_project.regions = [recipe]
    window.page_builder._region_studio_refresh_table()
    control = window.region_studio_controls[0]
    family = control["family"]
    assert [(family.itemData(i), family.itemText(i)) for i in range(family.count())] == list(VISIBLE_REGION_FAMILIES)
    assert not any(button.text() in {label for _, label in VISIBLE_REGION_FAMILIES} for button in control["card"].findChildren(QPushButton))
