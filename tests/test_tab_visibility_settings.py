from pathlib import Path
from source_behavior_fixtures import clean_widgets as clean_widgets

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


def test_direct_cad_entrypoints_use_the_same_edition_policy(monkeypatch, clean_widgets):
    from types import SimpleNamespace
    from unittest.mock import Mock
    from PySide6.QtWidgets import QWidget
    from ui_components.workbench_toolbar import WorkbenchToolbar
    from ui_components.main_window_mode_state_mixin import MainWindowModeStateMixin
    import application_bootstrap as bootstrap
    host = QWidget()
    host.header_frame = host
    for name in ("open_sample_settings", "open_theme_dialog", "open_rustmesh", "show_about",
                 "show_academics", "set_language", "open_region_studio"):
        setattr(host, name, Mock())
    for enabled in (True, False):
        monkeypatch.setattr("ui_components.workbench_toolbar.is_main_tab_available", lambda _: enabled)
        builder = WorkbenchToolbar(host)
        builder._create_secondary_actions()
        button = host.btn_region_designer
        button.setParent(host)
        assert button.isEnabled() is enabled
        if enabled:
            button.click()
            host.open_region_studio.assert_called_once()
        monkeypatch.setattr("ui_components.main_window_mode_state_mixin.is_main_tab_available", lambda _: enabled)
        target = SimpleNamespace(switch_main_tab=Mock(), switch_sub_tab=Mock())
        MainWindowModeStateMixin.open_region_studio(target)
        assert target.switch_main_tab.call_count == int(enabled)
        assert target.switch_sub_tab.call_count == int(enabled)
    calls = []
    monkeypatch.setattr(bootstrap, "build_application", lambda _: SimpleNamespace())
    monkeypatch.setattr(bootstrap, "run_main_window", lambda *args: calls.append(args[-1]) or 0)
    for enabled, expected in ((True, "sample.json"), (False, None)):
        monkeypatch.setattr(bootstrap, "is_main_tab_available", lambda _, value=enabled: value)
        assert bootstrap.run_application(["app", "--region-project", "sample.json"], lambda: None, "test") == 0
        assert calls[-1] == expected


def test_ui_capture_includes_every_catalog_scenario() -> None:
    """Screenshot tooling must not silently hide re-enabled workspaces."""
    from tools.capture_ui_screenshots import SCENARIOS, _parse_scenarios

    captured_tab_ids = {scenario.main_tab for scenario in _parse_scenarios("all")}

    expected_tab_ids = {scenario.main_tab for scenario in SCENARIOS}
    assert captured_tab_ids == expected_tab_ids
