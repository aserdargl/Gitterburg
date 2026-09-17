from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QWidget

from ui_components.main_window_form_mixin import MainWindowFormMixin
from ui_components.navigation_constants import MAIN_MODE_TAB_HEIGHT
from ui_components.workbench_toolbar import WorkbenchToolbar


class ToolbarFormHost(MainWindowFormMixin, QWidget):
    """Exercise toolbar actions through the actual form normalization paths."""


ROOT = Path(__file__).resolve().parents[1]


def test_top_toolbar_cannot_restore_duplicate_model_or_view_actions() -> None:
    """Keep model and camera commands in their existing contextual controls."""
    toolbar = (ROOT / "ui_components" / "workbench_toolbar.py").read_text(encoding="utf-8")
    assert "_add_model_actions" not in toolbar
    assert "_add_view_actions" not in toolbar
    assert "_output_command" not in toolbar


def test_contextual_model_and_camera_controls_remain_available() -> None:
    """Removing top duplicates must preserve the shared lower and right controls."""
    sticky = (ROOT / "ui_components" / "sticky_actions_bar.py").read_text(encoding="utf-8")
    layout = (ROOT / "ui_components" / "main_window_layout.py").read_text(encoding="utf-8")
    assert "owner.sticky_preview_btn" in sticky
    assert "owner.sticky_output_btn" in sticky
    assert "CAMERA_VIEW_BUTTON_NAMES" in layout


def test_about_remains_visible_immediately_before_settings() -> None:
    """About must stay on the toolbar directly before Settings."""
    toolbar = (ROOT / "ui_components" / "workbench_toolbar.py").read_text(encoding="utf-8")
    assert 'self.app.btn_about = self._main_tab_action("About", self.app.show_about)' in toolbar
    about_position = toolbar.index("layout.addWidget(self.app.btn_about)")
    settings_position = toolbar.index("layout.addWidget(self.app.btn_settings)")
    assert about_position < settings_position


def test_utility_actions_share_main_tab_style_without_old_fallbacks() -> None:
    """Settings, Regions, and About must use one main-tab appearance path."""
    toolbar = (ROOT / "ui_components" / "workbench_toolbar.py").read_text(encoding="utf-8")
    for label in ("Settings", "Regions", "About"):
        assert f'_main_tab_action("{label}"' in toolbar
    assert "button.setStyleSheet(main_tab_action_style())" in toolbar
    assert "def _icon_button" not in toolbar
    assert '_command("Regions"' not in toolbar


def test_all_top_toolbar_buttons_share_the_main_tab_height() -> None:
    """Every visible toolbar button must follow the main-tab row height."""
    toolbar = (ROOT / "ui_components" / "workbench_toolbar.py").read_text(encoding="utf-8")
    constants = (ROOT / "ui_components" / "feature_workbench_constants.py").read_text(encoding="utf-8")
    assert "button.setFixedSize(WORKBENCH_PROJECT_ICON_BUTTON_WIDTH, MAIN_MODE_TAB_HEIGHT)" in toolbar
    assert "button.setFixedSize(MAIN_MODE_TAB_TOTAL_WIDTH, MAIN_MODE_TAB_HEIGHT)" in toolbar
    assert "WORKBENCH_PROJECT_ICON_BUTTON_SIZE" not in constants
    assert "def _command" not in toolbar


@pytest.mark.parametrize("label", ["Regions", "About", "Settings"])
def test_header_height_survives_repeated_form_normalization(label: str) -> None:
    """Global form and theme normalization must preserve the toolbar height."""
    application = QApplication.instance() or QApplication([])
    host = ToolbarFormHost()
    button = WorkbenchToolbar(host)._main_tab_action(label, lambda: None)
    button.setParent(host)
    for _ in range(2):
        host._apply_global_form_control_style()
        host._normalize_button_layout()
        application.processEvents()
        assert button.height() == MAIN_MODE_TAB_HEIGHT
        assert button.minimumHeight() == button.maximumHeight() == MAIN_MODE_TAB_HEIGHT
    host.close()
