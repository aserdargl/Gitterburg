"""Regression coverage for immediate imported-geometry display."""

from pathlib import Path
from types import SimpleNamespace

import pyvista as pv
import vedo

from services.import_preview_mesh import load_import_preview_mesh, load_region_import_preview
from services.region_project_domain import RegionRecipe
from ui_components.geometry_background_callbacks_mixin import GeometryBackgroundCallbacksMixin
from ui_components.region_designer_preview_mixin import RegionDesignerPreviewMixin
from ui_components.render_scalar_mixin import RenderScalarMixin


ROOT = Path(__file__).resolve().parents[1]


class _Label:
    def setText(self, text: str) -> None:
        self.text = text

    def show(self) -> None:
        self.visible = True


class _Cache:
    def clear(self) -> None:
        self.cleared = True


class _ImportHost(GeometryBackgroundCallbacksMixin):
    def __init__(self) -> None:
        self.model_cache = _Cache()
        self.imported_geometry_label = _Label()
        self.status = _Label()
        self.current_model = object()
        self.current_solid_mesh = object()
        self.current_mesh_parts = [object()]
        self.gradient_enabled = True
        self.csa_enabled = True
        self.field_view_enabled = True

    def _sync_imported_geometry_boundary_options(self, auto_select: bool = False) -> None:
        self.auto_select = auto_select

    def _update_gradient_button_state(self) -> None:
        self.overlay_buttons_updated = True

    def apply_render_settings(self, reset_camera: bool) -> None:
        self.rendered = (self.current_mesh, reset_camera)


class _DesignerPreviewHost(RegionDesignerPreviewMixin):
    def _render_model(self, model) -> None:
        self.rendered_model = model


class _RegionColorHost(RenderScalarMixin):
    def __init__(self, overlay_info: dict) -> None:
        self.current_model = None
        self.current_import_overlay_info = overlay_info


def test_boundary_import_renders_raw_mesh_immediately() -> None:
    """A loaded boundary must enter the viewport before generation."""
    host = _ImportHost()
    mesh = object()

    host._commit_imported_geometry(SimpleNamespace(mesh=mesh, name="part.stl"))

    assert host.rendered == (mesh, True)
    assert host.current_model is None
    assert host.current_solid_mesh is None
    assert host.current_mesh_parts == []
    assert not host.gradient_enabled


def test_all_geometry_import_surfaces_use_immediate_preview_route() -> None:
    """Texture and both Region import screens must keep the shared preview path."""
    texture = (ROOT / "ui_components" / "texture_selection_mixin.py").read_text(encoding="utf-8")
    studio = (ROOT / "ui_components" / "region_studio_contacts_mixin.py").read_text(encoding="utf-8")
    designer = (ROOT / "ui_components" / "region_designer_table_mixin.py").read_text(encoding="utf-8")

    assert "self._show_imported_mesh(geometry.mesh, reset_camera=True, native_source=" in texture
    assert "self._show_region_import_preview()" in studio
    assert "self._show_imported_regions()" in designer


def test_multiple_imports_are_combined_for_one_immediate_preview(tmp_path: Path) -> None:
    """Every selected file must be visible in the combined import preview."""
    first_path = tmp_path / "first.stl"
    second_path = tmp_path / "second.stl"
    pv.Cube(center=(-2.0, 0.0, 0.0)).triangulate().save(first_path)
    pv.Cube(center=(2.0, 0.0, 0.0)).triangulate().save(second_path)

    mesh = load_import_preview_mesh((str(first_path), str(second_path)))

    assert mesh.n_cells == 24
    assert mesh.bounds[0] < -2.0
    assert mesh.bounds[1] > 2.0


def test_region_designer_keeps_colored_import_preview_as_current_model(tmp_path: Path) -> None:
    """Region Designer must retain colored import metadata for immediate redraws."""
    host = _DesignerPreviewHost()
    path = tmp_path / "region.stl"
    pv.Cube().triangulate().save(path)
    preview = load_region_import_preview((RegionRecipe("R1", str(path), color="#E53935"),))

    host._render_imported_preview(preview)

    assert host.current_model is preview
    assert host.rendered_model.overlay_info["regions"][0]["color"] == "#E53935"


def test_region_import_preview_preserves_r1_r2_colors_and_face_ranges(tmp_path: Path) -> None:
    """Separated imported objects must reach the renderer with their recipe colors."""
    paths = (tmp_path / "r1.stl", tmp_path / "r2.stl")
    pv.Cube(center=(-2.0, 0.0, 0.0)).triangulate().save(paths[0])
    pv.Cube(center=(2.0, 0.0, 0.0)).triangulate().save(paths[1])
    recipes = (
        RegionRecipe("R1", str(paths[0]), color="#E53935"),
        RegionRecipe("R2", str(paths[1]), color="#1E88E5"),
    )

    preview = load_region_import_preview(recipes)

    regions = preview.overlay_info["regions"]
    assert [(item["name"], item["color"]) for item in regions] == [
        ("R1", "#E53935"),
        ("R2", "#1E88E5"),
    ]
    assert [(item["start"], item["end"]) for item in regions] == [(0, 12), (12, 24)]


def test_import_overlay_is_available_without_a_generated_model() -> None:
    """The renderer must consume imported R1/R2 colors before generation."""
    overlay = {"mode": "regions", "regions": [{"name": "R1", "color": "#E53935"}]}

    resolved = _RegionColorHost(overlay)._region_overlay_for_display()

    assert resolved is overlay


def test_imported_r1_r2_actor_uses_exact_assigned_colors(tmp_path: Path) -> None:
    """Immediate VTK actor colors must exactly match the R1/R2 recipe colors."""
    paths = (tmp_path / "red.stl", tmp_path / "blue.stl")
    pv.Cube(center=(-2.0, 0.0, 0.0)).triangulate().save(paths[0])
    pv.Cube(center=(2.0, 0.0, 0.0)).triangulate().save(paths[1])
    preview = load_region_import_preview((
        RegionRecipe("R1", str(paths[0]), color="#E53935"),
        RegionRecipe("R2", str(paths[1]), color="#1E88E5"),
    ))
    actor = vedo.Mesh(preview.mesh)

    assert _RegionColorHost(preview.overlay_info)._apply_region_cell_colors(actor)

    colors = actor.actor.GetMapper().GetInput().GetCellData().GetScalars()
    assert colors.GetTuple4(0)[:3] == (229.0, 57.0, 53.0)
    assert colors.GetTuple4(12)[:3] == (30.0, 136.0, 229.0)
