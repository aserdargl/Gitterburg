"""Exercise actual CAD exchange for generated, imported and edited geometry."""

import numpy as np
import pytest
import trimesh
from OCP.BRepPrimAPI import BRepPrimAPI_MakeSphere

from services.import_geometry import load_imported_geometry
from services.solid_primitive_model import build_solid_primitive_model
from services.solid_primitive_spec import SolidPrimitiveSpec
from services.solid_primitive_constants import SOLID_SURFACE_XY
from services.step_mesh_exporter import export_step_geometry
from services.step_solid_kernel import export_native_step, export_step_solid


def test_open_triangle_is_surface_not_invented_solid(tmp_path):
    """An isolated triangle survives STEP exchange without added thickness."""
    report = export_step_geometry(tmp_path / "surface.step", np.eye(3), np.array([[0, 1, 2]]))
    assert report["solids"] == 0
    assert report["faces"] == 1
    assert report["open_components"] == 1


def test_mixed_open_and_closed_components_are_all_exported(tmp_path):
    """A mixed scene must retain the open sheet alongside two closed bodies."""
    box = trimesh.creation.box()
    other = box.copy()
    other.apply_translation([3, 0, 0])
    sheet = trimesh.Trimesh(vertices=np.eye(3) + 6, faces=[[0, 1, 2]])
    mesh = trimesh.util.concatenate([box, other, sheet])
    report = export_step_geometry(tmp_path / "mixed.step", mesh.vertices, mesh.faces)
    assert report["solids"] == 2
    assert report["open_components"] == 1
    assert report["area"] == pytest.approx(mesh.area)


def test_nested_voids_are_not_filled(tmp_path):
    """An inner boundary is a cavity and its nested island remains material."""
    parts = [trimesh.creation.box(extents=[size] * 3) for size in (4, 2, 1)]
    parts[1].invert()
    mesh = trimesh.util.concatenate(parts)
    report = export_step_geometry(tmp_path / "hollow.step", mesh.vertices, mesh.faces)
    assert report["solids"] == 2
    assert report["volume"] == pytest.approx(64 - 8 + 1)


def test_nested_independent_bodies_remain_solids(tmp_path):
    """Same-orientation nested bodies must not silently become a cavity."""
    mesh = trimesh.util.concatenate([trimesh.creation.box(extents=[size] * 3) for size in (4, 2)])
    report = export_step_geometry(tmp_path / "bodies.step", mesh.vertices, mesh.faces)
    assert report["solids"] == 2
    assert report["volume"] == pytest.approx(64 + 8)


@pytest.mark.parametrize("kind,faces", [("box", 6), ("cylinder", 3), ("sphere", 1)])
def test_primitives_preserve_analytic_faces(tmp_path, kind, faces):
    """Native primitive export must not expand into thousands of CAD triangles."""
    model = build_solid_primitive_model(SolidPrimitiveSpec("solid", kind, kind, SOLID_SURFACE_XY)).value
    report = export_step_geometry(tmp_path / f"{kind}.step", model.vertices, model.faces,
                                  native_source=model.step_native_source)
    assert report["representation"] == "native"
    assert report["faces"] == faces
    assert report["volume"] == pytest.approx(model.stats.solid_volume)


def test_edited_primitive_cannot_export_stale_native_shape(tmp_path):
    """A geometry edit invalidates the exact-source shortcut."""
    model = build_solid_primitive_model(SolidPrimitiveSpec("solid", "box", "box", SOLID_SURFACE_XY)).value
    vertices = model.vertices * 2
    report = export_step_geometry(tmp_path / "edited.step", vertices, model.faces,
                                  native_source=model.step_native_source)
    assert report["representation"] == "faceted"
    assert report["volume"] == pytest.approx(model.stats.solid_volume * 8)


def test_import_snapshot_survives_source_file_removal(tmp_path):
    """Imported analytic surfaces are exported from their captured CAD data."""
    original = tmp_path / "original.step"
    export_native_step(original, BRepPrimAPI_MakeSphere(2).Shape())
    geometry = load_imported_geometry(str(original))
    original.unlink()
    faces = geometry.mesh.faces.reshape(-1, 4)[:, 1:]
    report = export_step_geometry(tmp_path / "copy.step", geometry.mesh.points, faces,
                                  native_source=geometry.step_native_source)
    assert report["representation"] == "native"
    assert report["faces"] == 1


@pytest.mark.parametrize("mutation", ["nan", "index", "degenerate"])
def test_invalid_input_preserves_destination(tmp_path, mutation):
    """Invalid data must be rejected, never silently discarded or repaired."""
    mesh = trimesh.creation.box()
    vertices, faces = mesh.vertices.copy(), mesh.faces.copy()
    if mutation == "nan":
        vertices[0, 0] = np.nan
    elif mutation == "index":
        faces[0, 0] = len(vertices)
    else:
        faces[0, 0] = faces[0, 1]
    destination = tmp_path / "keep.step"
    destination.write_bytes(b"original")
    with pytest.raises(ValueError, match="valid non-degenerate"):
        export_step_geometry(destination, vertices, faces)
    assert destination.read_bytes() == b"original"


@pytest.mark.parametrize("family", ["tpms", "truss", "porous", "hybrid"])
def test_implicit_family_boundaries_use_same_step_path(tmp_path, family):
    """Exercise representative implicit boundaries through the real CAD kernel."""
    from skimage.measure import marching_cubes

    x, y, z = np.mgrid[-np.pi:np.pi:12j, -np.pi:np.pi:12j, -np.pi:np.pi:12j]
    gyroid = np.sin(x) * np.cos(y) + np.sin(y) * np.cos(z) + np.sin(z) * np.cos(x)
    rods = np.minimum.reduce([x*x + y*y, y*y + z*z, z*z + x*x]) - 0.8
    fields = dict(tpms=np.abs(gyroid) - .5, truss=rods,
                  porous=.8 - (np.sin(x)**2 + np.sin(y)**2 + np.sin(z)**2),
                  hybrid=np.minimum(np.abs(gyroid) - .5, rods))
    vertices, faces, _, _ = marching_cubes(np.pad(fields[family], 1, constant_values=2), level=0)
    report = export_step_solid(tmp_path / f"{family}.step", vertices, faces)
    assert report["solids"] > 0
    assert report["open_components"] == 0
