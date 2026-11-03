"""Standalone controls for the source-assertion conversion slice."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PySide6.QtWidgets import QWidget

from source_behavior_fixtures import clean_widgets as _clean_widgets

clean_widgets = _clean_widgets


@pytest.fixture
def region_card(clean_widgets):
    """Build one real region card with no application window or file loading."""
    from services.region_project_domain import RegionProject, RegionRecipe
    from ui_components.mode_pages import ModePageBuilder

    recipe = RegionRecipe("R1", "unused.stl", family="tpms", structure="Gyroid", preserve_shell_thickness=0.4)
    app = SimpleNamespace(region_studio_controls=[], region_studio_project=RegionProject(regions=[recipe]),
                          register_live_preview_widget=Mock(), live_preview_signal_binder=Mock(),
                          current_language="EN", inputs={}, current_main_tab="tpms")
    builder = ModePageBuilder(app)
    builder._region_studio_diagnostics = lambda recipe: {"label": "Closed", "tooltip": "", "can_split": False}
    card = builder._region_studio_region_card(0, recipe)
    yield builder, recipe, app.region_studio_controls[0], card


@pytest.fixture
def render_controls(clean_widgets, monkeypatch):
    """Create render settings without creating a VTK render window."""
    from ui_components.main_render_settings_window import MainRenderSettingsWindow

    owner = QWidget()
    owner.plotter = None
    owner.current_color = "#FFFFFF"
    owner.current_tone = 50
    owner._current_render_control_values = lambda: (50, 0, 45, 45)
    owner._set_render_settings_button_active = Mock()
    monkeypatch.setattr("ui_components.main_render_settings_window.bind_window_size_state", lambda *args: None)
    from services.result import Result
    from services.render_preset_state import RenderPresetCollection
    repository = Mock()
    repository.load.return_value = Result.ok(RenderPresetCollection())
    controls = MainRenderSettingsWindow(owner, repository)
    yield controls, owner
