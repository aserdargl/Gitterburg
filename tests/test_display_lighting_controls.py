from __future__ import annotations

from source_behavior_fixtures import behavior_window  # noqa: F401

import unittest

from ui_components.render_lighting import main_material_lighting, preview_light_intensities
from ui_components.render_mixin import RenderMixin




class DisplayLightingControlsTest(unittest.TestCase):
    """Regression checks for the Display Lighting slider."""



    def test_normal_lighting_updates_current_actor(self) -> None:
        """Lighting changes should update the existing normal render actor."""
        probe = _LightingProbe()
        probe.current_mesh_actor = _FakeActor(probe.prop)
        probe.on_lighting_changed(50)
        expected = main_material_lighting(50)
        self.assertEqual("flat", probe.prop.interpolation)
        self.assertAlmostEqual(expected.ambient, probe.prop.ambient)
        self.assertAlmostEqual(expected.diffuse, probe.prop.diffuse)
        self.assertEqual(1, probe.plotter.render_count)
        self.assertEqual(1, probe.preview_refresh_count)
        self.assertEqual(0, probe.apply_render_count)

    def test_designer_lighting_updates_current_lights(self) -> None:
        """Designer lights should change intensity without rebuilding the scene."""
        probe = _LightingProbe()
        lights = [_FakeLight(), _FakeLight(), _FakeLight(), _FakeLight()]
        probe.key_light = lights[0]
        probe.fill_lights = lights[1:]
        probe.on_lighting_changed(200)
        expected = preview_light_intensities(200)
        self.assertEqual(list(expected), [light.intensity for light in lights])
        self.assertEqual(1, probe.plotter.render_count)
        self.assertEqual(0, probe.apply_render_count)


class _LightingProbe(RenderMixin):
    def __init__(self) -> None:
        self.current_mesh = object()
        self.current_mesh_actor = None
        self.current_region_mesh_actors = []
        self.current_lighting = 100
        self.surface_mesh_edges_enabled = False
        self.designer_render_enabled = False
        self.key_light = None
        self.fill_lights = []
        self.plotter = _FakePlotter()
        self.prop = _FakeActorProperty()
        self.preview_refresh_count = 0
        self.apply_render_count = 0

    def _refresh_embedded_preview(self) -> None:
        self.preview_refresh_count += 1

    def apply_render_settings(self, reset_camera: bool) -> None:
        self.apply_render_count += 1


class _FakePlotter:
    def __init__(self) -> None:
        self.render_count = 0

    def render(self) -> None:
        self.render_count += 1


class _FakeActor:
    def __init__(self, prop: "_FakeActorProperty") -> None:
        self._prop = prop

    def GetProperty(self) -> "_FakeActorProperty":
        return self._prop


class _FakeActorProperty:
    def __init__(self) -> None:
        self.ambient = None
        self.diffuse = None
        self.specular = None
        self.interpolation = None

    def EdgeVisibilityOff(self) -> None:
        pass

    def SetOpacity(self, _value: float) -> None:
        pass

    def SetInterpolationToFlat(self) -> None:
        self.interpolation = "flat"

    def SetAmbient(self, value: float) -> None:
        self.ambient = value

    def SetDiffuse(self, value: float) -> None:
        self.diffuse = value

    def SetSpecular(self, value: float) -> None:
        self.specular = value

    def SetSpecularPower(self, _value: int) -> None:
        pass


class _FakeLight:
    def __init__(self) -> None:
        self.intensity = 0.0


if __name__ == "__main__":
    unittest.main()


def test_lighting_slider_uses_central_bounds(window):
    from ui_components.render_style_constants import LIGHTING_SLIDER_MIN, LIGHTING_SLIDER_MAX, LIGHTING_SLIDER_DEFAULT
    window._build_appearance_dialog()
    slider = window.lighting_slider
    assert (slider.minimum(), slider.maximum(), slider.value()) == (LIGHTING_SLIDER_MIN, LIGHTING_SLIDER_MAX, LIGHTING_SLIDER_DEFAULT)
    slider.setValue(LIGHTING_SLIDER_MIN)
    assert window.current_lighting == LIGHTING_SLIDER_MIN
    slider.setValue(LIGHTING_SLIDER_MAX)
    assert window.current_lighting == LIGHTING_SLIDER_MAX


def test_static_main_lighting_path_does_not_return():
    from unittest.mock import Mock
    from ui_components.render_mixin import RenderMixin
    owner = type("Owner", (RenderMixin,), {"designer_render_enabled": False, "surface_mesh_edges_enabled": False})()
    for value in (0, 50, 200):
        owner.current_lighting = value
        actor = Mock()
        owner._style_main_mesh_actor(actor)
        expected = main_material_lighting(value)
        prop = actor.GetProperty.return_value
        prop.SetAmbient.assert_called_once_with(expected.ambient)
        prop.SetDiffuse.assert_called_once_with(expected.diffuse)
        prop.SetSpecular.assert_called_once_with(expected.specular)
