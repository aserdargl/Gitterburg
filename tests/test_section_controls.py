from __future__ import annotations

import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast


ROOT = Path(__file__).resolve().parents[1]
LAYOUT_PATH = ROOT / "ui_components" / "main_window_layout.py"
DIALOG_PATH = ROOT / "ui_components" / "section_control_dialog.py"
RENDER_PATH = ROOT / "ui_components" / "render_mixin.py"
RENDER_SECTION_PATH = ROOT / "ui_components" / "render_section_mixin.py"
APPEARANCE_SECTION_PATH = ROOT / "ui_components" / "appearance_section_mixin.py"
PROJECT_STATE_PATH = ROOT / "ui_components" / "main_window_geometry_project_mixin.py"
COPYABLE_TABLE_PATH = ROOT / "ui_components" / "copyable_table_widget.py"
STATE_PATH = ROOT / "ui_components" / "main_window_state.py"
STATE_CONSTANTS_PATH = ROOT / "ui_components" / "main_window_state_constants.py"


class SectionControlsTest(unittest.TestCase):
    """Regression checks for section controls and cut-face highlighting."""

    def test_embedded_quick_section_slider_is_removed(self) -> None:
        """The old in-panel section_quick slider path must not return."""
        layout_source = LAYOUT_PATH.read_text(encoding="utf-8")
        self.assertNotIn("section_quick", layout_source)
        self.assertNotIn("_EditablePercentLabel", layout_source)

    def test_floating_dialog_owns_section_slider(self) -> None:
        """The fine section slider must live in the floating dialog module."""
        dialog_source = DIALOG_PATH.read_text(encoding="utf-8")
        self.assertIn("class SectionControlDialog", dialog_source)
        self.assertIn("_NoScrollSlider", dialog_source)

    def test_section_dialog_uses_color_preview_as_picker(self) -> None:
        """The cut color picker should be opened from the swatch in the dialog."""
        dialog_source = DIALOG_PATH.read_text(encoding="utf-8")
        self.assertIn("color_preview = QPushButton()", dialog_source)
        self.assertIn("self.color_preview.clicked.connect(self._on_color_pick)", dialog_source)
        self.assertNotIn("sectionRainbowButton", dialog_source)

    def test_render_mixin_owns_cut_face_actor(self) -> None:
        """Cut-face color must be rendered through one central actor path."""
        render_source = RENDER_SECTION_PATH.read_text(encoding="utf-8")
        self.assertIn("current_section_cap_actor", render_source)
        self.assertIn("_sync_section_cap_actor", render_source)
        self.assertIn("vedo.Mesh", render_source)
        self.assertIn("self.plotter.add(actor_mesh)", render_source)
        self.assertNotIn("self.plotter.add_mesh(\n                cap_mesh", render_source)

    def test_section_cap_button_sits_beside_subd(self) -> None:
        """Section cap view must be exposed next to SubD in the display row."""
        layout_source = LAYOUT_PATH.read_text(encoding="utf-8")
        self.assertIn("SECTION_CAP_BUTTON_TEXT", layout_source)
        self.assertIn("self.section_cap_button.toggled.connect(self._on_section_cap_toggle_changed)", layout_source)
        self.assertNotIn("section_solid_button", layout_source)
        self.assertLess(layout_source.index("addWidget(self.subd_button)"), layout_source.index("addWidget(self.section_cap_button)"))
        self.assertNotIn("addWidget(self.designer_render_button)", layout_source)

    def test_solid_section_view_defaults_off(self) -> None:
        """New projects must not select Solid section cuts by default."""
        state_source = STATE_PATH.read_text(encoding="utf-8")
        constants_source = STATE_CONSTANTS_PATH.read_text(encoding="utf-8")
        layout_source = LAYOUT_PATH.read_text(encoding="utf-8")
        self.assertIn("DEFAULT_SECTION_SOLID_VIEW_ENABLED = False", constants_source)
        self.assertIn("section_solid_view_enabled: bool = DEFAULT_SECTION_SOLID_VIEW_ENABLED", state_source)
        self.assertIn("window.section_cap_enabled = state.section_solid_view_enabled", state_source)
        self.assertIn('getattr(self, "section_cap_enabled", False)', layout_source)
        self.assertNotIn('getattr(self, "section_cap_enabled", True)', layout_source)

    def test_old_highlight_and_solid_dialog_paths_do_not_return(self) -> None:
        """The dialog must not restore old Highlight or misleading Solid controls."""
        dialog_source = DIALOG_PATH.read_text(encoding="utf-8")
        appearance_source = APPEARANCE_SECTION_PATH.read_text(encoding="utf-8")
        self.assertNotIn("Highlight", dialog_source)
        self.assertNotIn("highlight_toggle_button", dialog_source)
        self.assertNotIn("_on_highlight_toggle_clicked", dialog_source)
        self.assertNotIn('QPushButton("Solid")', dialog_source)
        self.assertNotIn("solid_toggle_button", dialog_source)
        self.assertNotIn("_on_solid_toggle_clicked", dialog_source)
        self.assertNotIn("Highlight", appearance_source)

    def test_display_dialog_section_cut_controls_stay_inline(self) -> None:
        """Display dialog Section Cut controls must not return to the old vertical stack."""
        appearance_source = APPEARANCE_SECTION_PATH.read_text(encoding="utf-8")
        section_block = appearance_source.split('self.section_group = QGroupBox("Section Cut")', maxsplit=1)[1]
        section_block = section_block.split("for widget in self.appearance_dialog.findChildren", maxsplit=1)[0]
        color_block = appearance_source.split("color_row = QHBoxLayout()", maxsplit=1)[1]
        color_block = color_block.split("color_widget = QWidget()", maxsplit=1)[0]
        self.assertIn("section_layout = QHBoxLayout(self.section_group)", section_block)
        self.assertNotIn("section_layout = QVBoxLayout(self.section_group)", section_block)
        self.assertNotIn("section_layout.addWidget(self.section_cap_color_button)", section_block)
        self.assertIn("self.section_group.setFixedHeight(APPEARANCE_SECTION_GROUP_HEIGHT)", section_block)
        self.assertIn("section_layout.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)", section_block)
        self.assertIn("color_row.addWidget(self.color_pick_button)", color_block)
        self.assertNotIn("color_row.addWidget(self.color_preview)", color_block)
        self.assertNotIn("color_row.addWidget(self.section_cap_color_button)", color_block)
        self.assertIn("self.section_toggle.setFixedSize(", section_block)
        self.assertIn("self.section_controls_button.setFixedSize(", section_block)

    def test_cut_face_mesh_is_surface_fill_not_slab(self) -> None:
        """A valid section should produce a planar surface cap."""
        try:
            import pyvista as pv
        except Exception as exc:
            self.skipTest(f"pyvista is unavailable: {exc}")
        from ui_components.render_mixin import RenderMixin

        dummy = cast(Any, type("DummyRender", (RenderMixin,), {})())
        dummy.current_mesh = pv.Cube().triangulate()
        cap = dummy._section_cap_mesh((0.0, 0.0, 1.0), (0.0, 0.0, 0.0))
        self.assertIsNotNone(cap)
        cap = cast(Any, cap)
        self.assertGreater(cap.n_cells, 0)
        self.assertLess(cap.bounds[5] - cap.bounds[4], 1e-5)

    def test_cut_face_mesh_does_not_return_slab_on_happy_path(self) -> None:
        """Fallback slab path should stay unused when section lines are valid."""
        try:
            import pyvista as pv
        except Exception as exc:
            self.skipTest(f"pyvista is unavailable: {exc}")
        from ui_components.render_mixin import RenderMixin

        calls = {"fallback": 0}

        class ProbeRender(RenderMixin):
            def __init__(self) -> None:
                self.current_mesh = pv.Cube().triangulate()

            def _section_fill_slab_mesh(self, _mesh, _normal, _origin):
                calls["fallback"] += 1
                return None

        probe = ProbeRender()
        cap = probe._section_cap_mesh((0.0, 0.0, 1.0), (0.0, 0.0, 0.0))
        self.assertIsNotNone(cap)
        self.assertEqual(calls["fallback"], 0)

    def test_cut_face_signed_field_path_builds_mask_mesh(self) -> None:
        """Signed-field cap generation must not depend on the final RenderMixin class name."""
        try:
            import numpy as np
            import pyvista as pv
        except Exception as exc:
            self.skipTest(f"pyvista or numpy is unavailable: {exc}")
        from ui_components.render_mixin import RenderMixin

        dummy = cast(Any, type("DummyRender", (RenderMixin,), {})())
        dummy.current_mesh = pv.Cube().triangulate()
        dummy.current_model = SimpleNamespace(
            field_view_field=np.full((3, 3, 3), -1.0, dtype=np.float32),
            field_view_label="Signed Field",
            grid_min=(0.0, 0.0, 0.0),
            grid_max=(1.0, 1.0, 1.0),
            grid_shape=(3, 3, 3),
            vertices=np.zeros((0, 3), dtype=np.float32),
        )
        cap = dummy._section_cap_mesh((0.0, 0.0, 1.0), (0.5, 0.5, 0.5))
        self.assertIsNotNone(cap)
        cap = cast(Any, cap)
        self.assertGreater(cap.n_cells, 0)
        self.assertEqual(cap.n_points, 25)
        self.assertAlmostEqual(float(cap.area), 1.0, places=6)

    def test_core_layers_section_cap_uses_material_cell_colors(self) -> None:
        """Core Layers cut caps must not use one outer/highlight color."""
        try:
            import numpy as np
            import pyvista as pv
            import vedo
        except Exception as exc:
            self.skipTest(f"render dependencies are unavailable: {exc}")
        from services.model_service_constants import (
            CORE_LAYER_BOX_SHELL,
            CORE_LAYER_CENTER_X_KEY,
            CORE_LAYER_CENTER_Y_KEY,
            CORE_LAYER_CENTER_Z_KEY,
            CORE_LAYER_HEIGHT_KEY,
            CORE_LAYER_LENGTH_X_KEY,
            CORE_LAYER_WIDTH_Y_KEY,
        )
        from ui_components.render_mixin import RenderMixin

        class ProbeRender(RenderMixin):
            def _sequential_overlay_for_display(self):
                return {
                    "axis": CORE_LAYER_BOX_SHELL,
                    "structures": [_box("#0000FF", 10.0), _box("#FF8000", 5.0)],
                }

        def _box(color: str, size: float) -> dict[str, object]:
            return {
                "color": color,
                CORE_LAYER_CENTER_X_KEY: 0.0,
                CORE_LAYER_CENTER_Y_KEY: 0.0,
                CORE_LAYER_CENTER_Z_KEY: 0.0,
                CORE_LAYER_LENGTH_X_KEY: size,
                CORE_LAYER_WIDTH_Y_KEY: size,
                CORE_LAYER_HEIGHT_KEY: 10.0,
            }

        cap = pv.Plane(center=(0, 0, 4.5), direction=(0, 0, 1), i_size=10, j_size=10).triangulate()
        actor_mesh = ProbeRender()._section_cap_actor_mesh(vedo, cap)
        colors = np.asarray(actor_mesh.cellcolors, dtype=np.uint8)
        mapper = actor_mesh.actor.GetMapper()
        scalars = mapper.GetInput().GetCellData().GetScalars()

        self.assertTrue(np.any(np.all(colors[:, :3] == np.asarray([255, 128, 0], dtype=np.uint8), axis=1)))
        self.assertTrue(np.any(np.all(colors[:, :3] == np.asarray([0, 0, 255], dtype=np.uint8), axis=1)))
        self.assertEqual(4, scalars.GetNumberOfComponents())

    def test_cut_face_signed_field_uses_mask_before_polygon_slice(self) -> None:
        """Signed-field cut-face highlight must prefer the complete mask surface."""
        try:
            import numpy as np
            import pyvista as pv
        except Exception as exc:
            self.skipTest(f"pyvista or numpy is unavailable: {exc}")
        from ui_components.render_mixin import RenderMixin

        calls = {"field": 0, "polygon": 0}

        class ProbeRender(RenderMixin):
            def __init__(self) -> None:
                self.current_mesh = pv.Cube().triangulate()
                self.current_model = SimpleNamespace(
                    field_view_field=np.full((3, 3, 3), -1.0, dtype=np.float32),
                    field_view_label="Signed Field",
                    grid_min=(0.0, 0.0, 0.0),
                    grid_max=(1.0, 1.0, 1.0),
                    grid_shape=(3, 3, 3),
                    vertices=np.zeros((0, 3), dtype=np.float32),
                )

            def _section_cap_field_mesh(self, normal, origin):
                calls["field"] += 1
                return super()._section_cap_field_mesh(normal, origin)

            def _section_fill_polygon_mesh(self, _section_lines, _normal):
                calls["polygon"] += 1
                return None

        cap = ProbeRender()._section_cap_mesh((0.0, 0.0, 1.0), (0.5, 0.5, 0.5))
        self.assertIsNotNone(cap)
        self.assertEqual(calls["field"], 1)
        self.assertEqual(calls["polygon"], 0)

    def test_cut_face_signed_field_skips_vertex_sampling_on_axis_slice(self) -> None:
        """Default cut-face highlight should use the fast axis-slice field path."""
        try:
            import numpy as np
            import pyvista as pv
        except Exception as exc:
            self.skipTest(f"pyvista or numpy is unavailable: {exc}")
        from ui_components.render_mixin import RenderMixin

        class ProbeRender(RenderMixin):
            def __init__(self) -> None:
                self.current_mesh = pv.Cube().triangulate()
                self.current_model = SimpleNamespace(
                    field_view_field=np.full((3, 3, 3), -1.0, dtype=np.float32),
                    field_view_label="Signed Field",
                    grid_min=(0.0, 0.0, 0.0),
                    grid_max=(1.0, 1.0, 1.0),
                    grid_shape=(3, 3, 3),
                    vertices=np.zeros((0, 3), dtype=np.float32),
                )

            def _sample_scalar_field_on_vertices(self, _field, _vertices=None):
                raise AssertionError("slow vertex sampling path was used")

        cap = ProbeRender()._section_cap_mesh((0.0, 0.0, 1.0), (0.5, 0.5, 0.5))
        self.assertIsNotNone(cap)
        cap = cast(Any, cap)
        self.assertGreater(cap.n_cells, 0)

    def test_axis_slice_values_interpolate_fractional_plane(self) -> None:
        """Axis-slice values should match linear interpolation between grid planes."""
        try:
            import numpy as np
        except Exception as exc:
            self.skipTest(f"numpy is unavailable: {exc}")
        from ui_components.render_mixin import RenderMixin

        field = np.zeros((2, 2, 3), dtype=np.float32)
        field[:, :, 0] = -1.0
        field[:, :, 1] = 1.0
        field[:, :, 2] = 3.0
        values = RenderMixin._section_axis_slice_values(
            field,
            2,
            0.25,
            np.asarray((0.0, 0.0, 0.0), dtype=np.float32),
            np.asarray((1.0, 1.0, 1.0), dtype=np.float32),
        )
        self.assertTrue(np.allclose(values, 0.0))

    def test_section_cap_field_uses_subcell_sampling(self) -> None:
        """Field caps should sample inside grid cells for smoother area estimates."""
        constants_source = (ROOT / "constants.py").read_text(encoding="utf-8")
        render_source = RENDER_SECTION_PATH.read_text(encoding="utf-8")
        self.assertIn("SECTION_CAP_FIELD_UPSCALE = 2", constants_source)
        self.assertIn("_section_sampled_slice_values", render_source)

    def test_section_bounds_prefer_model_grid_over_mesh_bounds(self) -> None:
        """Generated models should map section percentages to model grid bounds."""
        try:
            import pyvista as pv
        except Exception as exc:
            self.skipTest(f"pyvista is unavailable: {exc}")
        from ui_components.render_mixin import RenderMixin

        dummy = cast(Any, type("DummyRender", (RenderMixin,), {})())
        dummy.current_mesh = pv.Cube(bounds=(-0.1, 1.1, -0.1, 1.1, -0.1, 1.1)).triangulate()
        dummy.current_model = SimpleNamespace(grid_min=(0.0, 0.0, 0.0), grid_max=(1.0, 1.0, 1.0))

        self.assertEqual((0.0, 1.0, 0.0, 1.0, 0.0, 1.0), dummy._section_bounds())

    def test_cut_face_without_signed_field_uses_fast_polygon_slice(self) -> None:
        """Mesh-only cut-face highlight should keep the fast polygon path."""
        try:
            import pyvista as pv
        except Exception as exc:
            self.skipTest(f"pyvista is unavailable: {exc}")
        from ui_components.render_mixin import RenderMixin

        calls = {"field": 0}

        class ProbeRender(RenderMixin):
            def __init__(self) -> None:
                self.current_mesh = pv.Cube().triangulate()
                self.current_model = SimpleNamespace(field_view_field=None, field_view_label="")

            def _section_cap_field_mesh(self, _normal, _origin):
                calls["field"] += 1
                return None

        cap = ProbeRender()._section_cap_mesh((0.0, 0.0, 1.0), (0.0, 0.0, 0.0))
        self.assertIsNotNone(cap)
        self.assertEqual(calls["field"], 1)

    def test_cut_face_highlight_avoids_heavy_fill_holes_path(self) -> None:
        """Cut-face highlight must not rebuild capped geometry on slider moves."""
        render_source = RENDER_SECTION_PATH.read_text(encoding="utf-8")
        self.assertNotIn("fill_holes", render_source)
        self.assertIn("_section_fill_polygon_mesh", render_source)

    def test_cut_face_color_is_user_selectable_and_persisted(self) -> None:
        """Section highlight color must be selectable and saved with projects."""
        dialog_source = DIALOG_PATH.read_text(encoding="utf-8")
        render_source = RENDER_SECTION_PATH.read_text(encoding="utf-8")
        project_source = PROJECT_STATE_PATH.read_text(encoding="utf-8")
        self.assertIn("SECTION_CAP_COLOR_OPTIONS", dialog_source)
        self.assertIn("_set_section_cap_color", dialog_source)
        self.assertIn("section_cap_color", render_source)
        self.assertIn('"section_cap_color": self.section_cap_color', project_source)
        self.assertIn('"surface_mesh_edge_color": self.surface_mesh_edge_color', project_source)
        self.assertIn('"surface_mesh_edge_opacity": self.surface_mesh_edge_opacity', project_source)

    def test_default_section_cap_follows_material_color(self) -> None:
        """Section cap must not switch away from material color by default."""
        from constants import SECTION_CAP_COLOR, SECTION_CAP_MATERIAL_COLOR
        from ui_components.render_mixin import RenderMixin

        probe = cast(Any, RenderMixin())
        probe.current_color = "#123456"
        probe.current_tone = 0
        probe.current_model = SimpleNamespace(overlay_info=None)
        probe.section_cap_color = SECTION_CAP_COLOR
        actor_mesh = probe._section_cap_actor_mesh(_FakeVedo, object())

        self.assertEqual(SECTION_CAP_MATERIAL_COLOR, SECTION_CAP_COLOR)
        self.assertEqual("#123456", actor_mesh.color)

    def test_user_selected_section_cap_color_stays_custom(self) -> None:
        """User-selected section cut color must still override material color."""
        from ui_components.render_mixin import RenderMixin

        probe = cast(Any, RenderMixin())
        probe.current_color = "#123456"
        probe.current_tone = 0
        probe.current_model = SimpleNamespace(overlay_info=None)
        probe.section_cap_color = "#9E3828"
        actor_mesh = probe._section_cap_actor_mesh(_FakeVedo, object())

        self.assertEqual("#9E3828", actor_mesh.color)

    def test_legacy_default_section_cap_color_loads_as_material(self) -> None:
        """Old saved default cap color must not restore the legacy color path."""
        from constants import LEGACY_SECTION_CAP_DEFAULT_COLOR, SECTION_CAP_COLOR
        from ui_components.main_window_geometry_project_mixin import _section_cap_color_from_project

        self.assertEqual(
            SECTION_CAP_COLOR,
            _section_cap_color_from_project(LEGACY_SECTION_CAP_DEFAULT_COLOR, "#123456"),
        )

    def test_section_percent_control_uses_zero_to_hundred(self) -> None:
        """Section percent controls must not collapse 0-100 into 0-1."""
        dialog_source = DIALOG_PATH.read_text(encoding="utf-8")
        render_source = RENDER_SECTION_PATH.read_text(encoding="utf-8")
        self.assertIn("self.spin.setRange(SECTION_POSITION_MIN, SECTION_POSITION_MAX)", dialog_source)
        self.assertIn("self.spin.setValue(value)", dialog_source)
        self.assertNotIn("self.spin.setValue(value / SECTION_POSITION_SCALE)", dialog_source)
        self.assertNotIn("100.0 * float(SECTION_POSITION_SCALE)", render_source)
        self.assertIn("position = lower + (upper - lower) * ratio", render_source)

    def test_advanced_button_is_active_only_when_dialog_is_visible(self) -> None:
        """Advanced must not look selected just because a mesh is loaded."""
        dialog_source = DIALOG_PATH.read_text(encoding="utf-8")
        self.assertIn("_is_advanced_dialog_visible", dialog_source)
        self.assertIn("self._apply_toggle_style(self.advanced_button, self._is_advanced_dialog_visible())", dialog_source)
        self.assertNotIn("self._apply_toggle_style(self.advanced_button, bool(mesh_ready))", dialog_source)

    def test_section_dialog_close_disables_section_button(self) -> None:
        """Closing Section Controls must clear the main Section button state."""
        appearance_source = APPEARANCE_SECTION_PATH.read_text(encoding="utf-8")
        self.assertIn("dialog.finished.connect(self._on_section_control_dialog_finished)", appearance_source)
        self.assertIn("def _on_section_control_dialog_finished(self, _result: int) -> None:", appearance_source)
        close_block = appearance_source.split("def _on_section_control_dialog_finished", maxsplit=1)[1]
        close_block = close_block.split("def _section_profile_origin", maxsplit=1)[0]
        self.assertIn("self.section_enabled = False", close_block)
        self.assertIn("self._refresh_section_controls()", close_block)
        self.assertIn("self._apply_fast_section_plane()", close_block)

    def test_section_button_opens_dialog_before_rendering(self) -> None:
        """Main Section click must not block dialog opening on immediate render."""
        appearance_source = APPEARANCE_SECTION_PATH.read_text(encoding="utf-8")
        button_block = appearance_source.split("def _on_section_button_toggled", maxsplit=1)[1]
        button_block = button_block.split("def _on_section_toggle_changed", maxsplit=1)[0]
        self.assertIn("self.open_section_control_dialog()", button_block)
        self.assertIn("self._schedule_section_render()", button_block)
        self.assertNotIn("self._apply_fast_section_plane()", button_block)
        self.assertIn("timer.timeout.connect(self._render_section_from_timer)", appearance_source)

    def test_section_profile_keeps_sub_percent_positions(self) -> None:
        """Precision samples should keep intermediate positions instead of rounding to whole percents."""
        appearance_source = APPEARANCE_SECTION_PATH.read_text(encoding="utf-8")
        dialog_source = DIALOG_PATH.read_text(encoding="utf-8")
        self.assertIn("position = self._profile_position(index)", appearance_source)
        self.assertIn("profile.append((position, area))", appearance_source)
        self.assertNotIn("int(round(ratio * 100))", appearance_source)
        self.assertIn("SECTION_PROFILE_POSITION_DECIMALS", dialog_source)

    def test_section_profile_precision_stepper_uses_constants(self) -> None:
        """Advanced profile precision must be a user-controlled sample count."""
        dialog_source = DIALOG_PATH.read_text(encoding="utf-8")
        appearance_source = APPEARANCE_SECTION_PATH.read_text(encoding="utf-8")
        self.assertIn("self.precision_spin = QSpinBox()", dialog_source)
        self.assertIn("SECTION_ANALYSIS_SAMPLE_MIN", dialog_source)
        self.assertIn('self.precision_spin.setObjectName("sectionAdvancedPrecisionSpin")', dialog_source)
        self.assertIn("SECTION_ADVANCED_PRECISION_SPINBOX_WIDTH", dialog_source)
        self.assertIn("dialog.profile_sample_count()", appearance_source)

    def test_section_advanced_axis_and_range_drive_calculation(self) -> None:
        """Advanced profile calculation must use dialog axis and percent range."""
        dialog_source = DIALOG_PATH.read_text(encoding="utf-8")
        appearance_source = APPEARANCE_SECTION_PATH.read_text(encoding="utf-8")
        constants_source = (ROOT / "constants.py").read_text(encoding="utf-8")
        self.assertIn("self.axis_button = QToolButton()", dialog_source)
        self.assertIn("self.axis_menu = self._build_axis_menu()", dialog_source)
        self.assertIn("action = QWidgetAction(menu)", dialog_source)
        self.assertIn('button.setObjectName("sectionAdvancedAxisMenuItem")', dialog_source)
        self.assertIn("button.clicked.connect(lambda _checked=False, value=axis, menu_ref=menu: self._choose_axis(value, menu_ref))", dialog_source)
        self.assertIn("SECTION_ADVANCED_START_LABEL", dialog_source)
        self.assertIn("SECTION_ADVANCED_END_LABEL", dialog_source)
        self.assertIn("SECTION_ADVANCED_AXIS_MENU_BUTTON_WIDTH = 42", constants_source)
        self.assertIn("self.axis_button.setFixedSize(SECTION_ADVANCED_AXIS_MENU_BUTTON_WIDTH, 26)", dialog_source)
        self.assertIn("row.addWidget(self._labeled_control(SECTION_ADVANCED_AXIS_LABEL, self.axis_button))", dialog_source)
        self.assertIn("row.addWidget(self._labeled_control(label, spin))", dialog_source)
        self.assertIn("def analysis_axis(self) -> str:", dialog_source)
        self.assertIn("def profile_start_percent(self) -> int:", dialog_source)
        self.assertIn("dialog.analysis_axis()", appearance_source)
        self.assertIn("dialog.profile_start_percent()", appearance_source)
        self.assertIn("dialog.profile_end_percent()", appearance_source)

    def test_section_advanced_sample_selector_is_multiple_only(self) -> None:
        """Advanced sample choices must only appear for Multiple section profiles."""
        dialog_source = DIALOG_PATH.read_text(encoding="utf-8")
        appearance_source = APPEARANCE_SECTION_PATH.read_text(encoding="utf-8")
        self.assertIn("self.sample_combo = QComboBox()", dialog_source)
        self.assertIn('self.sample_combo.setObjectName("sectionAdvancedSampleCombo")', dialog_source)
        self.assertIn("def selected_sample_index(self) -> int | None:", dialog_source)
        self.assertIn("getattr(self, \"current_mode\", \"\") != MULTIPLE_MODE", appearance_source)
        self.assertIn("dialog.selected_sample_index()", appearance_source)
        self.assertIn("def _section_advanced_selected_sample_index", appearance_source)

    def test_multiple_section_profile_uses_selected_region_mesh(self) -> None:
        """Multiple section profile must not fall back to the combined model mesh."""
        appearance_source = APPEARANCE_SECTION_PATH.read_text(encoding="utf-8")
        self.assertIn("def _multiple_section_profile_region", appearance_source)
        self.assertIn("mesh.extract_cells(range(start, end))", appearance_source)
        self.assertIn("self.app._section_profile_cap_mesh_with_quality(", appearance_source)
        self.assertIn("normal, origin, self.sample_index", appearance_source)
        self.assertIn("if sample_index is None:", appearance_source)

    def test_section_profile_worker_uses_selected_percent_range(self) -> None:
        """Worker positions should stay inside the selected percent interval."""
        from ui_components.appearance_section_mixin import _SectionProfileWorker

        worker = _SectionProfileWorker(None, "Y", 20, 10, 3, 1)
        self.assertEqual(worker.axis, "Y")
        self.assertEqual(
            [worker._profile_position(index) for index in range(3)],
            [20.0, 15.0, 10.0],
        )

    def test_section_advanced_calculate_button_starts_profile_worker(self) -> None:
        """Opening Advanced must leave Calculate active until the user starts analysis."""
        dialog_source = DIALOG_PATH.read_text(encoding="utf-8")
        appearance_source = APPEARANCE_SECTION_PATH.read_text(encoding="utf-8")
        self.assertIn("self.calculate_button.clicked.connect(self.app.calculate_section_profile)", dialog_source)
        self.assertIn("def calculate_section_profile(self) -> None:", appearance_source)
        open_block = appearance_source.split("def open_section_advanced_dialog", maxsplit=1)[1]
        open_block = open_block.split("def calculate_section_profile", maxsplit=1)[0]
        self.assertNotIn("dialog.set_status(\"Calculating section profile... 0%\", calculating=True)", open_block)
        self.assertNotIn("_SectionProfileWorker(", open_block)

    def test_section_advanced_dialog_has_owner_window(self) -> None:
        """Advanced must be parented so it cannot fall behind the main window."""
        dialog_source = DIALOG_PATH.read_text(encoding="utf-8")
        appearance_source = APPEARANCE_SECTION_PATH.read_text(encoding="utf-8")
        self.assertIn("super().__init__(parent or app)", dialog_source)
        self.assertIn("def _section_advanced_dialog_parent(self):", appearance_source)
        self.assertIn("control_dialog is not None and control_dialog.isVisible()", appearance_source)
        self.assertIn("SectionAdvancedDialog(self, self._section_advanced_dialog_parent())", appearance_source)
        self.assertIn("dialog.setParent(parent, dialog.windowFlags())", appearance_source)
        self.assertNotIn("SectionAdvancedDialog(self)\n", appearance_source)

    def test_section_advanced_shows_green_progress_bar(self) -> None:
        """Calculate progress must be visible as a styled green progress bar."""
        dialog_source = DIALOG_PATH.read_text(encoding="utf-8")
        styles_source = (ROOT / "styles.py").read_text(encoding="utf-8")
        self.assertIn("QProgressBar", dialog_source)
        self.assertIn("self.progress_bar.setObjectName(\"sectionAdvancedProgressBar\")", dialog_source)
        self.assertIn("def set_progress(self, percent: int) -> None:", dialog_source)
        self.assertIn("self.set_progress(pct)", dialog_source)
        self.assertIn("QProgressBar#sectionAdvancedProgressBar::chunk", styles_source)
        self.assertIn("background: {c_btn_green};", styles_source)

    def test_section_advanced_buttons_use_scoped_styles(self) -> None:
        """Advanced dialog buttons should use stable scoped object names."""
        dialog_source = DIALOG_PATH.read_text(encoding="utf-8")
        styles_source = (ROOT / "styles.py").read_text(encoding="utf-8")
        self.assertIn("self.calculate_button = QPushButton(SECTION_ADVANCED_CALCULATE_LABEL)", dialog_source)
        self.assertIn("self.export_button = QPushButton(SECTION_ADVANCED_EXPORT_LABEL)", dialog_source)
        self.assertIn('self.calculate_button.setObjectName("sectionAdvancedCalculateButton")', dialog_source)
        self.assertIn('self.export_button.setObjectName("sectionAdvancedExportButton")', dialog_source)
        self.assertNotIn("row.addWidget(self._labeled_control(SECTION_ADVANCED_CALCULATE_LABEL", dialog_source)
        self.assertNotIn("row.addWidget(self._labeled_control(SECTION_ADVANCED_EXPORT_LABEL", dialog_source)
        self.assertNotIn("sectionAdvancedCloseButton", dialog_source)
        self.assertNotIn("SECTION_ADVANCED_CLOSE_LABEL", dialog_source)
        self.assertIn("QPushButton#sectionAdvancedCalculateButton", styles_source)
        self.assertIn("QLabel#sectionAdvancedControlLabel", styles_source)
        self.assertIn("QToolButton#sectionAdvancedAxisButton", styles_source)
        self.assertIn("QMenu#sectionAdvancedAxisMenu", styles_source)
        self.assertIn("QPushButton#sectionAdvancedAxisMenuItem", styles_source)
        self.assertIn("text-align: center;", styles_source)
        self.assertIn("QSpinBox#sectionAdvancedRangeSpin", styles_source)
        self.assertIn("width: 16px;", styles_source)
        self.assertNotIn("QPushButton#sectionAdvancedCloseButton", styles_source)

    def test_section_advanced_control_labels_are_normal_twelve_point(self) -> None:
        """Advanced control labels should be readable without bold styling."""
        styles_source = (ROOT / "styles.py").read_text(encoding="utf-8")
        label_start = styles_source.index("QLabel#sectionAdvancedControlLabel")
        label_end = styles_source.index("QSpinBox#sectionAdvancedPrecisionSpin", label_start)
        label_block = styles_source[label_start:label_end]
        self.assertIn("font-size: 12pt;", label_block)
        self.assertIn("font-weight: 400;", label_block)
        self.assertNotIn("font-weight: 700;", label_block)

    def test_section_advanced_action_buttons_align_with_input_row(self) -> None:
        """Advanced action buttons should align with spinbox controls, not labels."""
        dialog_source = DIALOG_PATH.read_text(encoding="utf-8")
        self.assertIn("row.addWidget(self._aligned_button_control(self.calculate_button))", dialog_source)
        self.assertIn("row.addWidget(self._aligned_button_control(self.export_button))", dialog_source)
        self.assertIn("spacer.setFixedHeight(SECTION_ADVANCED_CONTROL_LABEL_HEIGHT)", dialog_source)

    def test_section_advanced_inputs_keep_zero_padding_and_visible_steppers(self) -> None:
        """Advanced inputs should not hide text behind padding and must show steppers."""
        dialog_source = DIALOG_PATH.read_text(encoding="utf-8")
        styles_source = (ROOT / "styles.py").read_text(encoding="utf-8")
        self.assertNotIn("padding: 0px 18px 0px 6px;", styles_source)
        self.assertNotIn("padding: 0px 12px;", styles_source)
        self.assertIn("padding: 0px;", styles_source)
        self.assertIn("QSpinBox#sectionAdvancedPrecisionSpin::up-button", styles_source)
        self.assertIn("QSpinBox#sectionAdvancedRangeSpin::down-button", styles_source)
        self.assertIn('spin.setProperty("stepperFamily", "DataWertStepper")', dialog_source)
        self.assertIn("line_edit.setTextMargins(0, 0, 0, 0)", dialog_source)
        self.assertIn("spin-up-blue.svg", styles_source)
        self.assertIn("spin-down-blue.svg", styles_source)

    def test_section_advanced_datawert_stepper_assets_exist(self) -> None:
        """Section Advanced should reuse DataWert-style blue stepper arrows."""
        self.assertTrue((ROOT / "assets" / "images" / "spin-up-blue.svg").exists())
        self.assertTrue((ROOT / "assets" / "images" / "spin-down-blue.svg").exists())

    def test_section_advanced_table_is_range_selectable_and_copyable(self) -> None:
        """Advanced table must keep range selection and spreadsheet copy support."""
        dialog_source = DIALOG_PATH.read_text(encoding="utf-8")
        table_source = COPYABLE_TABLE_PATH.read_text(encoding="utf-8")
        self.assertIn("self.table = CopyableTableWidget(0, 2)", dialog_source)
        self.assertIn("SelectionMode.ExtendedSelection", table_source)
        self.assertIn("SelectionBehavior.SelectItems", table_source)
        self.assertIn("QKeySequence.StandardKey.Copy", table_source)
        self.assertIn("selected_cells_text", table_source)

    def test_section_profile_chart_uses_academic_axes_and_grid(self) -> None:
        """Section profile chart should keep grid, ticks, labels, and markers."""
        dialog_source = DIALOG_PATH.read_text(encoding="utf-8")
        constants_source = (ROOT / "constants.py").read_text(encoding="utf-8")
        self.assertIn("SECTION_PROFILE_TITLE", constants_source)
        self.assertIn("SECTION_PROFILE_X_LABEL", constants_source)
        self.assertIn("SECTION_PROFILE_Y_LABEL", constants_source)
        self.assertIn("SECTION_PROFILE_TICK_COUNT", constants_source)
        self.assertIn("def _draw_grid_and_ticks", dialog_source)
        self.assertIn("def _draw_axis_labels", dialog_source)
        self.assertIn("def _draw_markers", dialog_source)
        self.assertIn("QPainterPath()", dialog_source)


class _FakeVedoMesh:
    """Small vedo.Mesh stand-in that captures the requested color."""

    def __init__(self, _mesh, c: str, alpha: float) -> None:
        self.color = c
        self.alpha = alpha
        self.actor = object()


class _FakeVedo:
    Mesh = _FakeVedoMesh


if __name__ == "__main__":
    unittest.main()
