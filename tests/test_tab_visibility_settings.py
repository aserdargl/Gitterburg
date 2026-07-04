from pathlib import Path

def test_visibility_settings_services_are_removed() -> None:
    """Old Tick persistence services must not remain as a fallback path."""
    assert not Path("services/tab_visibility_settings.py").exists()
    assert not Path("services/research_visibility_settings.py").exists()


def test_navigation_has_no_optional_tab_hiding_path() -> None:
    """Optional main tabs must be directly accessible without a Tick setting."""
    source = Path("ui_components/navigation.py").read_text(encoding="utf-8")

    assert "set_optional_main_tabs_visible" not in source
    assert "_main_tab_is_visible" not in source
    assert "optional_tabs_visible" not in source
