from pathlib import Path

from mode_catalog import MAIN_TABS, SUB_TABS
from services.application_edition_constants import PUBLIC_RELEASE_ENABLED_MAIN_TAB_IDS
from services.application_edition_policy import (
    available_main_tabs,
    available_sub_tabs,
)


def test_visibility_settings_services_are_removed() -> None:
    """Old Tick persistence services must not remain as a fallback path."""
    assert not Path("services/tab_visibility_settings.py").exists()
    assert not Path("services/research_visibility_settings.py").exists()


def test_every_catalog_tab_is_enabled() -> None:
    """The old release gate must not hide any main or sub-tab catalog."""
    main_tab_ids = {tab_id for tab_id, _label in MAIN_TABS}

    assert PUBLIC_RELEASE_ENABLED_MAIN_TAB_IDS == main_tab_ids
    assert available_main_tabs(MAIN_TABS) == MAIN_TABS
    assert available_sub_tabs(SUB_TABS) == SUB_TABS


def test_direct_cad_entrypoints_use_the_same_edition_policy() -> None:
    """Embedded and command-line CAD paths must share the central gate."""
    toolbar_source = Path("ui_components/workbench_toolbar.py").read_text(encoding="utf-8")
    mode_source = Path("ui_components/main_window_mode_state_mixin.py").read_text(encoding="utf-8")
    bootstrap_source = Path("application_bootstrap.py").read_text(encoding="utf-8")

    assert "enabled = is_main_tab_available(PUBLIC_RELEASE_CAD_MAIN_TAB_ID)" in toolbar_source
    assert "btn_region_designer.setVisible(enabled)" not in toolbar_source
    assert "QPushButton(text, self.app.header_frame)" in toolbar_source
    assert "if not is_main_tab_available(PUBLIC_RELEASE_CAD_MAIN_TAB_ID)" in mode_source
    assert "self.app.open_region_studio" in toolbar_source
    assert "if not is_main_tab_available(PUBLIC_RELEASE_CAD_MAIN_TAB_ID)" in bootstrap_source
    assert "region_project_path = None" in bootstrap_source


def test_ui_capture_includes_every_catalog_scenario() -> None:
    """Screenshot tooling must not silently hide re-enabled workspaces."""
    from tools.capture_ui_screenshots import SCENARIOS, _parse_scenarios

    captured_tab_ids = {scenario.main_tab for scenario in _parse_scenarios("all")}

    expected_tab_ids = {scenario.main_tab for scenario in SCENARIOS}
    assert captured_tab_ids == expected_tab_ids
