import unittest
from types import SimpleNamespace
from typing import cast

import numpy as np

from core.analysis import MeshStats
from ui_components.render_mixin import RenderMixin


class _RenderMixinHarness(RenderMixin):
    def __init__(self, model):
        self.current_model = model
        self.current_main_tab = "lattice"
        self.current_mode = "Normal"
        self.field_view_enabled = False
        self.csa_enabled = False
        self.gradient_enabled = True
        self._scalar_field_cached_key = None
        self._scalar_field_cached_value = None
        self.current_mesh = SimpleNamespace(n_points=len(model.vertices), bounds=(0.0, 1.0, 0.0, 1.0, 0.0, 1.0))

    def _cross_section_mesh_with_quality(self, _normal, origin):
        return SimpleNamespace(area=float(origin[2]) + 1.0, n_cells=1), True


class GradientUniformOverlayTests(unittest.TestCase):
    def test_gradient_mode_uses_uniform_density_when_visualization_field_missing(self) -> None:
        model = self._build_model(
            vertices_count=8,
            stats_relative_density=0.35,
            visualization_field=None,
            field_view_field=np.linspace(0.0, 1.0, 8, dtype=np.float32),
        )
        app = _RenderMixinHarness(model)

        field, label = app._active_scalar_field("gradient")
        values, _, _ = app._gradient_values_for_vertices(np.asarray(model.vertices, dtype=np.float32))

        self.assertEqual(label, "Density")
        self.assertIsNotNone(field)
        self.assertAlmostEqual(float(cast(float, field)), 35.0, places=6)
        self.assertTrue(app._gradient_data_available("gradient"))
        self.assertTrue(np.allclose(values, 35.0))

    def test_gradient_data_available_accepts_constant_visualization_field(self) -> None:
        model = self._build_model(
            vertices_count=4,
            stats_relative_density=0.5,
            visualization_field=np.full(4, 12.5, dtype=np.float32),
            field_view_field=np.array([0.1, 0.2, 0.3, 0.4], dtype=np.float32),
        )
        app = _RenderMixinHarness(model)
        self.assertTrue(app._gradient_data_available("gradient"))

    def test_gradient_mode_prefers_uniform_density_when_normal_mode_density_is_uniform(self) -> None:
        model = self._build_model(
            vertices_count=8,
            stats_relative_density=0.35,
            visualization_field=np.linspace(0.0, 1.0, 8, dtype=np.float32),
            field_view_field=None,
            thickness_field=0.35,
        )
        app = _RenderMixinHarness(model)
        app.current_mode = "Normal"

        field, label = app._active_scalar_field("gradient")
        values, _, _ = app._gradient_values_for_vertices(np.asarray(model.vertices, dtype=np.float32))

        self.assertEqual(label, "Density")
        self.assertIsNotNone(field)
        self.assertAlmostEqual(float(cast(float, field)), 35.0, places=6)
        self.assertTrue(np.allclose(values, 35.0))
        self.assertTrue(app._gradient_data_available("gradient"))

    def test_csa_mode_uses_section_area_profile_not_gradient_or_field(self) -> None:
        model = self._build_model(
            vertices_count=4,
            stats_relative_density=0.5,
            visualization_field=np.full(4, 12.5, dtype=np.float32),
            field_view_field=np.full(4, 99.0, dtype=np.float32),
        )
        model.vertices[:, 2] = np.linspace(0.0, 1.0, 4, dtype=np.float32)
        app = _RenderMixinHarness(model)
        app.gradient_enabled = False
        app.csa_enabled = True

        field, label = app._active_scalar_field("csa")
        values, vmin, vmax = app._csa_values_for_vertices(SimpleNamespace(points=model.vertices, bounds=app.current_mesh.bounds))

        self.assertIsNone(field)
        self.assertEqual(label, "Cross-Sectional Area")
        self.assertTrue(app._gradient_data_available("csa"))
        np.testing.assert_allclose(values, np.linspace(1.0, 2.0, 4, dtype=np.float32), rtol=1e-5)
        self.assertAlmostEqual(vmin, 1.0, places=5)
        self.assertAlmostEqual(vmax, 2.0, places=5)

    @staticmethod
    def _build_model(
        vertices_count: int,
        stats_relative_density: float,
        visualization_field,
        field_view_field,
        thickness_field=None,
    ) -> SimpleNamespace:
        return SimpleNamespace(
            vertices=np.zeros((vertices_count, 3), dtype=np.float32),
            stats=MeshStats(relative_density=stats_relative_density, porosity=0.0, solid_volume=1.0, surface_area=1.0),
            visualization_field=visualization_field,
            visualization_label="Density Gradient",
            field_view_field=field_view_field,
            field_view_label="Implicit Field",
            thickness_field=thickness_field,
        )

if __name__ == "__main__":
    unittest.main()
