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


def test_direct_cad_entrypoints_use_the_same_edition_policy(monkeypatch) -> None:
    """Embedded and command-line CAD paths must share the central gate."""
    toolbar_source = Path("ui_components/workbench_toolbar.py").read_text(encoding="utf-8")
    mode_source = Path("ui_components/main_window_mode_state_mixin.py").read_text(encoding="utf-8")

    assert "enabled = is_main_tab_available(PUBLIC_RELEASE_CAD_MAIN_TAB_ID)" in toolbar_source
    assert "btn_region_designer.setVisible(enabled)" not in toolbar_source
    assert "QPushButton(text, self.app.header_frame)" in toolbar_source
    assert "if not is_main_tab_available(PUBLIC_RELEASE_CAD_MAIN_TAB_ID)" in mode_source
    assert "self.app.open_region_studio" in toolbar_source
    import application_bootstrap as bootstrap
    from types import SimpleNamespace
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
