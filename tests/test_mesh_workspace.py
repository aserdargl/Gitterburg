from __future__ import annotations

import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from mode_catalog import MAIN_TABS, MODE_TITLES, NON_GENERATIVE_MODES, SUB_TABS
from services.mesh_workspace import (
    MESH_WORKSPACE_HEX_READY,
    MESH_WORKSPACE_READY,
    MESH_WORKSPACE_SOLID_READY,
    mesh_workspace_stats,
    prepare_fast_hex_mesh,
    prepare_solid_mesh,
    prepare_surface_mesh,
    solid_mesh_stats,
)
from services.mesh_workspace_options import (
    MESH_WORKSPACE_OPTION_FAST_HEX,
    MESH_WORKSPACE_OPTION_SOLID_TET,
)
from services.regional_surface_mesh import (
    RegionalSurfaceMeshSettings,
    apply_regional_surface_density,
)
from ui_components.mesh_workspace_page import MeshWorkspacePageMixin


ROOT = Path(__file__).resolve().parents[1]
MODE_PAGES_PATH = ROOT / "ui_components" / "mode_pages.py"
MODE_STATE_PATH = ROOT / "ui_components" / "main_window_mode_state_mixin.py"
GENERATION_MIXIN_PATH = ROOT / "ui_components" / "main_window_generation_mixin.py"
GEOMETRY_MIXIN_PATH = ROOT / "ui_components" / "main_window_geometry_project_mixin.py"
MESH_PAGE_PATH = ROOT / "ui_components" / "mesh_workspace_page.py"


import pytest
from source_behavior_fixtures import clean_widgets  # noqa: F401
from ui_components.mode_page_core_mixin import ModePageCoreMixin
from ui_components.collapsible_group_box import create_collapsible_group_box
from PySide6.QtWidgets import QPushButton

pytestmark = pytest.mark.usefixtures("clean_widgets")


class _MeshPageHost(MeshWorkspacePageMixin, ModePageCoreMixin):
    def __init__(self):
        self.app = SimpleNamespace(
            page_meta={"FEM Mesh": {"groups": []}},
            mode_titles={},
            current_mesh=None,
            current_solid_mesh=None,
        )
        self._mode_header_layouts = {}

    _make_group = staticmethod(create_collapsible_group_box)

    def _make_action_button(self, text, color):
        return QPushButton(text)

    def _create_tpms_morphology_selector(self, mode):
        return None

    def _subtitle_for_mode(self, mode):
        return mode


class MeshWorkspaceTest(unittest.TestCase):
    """Regression coverage for the Mesh workspace."""

    def test_mesh_main_tab_coexists_with_fem_dialog(self):
        from ui_components.mode_pages import ModePageBuilder

        self.assertEqual("Mesh", dict(MAIN_TABS)["mesh"])
        self.assertEqual(["Mesh"], SUB_TABS["mesh"])
        self.assertIn("Mesh", NON_GENERATIVE_MODES)
        self.assertNotIn("Surface Mesh", MODE_TITLES)
        self.assertNotIn("Surface Mesh", NON_GENERATIVE_MODES)
        self.assertTrue(issubclass(ModePageBuilder, MeshWorkspacePageMixin))

    def test_fem_mesh_dialog_reuses_workspace_controls(self):
        from unittest.mock import Mock, patch
        from PySide6.QtWidgets import QMenu, QWidget

        page = _MeshPageHost()
        page.app = QWidget()
        page.app.page_meta = {}
        content = QWidget()
        page._create_mesh_workspace_page = Mock(return_value=content)
        with patch("ui_components.mesh_workspace_page.QDialog.exec", return_value=0):
            page.open_fem_mesh_dialog()
        page._create_mesh_workspace_page.assert_called_once_with()
        self.assertEqual("FEM Mesh", content.parentWidget().windowTitle())
        from ui_components.sticky_actions_bar import _make_output_menu
        from ui_components.sticky_actions_bar_constants import (
            STICKY_FEM_MESH_BUTTON_TEXT,
        )

        owner = Mock()
        button = QPushButton()
        owner.workspace_objects_menu = QMenu(button)
        menu = _make_output_menu(owner, button)
        actions = {action.text(): action for action in menu.actions()}
        self.assertNotIn("Solid Export", actions)
        actions[STICKY_FEM_MESH_BUTTON_TEXT].trigger()
        owner.open_fem_mesh_dialog.assert_called_once_with()

    def test_prepare_surface_mesh_uses_surface_triangle_clean_path(self) -> None:
        """Surface preparation must not fall back to a passive summary only."""
        mesh = _FakeMesh()
        result = prepare_surface_mesh(mesh)
        self.assertTrue(result.ok)
        self.assertEqual(MESH_WORKSPACE_READY, result.message)
        self.assertEqual(["extract_surface", "triangulate", "clean"], mesh.calls)

    def test_prepare_surface_mesh_drops_invalid_cell_data_before_clean(self) -> None:
        """Invalid inherited cell arrays must not reach PyVista clean."""
        mesh = _FakeMesh()
        mesh.cell_data["vtkOriginalCellIds"] = [0, 1]

        result = prepare_surface_mesh(mesh)

        self.assertTrue(result.ok)
        self.assertNotIn("vtkOriginalCellIds", mesh.cell_data)

    def test_stats_detect_non_triangle_cells(self) -> None:
        """Readiness must catch quads before FEM preprocessing."""
        stats = mesh_workspace_stats(_FakeMesh(faces=[4, 0, 1, 2, 3]))
        self.assertFalse(stats.is_all_triangles)

    def test_prepare_solid_mesh_uses_volume_meshing_path(self) -> None:
        """Solid conversion must tetrahedralize the generated material field."""
        mesh = _FakeMesh()
        result = prepare_solid_mesh(mesh, _solid_field_model())
        self.assertTrue(result.ok)
        self.assertEqual(MESH_WORKSPACE_SOLID_READY, result.message)
        self.assertEqual(["extract_surface", "triangulate", "clean"], mesh.calls)
        self.assertGreater(result.stats.tetrahedra, 0)

    def test_prepare_solid_mesh_rejects_missing_signed_field(self) -> None:
        """Solid must not fall back to unconstrained surface-point Delaunay."""
        result = prepare_solid_mesh(_FakeMesh(), SimpleNamespace())

        self.assertFalse(result.ok)
        self.assertIn("signed field", result.message)

    def test_prepare_solid_mesh_uses_signed_field_when_surface_is_not_manifold(
        self,
    ) -> None:
        """Signed-field volume meshing must not be blocked by surface manifold state."""
        result = prepare_solid_mesh(_FakeMesh(is_manifold=False), _solid_field_model())
        self.assertTrue(result.ok)
        self.assertEqual(MESH_WORKSPACE_SOLID_READY, result.message)
        self.assertGreater(result.stats.tetrahedra, 0)

    def test_prepare_fast_hex_mesh_uses_signed_field(self) -> None:
        """Fast Hex must build hexahedral cells from the generated signed field."""
        result = prepare_fast_hex_mesh(
            _FakeMesh(is_manifold=False), _solid_field_model()
        )
        self.assertTrue(result.ok)
        self.assertEqual(MESH_WORKSPACE_HEX_READY, result.message)
        self.assertGreater(result.stats.hexahedra, 0)

    def test_prepare_solid_mesh_does_not_restore_old_manifold_gate(self):
        result = prepare_solid_mesh(_FakeMesh(is_manifold=False), _solid_field_model())
        self.assertTrue(result.ok, result.message)
        self.assertGreater(result.stats.tetrahedra, 0)

    def test_solid_stats_count_tetrahedral_cells(self) -> None:
        """Solid summary must report tetrahedral cells separately."""
        stats = solid_mesh_stats(_FakeSolidMesh())
        self.assertEqual(2, stats.tetrahedra)
        self.assertEqual(1, stats.hexahedra)

    def test_stale_solid_mesh_is_cleared_on_new_surface_paths(self):
        from unittest.mock import Mock
        from ui_components.main_window_generation_mixin import MainWindowGenerationMixin
        from ui_components.main_window_geometry_project_mixin import (
            MainWindowGeometryProjectMixin,
        )

        host = MainWindowGenerationMixin()
        host.current_solid_mesh = object()
        host._clear_render_scene = Mock()
        host.clear_feature_render()
        self.assertIsNone(host.current_solid_mesh)
        host = MainWindowGeometryProjectMixin()
        host.current_solid_mesh = object()
        host.current_language = "EN"
        host.preview_hint = Mock()
        host.status = Mock()
        for method in (
            "_reset_texture_history",
            "_close_main_render_settings",
            "_hide_visual_preview",
            "_update_gradient_button_state",
            "_clear_render_scene",
        ):
            setattr(host, method, Mock())
        host._clear_current_model_state()
        self.assertIsNone(host.current_solid_mesh)
        page = _MeshPageHost()
        page.app.current_solid_mesh = object()
        page.app.apply_render_settings = Mock()
        page.app.status = Mock()
        page._refresh_mesh_workspace_summary = Mock()
        page._region_density_status = Mock(return_value="refined")
        mesh = object()
        page._commit_region_density(SimpleNamespace(ok=True, mesh=mesh, stats=object()))
        self.assertIsNone(page.app.current_solid_mesh)
        self.assertIs(mesh, page.app.current_mesh)

    def test_solid_export_offers_solver_volume_formats(self):
        from ui_components import solid_mesh_export_dialog as module
        from ui_components.solid_mesh_export_constants import SOLID_MESH_EXPORT_FILTER
        from unittest.mock import patch
        from pathlib import Path

        for label, writer, suffix in (
            ("Abaqus Solid Mesh (*.inp)", "export_abaqus_volume_inp", ".inp"),
            ("Ansys Solid Mesh (*.cdb)", "export_ansys_volume_cdb", ".cdb"),
        ):
            self.assertIn(label, SOLID_MESH_EXPORT_FILTER)
            mesh = object()
            with patch.object(module, writer) as save:
                module.write_solid_mesh(mesh, "part" + suffix, label)
            save.assert_called_once_with(Path("part" + suffix), mesh)

    def test_solver_export_is_only_available_in_the_fem_workspace(self):
        from unittest.mock import Mock

        page = _MeshPageHost()
        page._export_current_solid_mesh = Mock()
        buttons = page._mesh_workspace_buttons()
        self.assertEqual(["Refresh", "Solver Export"], [b.text() for b in buttons])
        buttons[1].click()
        page._export_current_solid_mesh.assert_called_once_with()

    def test_mesh_workspace_has_mesh_type_dropdown(self):
        from unittest.mock import Mock

        page = _MeshPageHost()
        combo = page._mesh_workspace_type_combo()
        self.assertEqual(
            {MESH_WORKSPACE_OPTION_SOLID_TET, MESH_WORKSPACE_OPTION_FAST_HEX},
            {combo.itemData(i) for i in range(combo.count())},
        )
        page._fast_hex_mesh_current_object = Mock()
        page._solid_mesh_current_object = Mock()
        for option, callback in (
            (MESH_WORKSPACE_OPTION_SOLID_TET, page._solid_mesh_current_object),
            (MESH_WORKSPACE_OPTION_FAST_HEX, page._fast_hex_mesh_current_object),
        ):
            combo.setCurrentIndex(combo.findData(option))
            page._apply_selected_mesh_workspace_operation()
            callback.assert_called_once_with()

    def test_local_refinement_is_closed_and_separate_from_preparation(self):
        from PySide6.QtWidgets import QComboBox

        page = _MeshPageHost()
        preparation = page._create_mesh_preparation_group()
        refinement = page._create_local_refinement_group()
        self.assertFalse(refinement.isChecked())
        self.assertTrue(preparation.findChildren(QComboBox))
        self.assertIsNotNone(page.app.mesh_region_center_spin)
        buttons = page._mesh_workspace_buttons()
        self.assertEqual(["Refresh", "Solver Export"], [b.text() for b in buttons])

    def test_region_density_uses_compact_label_spacing(self):
        from PySide6.QtWidgets import QWidget, QLineEdit
        from PySide6.QtCore import Qt
        from constants import (
            MESH_REGION_LABEL_WIDTH,
            MESH_REGION_GRID_HORIZONTAL_SPACING,
        )

        page = _MeshPageHost()
        parent = QWidget()
        grid = page._region_density_grid()
        parent.setLayout(grid)
        field = QLineEdit()
        page._add_labeled_control(grid, 3, "Band", field)
        self.assertEqual(MESH_REGION_GRID_HORIZONTAL_SPACING, grid.horizontalSpacing())
        self.assertEqual(
            MESH_REGION_LABEL_WIDTH, grid.itemAtPosition(3, 0).widget().width()
        )
        self.assertTrue(
            grid.itemAtPosition(3, 1).alignment() & Qt.AlignmentFlag.AlignLeft
        )

    def test_region_density_uses_shared_numeric_stepper(self):
        from ui_components.numeric_stepper import NumericStepper

        page = _MeshPageHost()
        for spin in (page._region_percent_spin(25), page._region_pass_spin()):
            self.assertIsInstance(spin, NumericStepper)
            self.assertIn("spin-up-blue.svg", spin.styleSheet())

    def test_region_density_action_uses_dynamic_row(self):
        from unittest.mock import Mock
        from PySide6.QtWidgets import QWidget

        page = _MeshPageHost()
        page._apply_region_density_to_current_mesh = Mock()
        parent = QWidget()
        grid = page._region_density_grid()
        parent.setLayout(grid)
        page._add_region_density_action(grid, 7)
        button = grid.itemAtPosition(7, 1).widget()
        self.assertIsNone(grid.itemAtPosition(4, 1))
        button.click()
        page._apply_region_density_to_current_mesh.assert_called_once_with()

    def test_refresh_clicked_bool_does_not_replace_stats(self) -> None:
        """Refresh clicked(bool) must not be treated as MeshWorkspaceStats."""
        page = MeshWorkspacePageMixin()
        page.app = SimpleNamespace(
            current_mesh=None,
            current_solid_mesh=None,
            mesh_workspace_summary_label=_FakeLabel(),
            solid_mesh_summary_label=_FakeLabel(),
            mesh_workspace_readiness_label=_FakeLabel(),
        )

        page._refresh_mesh_workspace_summary(False)

        self.assertIn("Points: 0", page.app.mesh_workspace_summary_label.text)

    def test_closed_mesh_export_dialog_clears_summary_widget_references(self) -> None:
        """Solid refresh must not target labels deleted with the export dialog."""
        page = MeshWorkspacePageMixin()
        page.app = SimpleNamespace(
            page_meta={"FEM Mesh": {}},
            mesh_workspace_summary_label=_FakeLabel(),
            solid_mesh_summary_label=_FakeLabel(),
            mesh_workspace_readiness_label=_FakeLabel(),
        )

        page._clear_mesh_export_dialog_state()

        self.assertNotIn("FEM Mesh", page.app.page_meta)
        self.assertIsNone(page.app.mesh_workspace_summary_label)
        self.assertIsNone(page.app.solid_mesh_summary_label)
        self.assertIsNone(page.app.mesh_workspace_readiness_label)

    def test_region_density_subdivides_selected_surface_band(self) -> None:
        """Regional density must refine only the selected surface band."""
        mesh = _pyvista_square_mesh()
        result = apply_regional_surface_density(
            mesh, RegionalSurfaceMeshSettings("X", 25.0, 40.0, 1)
        )

        self.assertTrue(result.ok)
        self.assertEqual(1, result.selected_cells)
        self.assertEqual(5, result.stats.cells)

    def test_mesh_workspace_keeps_local_refinement_in_advanced_controls(self):
        from unittest.mock import Mock

        page = _MeshPageHost()
        page._apply_region_density_to_current_mesh = Mock()
        group = page._create_local_refinement_group()
        self.assertIn("Local Refinement", group.title())
        self.assertFalse(group.isChecked())
        group.setChecked(True)
        buttons = group.findChildren(QPushButton)
        self.assertEqual(1, len(buttons))
        buttons[0].click()
        page._apply_region_density_to_current_mesh.assert_called_once_with()


class _FakeMesh:
    """Minimal mesh double for the Mesh workspace service."""

    def __init__(self, faces=None, is_manifold=True):
        self.n_points = 4
        self.n_cells = 1
        self.faces = faces or [3, 0, 1, 2]
        self.bounds = (0, 2, 0, 3, 0, 4)
        self.is_manifold = is_manifold
        self.calls = []
        self.cell_data = {}

    def extract_surface(self, algorithm=None):
        self.calls.append("extract_surface")
        return self

    def triangulate(self):
        self.calls.append("triangulate")
        return self

    def clean(self):
        self.calls.append("clean")
        return self


class _FakeSolidMesh:
    """Minimal tetrahedral mesh double."""

    n_points = 5
    n_cells = 4
    celltypes = [10, 5, 10, 12]
    bounds = (0, 1, 0, 1, 0, 1)


class _FakeLabel:
    """Minimal QLabel double that records text."""

    text = ""

    def setText(self, value: str) -> None:
        self.text = value


def _solid_field_model():
    return SimpleNamespace(
        solid_signed_field=np.full((2, 2, 2), -1.0, dtype=np.float32),
        grid_min=(0.0, 0.0, 0.0),
        grid_max=(1.0, 1.0, 1.0),
    )


def _pyvista_square_mesh():
    try:
        import numpy as np
        import pyvista as pv
    except ImportError as exc:
        raise unittest.SkipTest(f"pyvista or numpy is unavailable: {exc}") from exc
    points = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]], dtype=float)
    faces = np.array([[3, 0, 1, 3], [3, 1, 2, 3]], dtype=np.int32)
    return pv.PolyData(points, faces.ravel())


if __name__ == "__main__":
    unittest.main()
