from pathlib import Path

from PySide6.QtWidgets import QApplication

from constants import C_BTN_BLUE
from ui_components.button_factory import make_header_icon_button
from ui_components.coordinate_system_selector import CoordinateSystemSelector
from ui_components.icon_button_constants import ICON_BUTTON_MARKER, IconName


def _application() -> QApplication:
    return QApplication.instance() or QApplication([])


def test_coordinate_selector_exposes_three_icon_choices() -> None:
    """Coordinate selection must stay icon-only, exclusive, and accessible."""
    _application()
    labels = {"cartesian": "Cartesian", "cylindrical": "Cylindrical", "spherical": "Spherical"}
    selector = CoordinateSystemSelector(labels, "cylindrical")
    assert selector.current_system() == "cylindrical"
    assert all(not selector.button(system).text() for system in labels)
    assert all(selector.button(system).toolTip() for system in labels)
    assert all(selector.button(system).property(ICON_BUTTON_MARKER) for system in labels)


def test_coordinate_selector_changes_without_old_combo_path() -> None:
    """Clicking an icon must update and emit the selected system."""
    _application()
    labels = {"cartesian": "Cartesian", "cylindrical": "Cylindrical", "spherical": "Spherical"}
    selector = CoordinateSystemSelector(labels, "cartesian")
    changes: list[str] = []
    selector.systemChanged.connect(changes.append)
    selector.button("spherical").click()
    assert selector.current_system() == "spherical"
    assert changes == ["spherical"]


def test_header_icon_button_has_no_text_fallback() -> None:
    """Header icon commands must not restore their old visible text."""
    _application()
    button = make_header_icon_button(IconName.OPEN_PROJECT, "Open project", C_BTN_BLUE)
    assert button.text() == ""
    assert not button.icon().isNull()
    assert button.toolTip() == button.accessibleName() == "Open project"


def test_header_actions_do_not_restore_text_or_painted_settings_icon() -> None:
    """The removed text and locally painted settings paths must stay removed."""
    source = Path("ui_components/main_window_layout.py").read_text(encoding="utf-8")
    assert '_make_header_button("Open"' not in source
    assert '_make_header_button("Save"' not in source
    assert '_make_header_button("Upload"' not in source
    assert '_make_header_button("Clear"' not in source
    assert "def _settings_button_icon" not in source


def test_old_coordinate_combo_path_is_removed() -> None:
    """Coordinate dropdown code must not remain as a fallback path."""
    paths = Path("ui_components").glob("*.py")
    source = "\n".join(path.read_text(encoding="utf-8") for path in paths)
    assert "coordinate_selector_combos" not in source
    assert "_gradient_coord_combo" not in source
    assert "_create_coordinate_selector_combo" not in source
