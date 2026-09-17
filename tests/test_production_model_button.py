"""Exercise actual menu actions and shared backend value collection."""

import os
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication
from ui_components.production_model_button import build_production_model_button
from ui_components.main_window_mode_value_mixin import MainWindowModeValueMixin


def test_menu_switches_shared_generation_values_and_restores_mesh():
    """Selected actions must change generated requests while keeping Mesh as default."""
    app = QApplication.instance() or QApplication([])
    owner = SimpleNamespace(_mode_values_before_z_origin=lambda mode: {}, _with_z_origin=lambda mode, values: values)
    button = build_production_model_button(owner)
    assert button.text() == "Model: Mesh"
    mesh, cad = button.menu().actions()[:2]
    assert cad.text() == "CAD (B-Rep)"
    assert mesh.isChecked() and not cad.isChecked()
    cad.trigger()
    assert button.text() == "Model: CAD"
    assert MainWindowModeValueMixin._collect_mode_values(owner, "Normal")["production_model"] == "cad"
    assert cad.isChecked() and not mesh.isChecked()
    mesh.trigger()
    assert button.text() == "Model: Mesh"
    assert MainWindowModeValueMixin._collect_mode_values(owner, "Normal")["production_model"] == "mesh"
    button.deleteLater()
    app.processEvents()


def test_user_surface_tolerance_reaches_shared_requests():
    """Typing the physical target must propagate to every mode collection."""
    from services.cad_surface_settings import CAD_SURFACE_TOLERANCE_KEY, cad_surface_tolerance

    app = QApplication.instance() or QApplication([])
    owner = SimpleNamespace(_mode_values_before_z_origin=lambda mode: {}, _with_z_origin=lambda mode, values: values)
    button = build_production_model_button(owner)
    editor = owner.cad_surface_tolerance_input
    assert editor.text() == ""
    editor.setText("0.0025")
    request = MainWindowModeValueMixin._collect_mode_values(owner, "Normal")
    assert request[CAD_SURFACE_TOLERANCE_KEY] == .0025
    assert cad_surface_tolerance(request).value == .0025
    button.deleteLater()
    app.processEvents()


def test_selected_label_and_chevron_survive_style_refresh():
    """Restoring CAD and refreshing appearance must preserve the selected label and menu icon."""
    from ui_components.command_button import configure_command_button, refresh_command_button
    from services.production_model_constants import PRODUCTION_BUTTON_WIDTH

    app = QApplication.instance() or QApplication([])
    button = build_production_model_button(SimpleNamespace(production_model="cad"))
    configure_command_button(button, PRODUCTION_BUTTON_WIDTH)
    refresh_command_button(button)
    assert button.text() == "Model: CAD"
    assert button.menu().actions()[1].isChecked()
    assert button.property("commandMenu") is True
    assert "dropdown_chevron.svg" in button.styleSheet()
    button.deleteLater()
    app.processEvents()
