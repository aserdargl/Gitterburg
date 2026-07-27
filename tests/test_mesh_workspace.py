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
    MESH_WORKSPACE_MESH_OPTIONS,
    MESH_WORKSPACE_OPTION_FAST_HEX,
    MESH_WORKSPACE_OPTION_SOLID_TET,
)
from services.regional_surface_mesh import RegionalSurfaceMeshSettings, apply_regional_surface_density
from ui_components.mesh_workspace_page import MeshWorkspacePageMixin


ROOT = Path(__file__).resolve().parents[1]
MODE_PAGES_PATH = ROOT / "ui_components" / "mode_pages.py"
MODE_STATE_PATH = ROOT / "ui_components" / "main_window_mode_state_mixin.py"
GENERATION_MIXIN_PATH = ROOT / "ui_components" / "main_window_generation_mixin.py"
GEOMETRY_MIXIN_PATH = ROOT / "ui_components" / "main_window_geometry_project_mixin.py"
MESH_PAGE_PATH = ROOT / "ui_components" / "mesh_workspace_page.py"


class MeshWorkspaceTest(unittest.TestCase):
    """Regression coverage for the Mesh workspace."""

    def test_mesh_export_has_no_navigation_fallback(self) -> None:
        """Mesh preparation must only be opened from the shared export action."""
        tab_ids = {tab_id for tab_id, _label in MAIN_TABS}
        self.assertNotIn("mesh", tab_ids)
        self.assertNotIn("mesh", SUB_TABS)
        self.assertNotIn("Surface Mesh", MODE_TITLES)
        self.assertNotIn("Surface Mesh", NON_GENERATIVE_MODES)
        source = MODE_PAGES_PATH.read_text(encoding="utf-8")
        self.assertIn("MeshWorkspacePageMixin", source)
        self.assertNotIn('if mode == "Surface Mesh"', source)

    def test_fem_mesh_dialog_reuses_workspace_controls(self) -> None:
        """FEM Mesh must open the existing volume-mesh settings surface."""
        source = MESH_PAGE_PATH.read_text(encoding="utf-8")
        sticky_source = (ROOT / "ui_components" / "sticky_actions_bar.py").read_text(encoding="utf-8")
        self.assertIn("def open_fem_mesh_dialog", source)
        self.assertIn("self._create_mesh_workspace_page()", source)
        self.assertIn("owner.open_fem_mesh_dialog", sticky_source)
        self.assertIn('MESH_WORKSPACE_MODE = "FEM Mesh"', source)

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

    def test_prepare_solid_mesh_uses_signed_field_when_surface_is_not_manifold(self) -> None:
        """Signed-field volume meshing must not be blocked by surface manifold state."""
        result = prepare_solid_mesh(_FakeMesh(is_manifold=False), _solid_field_model())
        self.assertTrue(result.ok)
        self.assertEqual(MESH_WORKSPACE_SOLID_READY, result.message)
        self.assertGreater(result.stats.tetrahedra, 0)

    def test_prepare_fast_hex_mesh_uses_signed_field(self) -> None:
        """Fast Hex must build hexahedral cells from the generated signed field."""
        result = prepare_fast_hex_mesh(_FakeMesh(is_manifold=False), _solid_field_model())
        self.assertTrue(result.ok)
        self.assertEqual(MESH_WORKSPACE_HEX_READY, result.message)
        self.assertGreater(result.stats.hexahedra, 0)

    def test_prepare_solid_mesh_does_not_restore_old_manifold_gate(self) -> None:
        """Solid conversion must not regress to the old surface-manifold blocker."""
        source = (ROOT / "services" / "mesh_workspace.py").read_text(encoding="utf-8")
        self.assertNotIn("Solid mesh needs a closed manifold surface", source)

    def test_solid_stats_count_tetrahedral_cells(self) -> None:
        """Solid summary must report tetrahedral cells separately."""
        stats = solid_mesh_stats(_FakeSolidMesh())
        self.assertEqual(2, stats.tetrahedra)
        self.assertEqual(1, stats.hexahedra)

    def test_stale_solid_mesh_is_cleared_on_new_surface_paths(self) -> None:
        """Old solid mesh state must not survive a new or cleared model."""
        self.assertIn("self.current_solid_mesh = None", GENERATION_MIXIN_PATH.read_text(encoding="utf-8"))
        self.assertIn("self.current_solid_mesh = None", GEOMETRY_MIXIN_PATH.read_text(encoding="utf-8"))
        self.assertIn("self.app.current_solid_mesh = None", MESH_PAGE_PATH.read_text(encoding="utf-8"))

    def test_solid_export_offers_solver_volume_formats(self) -> None:
        """Volume export must expose Abaqus and Ansys solid mesh formats."""
        source = (ROOT / "ui_components" / "solid_mesh_export_dialog.py").read_text(encoding="utf-8")
        source += (ROOT / "ui_components" / "solid_mesh_export_constants.py").read_text(encoding="utf-8")
        self.assertIn("Abaqus Solid Mesh (*.inp)", source)
        self.assertIn("Ansys Solid Mesh (*.cdb)", source)
        self.assertIn("export_abaqus_volume_inp", source)
        self.assertIn("export_ansys_volume_cdb", source)

    def test_solver_export_is_only_available_in_the_fem_workspace(self) -> None:
        """Solver output must not retain a separate sticky Solid Export path."""
        sticky = (ROOT / "ui_components" / "sticky_actions_bar.py").read_text(encoding="utf-8")
        workspace = MESH_PAGE_PATH.read_text(encoding="utf-8")
        self.assertIn("Solver Export", workspace)
        self.assertIn("_export_current_solid_mesh", workspace)
        self.assertNotIn("Solid Export", sticky)

    def test_mesh_workspace_has_mesh_type_dropdown(self) -> None:
        """Mesh operations must be selected through one dropdown-backed Apply path."""
        values = {option.value for option in MESH_WORKSPACE_MESH_OPTIONS}
        self.assertEqual({MESH_WORKSPACE_OPTION_SOLID_TET, MESH_WORKSPACE_OPTION_FAST_HEX}, values)
        source = MESH_PAGE_PATH.read_text(encoding="utf-8")
        self.assertIn("_mesh_workspace_type_combo", source)
        self.assertIn("_apply_selected_mesh_workspace_operation", source)

    def test_local_refinement_is_closed_and_separate_from_preparation(self) -> None:
        """Local FEM refinement must not obscure the basic mesh export flow."""
        group_source = _function_source("_create_mesh_preparation_group", "_create_local_refinement_group")
        refinement_source = _function_source("_create_local_refinement_group", "_region_density_grid")
        action_source = _function_source("_mesh_workspace_buttons", "_mesh_workspace_type_combo")

        self.assertIn("_add_mesh_workspace_options", group_source)
        self.assertIn("create_collapsible_group_box", refinement_source)
        self.assertIn("collapsed=True", refinement_source)
        self.assertIn("_add_region_density_controls", refinement_source)
        self.assertNotIn("_mesh_workspace_type_combo()", action_source)
        self.assertNotIn("MESH_REGION_MESH_APPLY_TEXT", action_source)

    def test_region_density_uses_compact_label_spacing(self) -> None:
        """Region Density labels and inputs must stay visually tight."""
        source = MESH_PAGE_PATH.read_text(encoding="utf-8")
        labeled_source = _function_source("_add_labeled_control", "_add_region_density_action")

        self.assertIn("MESH_REGION_GRID_HORIZONTAL_SPACING", source)
        self.assertIn("setFixedWidth(MESH_REGION_LABEL_WIDTH)", labeled_source)
        self.assertIn("Qt.AlignmentFlag.AlignLeft", labeled_source)

    def test_region_density_uses_shared_numeric_stepper(self) -> None:
        """Region Density must not restore legacy local spinbox controls."""
        source = MESH_PAGE_PATH.read_text(encoding="utf-8")

        self.assertIn("from ui_components.numeric_stepper import NumericStepper", source)
        self.assertIn("NumericStepper(", source)
        self.assertNotIn("QDoubleSpinBox()", source)
        self.assertNotIn("QSpinBox()", source)

    def test_region_density_action_uses_dynamic_row(self) -> None:
        """Region Density action must follow inserted rows without a fixed index."""
        source = _function_source("_add_region_density_action", "_create_solid_mesh_summary_group")

        self.assertIn("row: int", source)
        self.assertIn("grid.addWidget(button, row", source)
        self.assertNotIn("grid.addWidget(button, 4", source)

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
        result = apply_regional_surface_density(mesh, RegionalSurfaceMeshSettings("X", 25.0, 40.0, 1))

        self.assertTrue(result.ok)
        self.assertEqual(1, result.selected_cells)
        self.assertEqual(5, result.stats.cells)

    def test_mesh_workspace_keeps_local_refinement_in_advanced_controls(self) -> None:
        """Local refinement must remain available without dominating mesh export."""
        source = MESH_PAGE_PATH.read_text(encoding="utf-8")
        self.assertIn("_create_local_refinement_group", source)
        self.assertIn("MESH_LOCAL_REFINEMENT_TITLE", source)
        self.assertIn("_apply_region_density_to_current_mesh", source)
        self.assertIn("apply_regional_surface_density", source)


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


def _function_source(function_name: str, next_function_name: str) -> str:
    source = MESH_PAGE_PATH.read_text(encoding="utf-8")
    start = source.index(f"    def {function_name}")
    end = source.index(f"    def {next_function_name}", start)
    return source[start:end]


if __name__ == "__main__":
    unittest.main()
