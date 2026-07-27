"""Regression tests for Texture Mapping & Blend controls."""

from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

from ui_components.custom_widgets import _NoScrollSlider
from ui_components.texture_studio_mixin import TextureStudioPageMixin


def test_mapping_sliders_keep_the_existing_steppers_synchronized() -> None:
    """Every mapping stepper must remain the value source for its slider."""
    QApplication.instance() or QApplication([])
    host = QWidget()
    controls = TextureStudioPageMixin()._add_texture_mapping_controls(QVBoxLayout(host))
    sliders = host.findChildren(_NoScrollSlider)
    assert len(sliders) == len(controls)
    seam_slider = host.findChild(_NoScrollSlider, "texture_transition_smoothing_slider")
    value_changes = []
    controls["transition_smoothing"].valueChanged.connect(value_changes.append)
    seam_slider.setValue(75)
    assert controls["transition_smoothing"].value() == 0.75
    assert value_changes == [0.75]
    controls["transition_smoothing"].setValue(0.25)
    assert seam_slider.value() == 25
