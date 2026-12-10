"""Header commands retain their utility-only scope, order, and sizing."""
import pytest
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QWidget
from source_behavior_fixtures import clean_widgets as clean_widgets
from ui_components.main_window_form_mixin import MainWindowFormMixin
from ui_components.navigation_constants import MAIN_MODE_TAB_HEIGHT
from ui_components.navigation_styles import main_tab_action_style
from ui_components.workbench_toolbar import WorkbenchToolbar

class ToolbarFormHost(MainWindowFormMixin, QWidget):
    pass

@pytest.fixture
def toolbar(clean_widgets):
    host = ToolbarFormHost()
    host.header_frame = host
    host.open_sample_settings = lambda: host.calls.append("doe")
    host.open_theme_dialog = lambda: host.calls.append("settings")
    host.show_about = lambda: host.calls.append("about")
    host.show_academics = lambda: None
    host.set_language = lambda _: None
    host.open_region_studio = lambda: host.calls.append("regions")
    host.open_rustmesh = lambda: host.calls.append("rustmesh")
    host.window_pin_button = QWidget()
    host.calls = []
    builder = WorkbenchToolbar(host)
    builder._create_secondary_actions()
    builder._add_utility_actions(QHBoxLayout(host))
    return host

def test_top_toolbar_cannot_restore_duplicate_model_or_view_actions(toolbar):
    labels = [button.text() for button in toolbar.findChildren(QPushButton) if not button.isHidden()]
    assert set(labels) == {"", "Regions", "RustMesh", "About"}
    assert not toolbar.btn_settings.icon().isNull()
    assert not {"Generate", "P", "Fit", "Isometric", "Top", "Front"}.intersection(labels)

def test_about_remains_visible_immediately_before_settings(toolbar):
    layout = toolbar.layout()
    assert layout.indexOf(toolbar.btn_rustmesh) + 1 == layout.indexOf(toolbar.btn_about)
    assert layout.indexOf(toolbar.btn_about) + 1 == layout.indexOf(toolbar.btn_settings)
    toolbar.btn_about.click()
    toolbar.btn_settings.click()
    toolbar.btn_region_designer.click()
    toolbar.btn_rustmesh.click()
    toolbar.btn_doe.click()
    assert toolbar.calls == ["about", "settings", "regions", "rustmesh", "doe"]

@pytest.mark.parametrize("label", ["Regions", "RustMesh", "About", "Settings"])
def test_header_height_survives_repeated_form_normalization(toolbar, label):
    button = getattr(toolbar, {"Regions": "btn_region_designer", "RustMesh": "btn_rustmesh", "About": "btn_about", "Settings": "btn_settings"}[label])
    for _ in range(2):
        toolbar._apply_global_form_control_style()
        toolbar._normalize_button_layout()
        assert button.height() == MAIN_MODE_TAB_HEIGHT
        assert button.minimumHeight() == button.maximumHeight() == MAIN_MODE_TAB_HEIGHT

def test_utility_actions_share_main_tab_style_without_old_fallbacks(toolbar):
    for name in ("btn_region_designer", "btn_about", "btn_settings"):
        button = getattr(toolbar, name)
        assert button.styleSheet() == main_tab_action_style()
        assert button.objectName() == "MainTabAction"
        assert button.width() == (28 if name == "btn_settings" else 68)

def test_all_top_toolbar_buttons_share_the_main_tab_height(toolbar):
    for button in toolbar.findChildren(QPushButton):
        if not button.isHidden():
            assert button.minimumHeight() == button.maximumHeight() == MAIN_MODE_TAB_HEIGHT
