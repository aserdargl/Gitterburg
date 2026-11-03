"""Render controls preserve the user's axes state across mesh refreshes."""

import pytest
from source_behavior_fixtures import clean_widgets as _clean_widgets

clean_widgets = _clean_widgets
from source_slice_ui_fixtures import render_controls as _render_controls

render_controls = _render_controls


def test_render_axes_toggle_starts_off(render_controls):
    controls, owner = render_controls
    assert not controls._cb_axes.isChecked()
    assert controls._axes_actor is None
    assert not getattr(owner, "render_settings_axes_actor", None)


@pytest.mark.parametrize("checked", [True, False])
def test_mesh_refresh_does_not_force_axes_back_on(render_controls, checked):
    controls, owner = render_controls
    controls._cb_axes.blockSignals(True)
    controls._cb_axes.setChecked(checked)
    controls._cb_axes.blockSignals(False)
    for mesh in (object(), None):
        owner.current_vedo_mesh = mesh
        controls.refresh_target()
        assert controls._cb_axes.isChecked() == checked
        assert controls._cb_axes.isEnabled() == (mesh is not None)
