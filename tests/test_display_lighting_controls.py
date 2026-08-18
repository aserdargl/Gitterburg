from __future__ import annotations

import unittest
from pathlib import Path

from ui_components.render_lighting import main_material_lighting, preview_light_intensities
from ui_components.render_mixin import RenderMixin


ROOT = Path(__file__).resolve().parents[1]
APPEARANCE_PATH = ROOT / "ui_components" / "appearance_section_mixin.py"
RENDER_CAMERA_PATH = ROOT / "ui_components" / "render_camera_scene_mixin.py"


class DisplayLightingControlsTest(unittest.TestCase):
    """Regression checks for the Display Lighting slider."""

    def test_lighting_slider_uses_central_bounds(self) -> None:
        """Display Lighting must not restore hard-coded slider bounds."""
        source = APPEARANCE_PATH.read_text(encoding="utf-8")
        block = source.split('self.lighting_label = QLabel("Lighting")', maxsplit=1)[1]
        block = block.split("self.matte_label", maxsplit=1)[0]
        self.assertIn("LIGHTING_SLIDER_MIN", block)
        self.assertIn("LIGHTING_SLIDER_MAX", block)
        self.assertIn("LIGHTING_SLIDER_DEFAULT", block)
        self.assertNotIn("setRange(0, 200)", block)
        self.assertNotIn("setValue(100)", block)

    def test_static_main_lighting_path_does_not_return(self) -> None:
        """Main actor material lighting must stay linked to current_lighting."""
        source = RENDER_CAMERA_PATH.read_text(encoding="utf-8")
        self.assertIn("main_material_lighting", source)
        self.assertNotIn("prop.SetAmbient(0.58)", source)
        self.assertNotIn("prop.SetDiffuse(0.58)", source)
        self.assertNotIn("prop.SetSpecular(0.02)", source)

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
