from pathlib import Path
import json

from constants import OPTIONAL_MAIN_TAB_LABELS
from services.tab_visibility_settings import load_optional_tabs_visible, save_optional_tabs_visible
from ui_components.navigation import NavigationBuilder


def test_optional_tabs_default_to_hidden(tmp_path: Path) -> None:
    """Optional edition tabs must be hidden on a clean user installation."""
    visible = load_optional_tabs_visible(tmp_path / "missing.json")

    assert not visible


def test_tick_setting_persists_as_one_value(tmp_path: Path) -> None:
    """Saved Tick choices must round-trip through the central settings service."""
    state_file = tmp_path / "tabs.json"

    save_optional_tabs_visible(False, state_file)

    assert not load_optional_tabs_visible(state_file)


def test_invalid_tick_state_uses_hidden_default(tmp_path: Path) -> None:
    """A damaged settings file must not expose edition-only tabs."""
    state_file = tmp_path / "tabs.json"
    state_file.write_text("not-json", encoding="utf-8")

    assert not load_optional_tabs_visible(state_file)


def test_legacy_multi_tab_state_migrates_to_one_hidden_value(tmp_path: Path) -> None:
    """Any legacy hidden tab must migrate to the shared hidden state."""
    state_file = tmp_path / "tabs.json"
    legacy = {tab_id: tab_id != "fusion" for tab_id in OPTIONAL_MAIN_TAB_LABELS}
    state_file.write_text(json.dumps(legacy), encoding="utf-8")

    assert not load_optional_tabs_visible(state_file)


def test_hiding_active_optional_tab_switches_to_visible_tab() -> None:
    """Hiding the active tab must select the first remaining visible tab."""
    app = _NavigationProbe()

    NavigationBuilder(app).set_optional_main_tabs_visible(False)

    assert not any(button.visible for button in app.main_tab_buttons.values())
    assert app.current_main_tab == "lattice"


class _NavigationProbe:
    def __init__(self) -> None:
        optional_tabs = list(OPTIONAL_MAIN_TAB_LABELS.items())
        self.main_tabs = [("lattice", "Lattice"), *optional_tabs]
        self.optional_tabs_visible = False
        self.main_tab_buttons = {tab_id: _ButtonProbe() for tab_id in OPTIONAL_MAIN_TAB_LABELS}
        self.current_main_tab = "fusion"

    def switch_main_tab(self, tab_id: str) -> None:
        self.current_main_tab = tab_id


class _ButtonProbe:
    def __init__(self) -> None:
        self.visible = True

    def setVisible(self, visible: bool) -> None:
        self.visible = bool(visible)
