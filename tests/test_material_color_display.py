from __future__ import annotations

import unittest
from pathlib import Path
from types import SimpleNamespace

from constants import DISPLAY_TONE_SLIDER_ABS_MAX, MATERIAL_COLOR_SWATCHES, MODEL_COLOR
from ui_components.appearance_section_mixin import AppearanceSectionMixin
from ui_components.custom_widgets import _azimuth_to_slider, _compute_display_color, _elevation_to_slider
from ui_components.main_window_state_constants import (
    DEFAULT_CURRENT_LIGHTING,
    DEFAULT_CURRENT_TONE,
    DEFAULT_DESIGNER_RENDER_ENABLED,
    DEFAULT_LIGHT_AZIMUTH_DEGREES,
    DEFAULT_LIGHT_ELEVATION_DEGREES,
    DEFAULT_MATERIAL_METALLIC,
    DEFAULT_MATERIAL_ROUGHNESS,
    DEFAULT_SECTION_AXIS,
)
from ui_components.render_style_constants import SURFACE_MESH_EDGE_COLOR, SURFACE_MESH_EDGE_OPACITY
from ui_components.render_export_mixin import RenderExportMixin


ROOT = Path(__file__).resolve().parents[1]
LAYOUT_PATH = ROOT / "ui_components" / "main_window_layout.py"
APPEARANCE_PATH = ROOT / "ui_components" / "appearance_section_mixin.py"


class MaterialColorDisplayTest(unittest.TestCase):
    """Regression checks for material color controls in the Display panel."""

    def test_display_panel_exposes_material_color_button(self) -> None:
        """Material color must be available directly under the Display group."""
        source = LAYOUT_PATH.read_text(encoding="utf-8")
        display_block = source.split("self.display_group = ClickableGroupBox", maxsplit=1)[1]
        self.assertIn("self.material_color_button.clicked.connect(self.open_appearance_dialog)", source)
        self.assertNotIn("appearance_button", source)
        self.assertIn("material_color_group_layout.addWidget(self.material_color_button", display_block)
        self.assertNotIn("material_color_default_button", display_block)
        self.assertLess(display_block.index("material_color_group"), display_block.index("self.gradient_button"))
        self.assertLess(display_block.index("material_color_group"), display_block.index("self.field_view_button"))
        self.assertLess(display_block.index("material_color_group"), display_block.index("self.section_button"))

    def test_display_dialog_owns_color_pick_and_default_controls(self) -> None:
        """Display dialog must own the color picker after the header Display button removal."""
        source = APPEARANCE_PATH.read_text(encoding="utf-8")
        constants_source = (ROOT / "constants.py").read_text(encoding="utf-8")
        render_source = (ROOT / "ui_components" / "render_export_mixin.py").read_text(encoding="utf-8")
        self.assertIn("self.color_pick_button.clicked.connect(self.select_color)", source)
        self.assertIn("self.color_default_button.clicked.connect(self.reset_material_color_to_default)", source)
        self.assertIn("-DISPLAY_TONE_SLIDER_ABS_MAX, DISPLAY_TONE_SLIDER_ABS_MAX", source)
        self.assertIn("AppearanceControlsGroup", source)
        self.assertIn("appearance_layout.addWidget(color_widget", source)
        self.assertNotIn("self.color_preview = QPushButton()", source)
        self.assertNotIn("MATERIAL_COLOR_PICK_BUTTON_TEXT", constants_source)
        self.assertNotIn("_sync_color_preview", render_source)

    def test_basic_material_colors_use_the_canonical_render_path(self) -> None:
        """Basic swatches must not restore a separate legacy color path."""
        colors = dict(MATERIAL_COLOR_SWATCHES)
        self.assertEqual("#FFFFFF", colors["White"])
        self.assertEqual("#0000FF", colors["Blue"])
        self.assertEqual("#008000", colors["Green"])
        self.assertEqual("#FFFF00", colors["Yellow"])
        self.assertEqual("#FF0000", colors["Red"])
        probe = _PaletteProbe()
        AppearanceSectionMixin._select_material_color(probe, colors["Blue"])
        self.assertEqual(colors["Blue"], probe.current_color)
        self.assertEqual([False], probe.update_surface_material_values)

    def test_display_dialog_field_labels_are_not_bold(self) -> None:
        """Display dialog field labels must not return to the old bold style."""
        source = APPEARANCE_PATH.read_text(encoding="utf-8")
        constants_source = (ROOT / "constants.py").read_text(encoding="utf-8")
        label_block = source.split("QLabel#AppearanceFieldLabel", maxsplit=1)[1]
        label_block = label_block.split("bind_window_size_state", maxsplit=1)[0]
        self.assertIn("APPEARANCE_FIELD_LABEL_FONT_WEIGHT = 400", constants_source)
        self.assertIn("font-weight: {APPEARANCE_FIELD_LABEL_FONT_WEIGHT}", label_block)
        self.assertNotIn("font-weight: 700", label_block)

    def test_material_color_controls_share_sync_path(self) -> None:
        """Display and dialog color controls must update from the same render color."""
        probe = _ProbeRender()
        probe._sync_material_color_controls("#123456")
        self.assertEqual("Color", probe.material_color_button.text)
        self.assertEqual("Color", probe.color_pick_button.text)
        self.assertIn("background: #123456", probe.material_color_button.style)
        self.assertIn("background: #123456", probe.color_pick_button.style)
        self.assertIn("font-weight: 400", probe.material_color_button.style)
        self.assertNotIn("font-weight: 700", probe.material_color_button.style)

    def test_default_button_restores_initial_display_appearance(self) -> None:
        """Default must restore the initial material and display state."""
        probe = _ProbeRender()
        probe.reset_material_color_to_default()
        self.assertEqual(MODEL_COLOR, probe.current_color)
        self.assertEqual(DEFAULT_CURRENT_TONE, probe.current_tone)
        self.assertEqual(DEFAULT_CURRENT_LIGHTING, probe.current_lighting)
        self.assertEqual(DEFAULT_DESIGNER_RENDER_ENABLED, probe.designer_render_enabled)
        self.assertFalse(probe.gradient_enabled)
        self.assertFalse(probe.field_view_enabled)
        self.assertFalse(probe.section_enabled)
        self.assertEqual(DEFAULT_SECTION_AXIS, probe.section_axis)
        self.assertEqual(100, probe.material_opacity)
        self.assertFalse(probe.surface_mesh_edges_enabled)
        self.assertEqual(SURFACE_MESH_EDGE_COLOR, probe.surface_mesh_edge_color)
        self.assertEqual(SURFACE_MESH_EDGE_OPACITY, probe.surface_mesh_edge_opacity)
        self.assertEqual(DEFAULT_MATERIAL_ROUGHNESS, probe.roughness_slider.value)
        self.assertEqual(DEFAULT_MATERIAL_METALLIC, probe.metallic_slider.value)
        self.assertEqual(_azimuth_to_slider(DEFAULT_LIGHT_AZIMUTH_DEGREES), probe.light_az_slider.value)
        self.assertEqual(_elevation_to_slider(DEFAULT_LIGHT_ELEVATION_DEGREES), probe.light_el_slider.value)
        self.assertIn(f"background: {MODEL_COLOR}", probe.material_color_button.style)

    def test_tone_zero_restores_exact_material_color(self) -> None:
        """Tone center must render the selected color without drift."""
        probe = _ProbeRender()
        probe.current_color = MODEL_COLOR
        probe.on_tone_changed(220)
        probe.on_tone_changed(DEFAULT_CURRENT_TONE)
        self.assertEqual(DEFAULT_CURRENT_TONE, probe.current_tone)
        self.assertIn(f"background: {MODEL_COLOR}", probe.material_color_button.style)

    def test_tone_keeps_model_color_family(self) -> None:
        """Tone changes must not collapse the model color into grayscale."""
        tones = (-DISPLAY_TONE_SLIDER_ABS_MAX, -150, 150, DISPLAY_TONE_SLIDER_ABS_MAX)
        for tone in tones:
            red, green, blue = _rgb_tuple(_compute_display_color(MODEL_COLOR, tone))
            base = _rgb_tuple(MODEL_COLOR)
            channels = (red, green, blue)
            for low, high in zip(sorted(range(3), key=base.__getitem__), sorted(range(3), key=base.__getitem__)[1:]):
                self.assertGreater(channels[high], channels[low])

    def test_invalid_tone_value_falls_back_to_selected_color(self) -> None:
        """Invalid tone state must not crash or alter the selected color."""
        self.assertEqual(MODEL_COLOR, _compute_display_color(MODEL_COLOR, "bad-tone"))

    def test_hybrid_tone_does_not_update_colored_cell_mesh(self) -> None:
        """Hybrid tone changes must not overwrite or re-shade structure colors."""
        probe = _ProbeRender()
        prop = _FakeActorProperty()
        _prepare_hybrid_material_probe(probe, prop)

        probe.on_tone_changed(150)

        self.assertEqual([], probe.current_vedo_mesh.color_calls)
        self.assertEqual([], prop.color_calls)
        self.assertIsNone(prop.roughness)
        self.assertIsNone(prop.metallic)
        self.assertEqual(0, probe.plotter.render_count)

    def test_hybrid_roughness_metallic_do_not_recolor_cell_mesh(self) -> None:
        """Hybrid surface controls may update material coefficients, not colors."""
        probe = _ProbeRender()
        prop = _FakeActorProperty()
        _prepare_hybrid_material_probe(probe, prop)

        probe._fast_update_color(40)

        self.assertEqual([], probe.current_vedo_mesh.color_calls)
        self.assertEqual([], prop.color_calls)
        self.assertAlmostEqual(0.4, prop.roughness)
        self.assertAlmostEqual(0.6, prop.metallic)
        self.assertEqual(1, probe.plotter.render_count)

    def test_tone_does_not_restore_old_hsv_value_path(self) -> None:
        """Tone must stay off the old HSV value-only adjustment path."""
        source = (ROOT / "ui_components" / "custom_widgets.py").read_text(encoding="utf-8")
        block = source.split("def _compute_display_color", maxsplit=1)[1]
        block = block.split("def _slider_to_azimuth", maxsplit=1)[0]
        self.assertNotIn("rgb_to_hsv", block)
        self.assertNotIn("hsv_to_rgb", block)


class _PaletteProbe:
    def __init__(self) -> None:
        self.current_color = MODEL_COLOR
        self.update_surface_material_values: list[bool] = []

    def _fast_update_color(self, _=None, update_surface_material: bool = True) -> None:
        self.update_surface_material_values.append(update_surface_material)


class _ProbeRender(RenderExportMixin):
    def __init__(self) -> None:
        self.current_language = "EN"
        self.current_color = "#ABCDEF"
        self.current_tone = 87
        self.current_lighting = 175
        self.designer_render_enabled = True
        self.gradient_enabled = True
        self.field_view_enabled = True
        self.section_enabled = True
        self.section_axis = "X"
        self.material_opacity = 23
        self.surface_mesh_edges_enabled = True
        self.current_mesh = None
        self.current_model = None
        self.current_mesh_actor = None
        self.current_vedo_mesh = None
        self.current_region_mesh_actors = []
        self.material_color_button = _FakeButton()
        self.color_pick_button = _FakeButton()
        self.tone_slider = _FakeSlider(87)
        self.lighting_slider = _FakeSlider(175)
        self.roughness_slider = _FakeSlider(99)
        self.metallic_slider = _FakeSlider(88)
        self.light_az_slider = _FakeSlider(77)
        self.light_el_slider = _FakeSlider(66)

    def _refresh_designer_render_controls(self) -> None:
        return

    def _refresh_section_controls(self) -> None:
        return

    def _set_scalar_overlay_mode(self, _mode) -> None:
        self.gradient_enabled = False
        self.field_view_enabled = False


class _FakeButton:
    def __init__(self) -> None:
        self.text = ""
        self.style = ""

    def setText(self, text: str) -> None:
        self.text = text

    def setStyleSheet(self, style: str) -> None:
        self.style = style


class _FakeSlider:
    def __init__(self, value: int) -> None:
        self.value = value
        self.signals_blocked = False

    def blockSignals(self, blocked: bool) -> None:
        self.signals_blocked = blocked

    def setValue(self, value: int) -> None:
        self.value = value


class _RenderSlider:
    def __init__(self, value: int) -> None:
        self._value = value

    def value(self) -> int:
        return self._value


class _FakePlotter:
    def __init__(self) -> None:
        self.render_count = 0

    def render(self) -> None:
        self.render_count += 1


class _FakeVedoMesh:
    def __init__(self) -> None:
        self.color_calls = []

    def c(self, color: str) -> None:
        self.color_calls.append(color)


class _FakeActor:
    def __init__(self, prop: "_FakeActorProperty") -> None:
        self._prop = prop

    def GetProperty(self) -> "_FakeActorProperty":
        return self._prop


class _FakeActorProperty:
    def __init__(self) -> None:
        self.color_calls = []
        self.roughness = None
        self.metallic = None
        self.interpolation_count = 0

    def SetInterpolationToPBR(self) -> None:
        self.interpolation_count += 1

    def SetColor(self, *rgb) -> None:
        self.color_calls.append(rgb)

    def SetRoughness(self, value: float) -> None:
        self.roughness = value

    def SetMetallic(self, value: float) -> None:
        self.metallic = value


def _prepare_hybrid_material_probe(probe: "_ProbeRender", prop: "_FakeActorProperty") -> None:
    probe.current_mesh = object()
    probe.current_model = SimpleNamespace(
        overlay_info={"mode": "Hybrid", "structures": [{"color": "#E53935"}, {"color": "#1E88E5"}]}
    )
    probe.gradient_enabled = False
    probe.field_view_enabled = False
    probe.current_mesh_actor = _FakeActor(prop)
    probe.current_vedo_mesh = _FakeVedoMesh()
    probe.plotter = _FakePlotter()
    probe.roughness_slider = _RenderSlider(40)
    probe.metallic_slider = _RenderSlider(60)


def _rgb_tuple(color: str) -> tuple[int, int, int]:
    raw = color.lstrip("#")
    return tuple(int(raw[index:index + 2], 16) for index in (0, 2, 4))


if __name__ == "__main__":
    unittest.main()
