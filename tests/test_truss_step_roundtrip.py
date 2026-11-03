"""Normal truss products must survive actual CAD construction and STEP readback."""

import numpy as np
import pytest
import trimesh
from unittest.mock import patch

from services.model_service import generate_model
from services.step_mesh_exporter import export_step_geometry
from services.step_mesh_validation import validated_step_mesh
from services.step_solid_kernel import export_step_solid


@pytest.mark.parametrize("structure,size", [("Cubic", 2.), ("BCC", 2.), ("Octet Truss", 2.), ("FCC", 4.), ("Diamond Truss", 2.)])
@pytest.mark.parametrize("spacing", [.4, .2])
def test_normal_truss_roundtrip_preserves_mesh_metrics(tmp_path, structure, size, spacing):
    """Shared CAD edges must retain the original area, volume and disconnected solids."""
    model = generate_model("Normal", _values(structure, spacing, size), is_preview=False)
    mesh = validated_step_mesh(model.vertices, model.faces).value
    if mesh.volume < 0:
        mesh.invert()
    components = mesh.split(only_watertight=False, repair=False)
    assert all(component.is_watertight for component in components)
    report = export_step_geometry(tmp_path / "truss.step", model.vertices, model.faces)
    assert report["open_components"] == 0
    assert report["shells"] == len(components)
    assert report["volume"] == pytest.approx(mesh.volume, rel=1e-5, abs=1e-7)
    assert report["area"] == pytest.approx(mesh.area, rel=1e-5, abs=1e-7)
    np.testing.assert_allclose(report["bounds"], mesh.bounds.ravel(), rtol=1e-5, atol=1e-7)


def test_thin_solid_survives_step_roundtrip(tmp_path):
    """A thin valid solid must retain its physical thickness through CAD exchange."""
    mesh = trimesh.creation.box(extents=[1e-6, 1., 1.])
    mesh.apply_translation([1., 0., 0.])
    report = export_step_geometry(tmp_path / "thin.step", mesh.vertices, mesh.faces)
    assert report["solids"] == 1
    assert report["volume"] == pytest.approx(mesh.volume, rel=1e-5)
    assert report["area"] == pytest.approx(mesh.area, rel=1e-5)


def test_lossy_sub_rounding_limit_exchange_preserves_destination(tmp_path):
    """An absolute tolerance must not conceal large relative loss of a tiny volume."""
    mesh = trimesh.creation.box(extents=[1e-9, 1., 1.])
    mesh.apply_translation([1., 0., 0.])
    result = validated_step_mesh(mesh.vertices, mesh.faces)
    assert result.is_success and len(result.value.vertices) == len(mesh.vertices)
    output = tmp_path / "existing.step"
    output.write_bytes(b"original")
    with pytest.raises(ValueError, match="STEP round-trip changed volume"):
        export_step_geometry(output, mesh.vertices, mesh.faces)
    assert output.read_bytes() == b"original"


def test_nonmanifold_input_is_diagnosed_before_cad_construction(tmp_path):
    """Three faces sharing one edge must not be silently converted into a solid."""
    vertices = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1], [0, -1, 0]], dtype=float)
    faces = np.array([[0, 1, 2], [1, 0, 3], [0, 1, 4]])
    with patch("services.step_solid_kernel.build_indexed_step_shell") as build:
        with pytest.raises(ValueError, match="1 non-manifold edges"):
            export_step_solid(tmp_path / "bad.step", vertices, faces, allow_open=True)
    build.assert_not_called()


def test_unresolved_generated_nonmanifold_mesh_is_reported(tmp_path):
    """A singular coarse FCC boundary needs a topology report, not invented solids."""
    with patch("core.analysis._requires_precise_contour", return_value=False):
        model = generate_model("Normal", _values("FCC", .4, 2.), is_preview=False)
    output = tmp_path / "existing.step"
    output.write_bytes(b"original")
    with pytest.raises(ValueError, match="non-manifold edges"):
        export_step_geometry(output, model.vertices, model.faces)
    assert output.read_bytes() == b"original"


def _values(structure, spacing, size):
    return dict(length=size, width=size, height=size, mesh=spacing, boundary="Cuboid", radius=0.,
                cell=2., density=30., tpms=structure, lattice_family="lattice",
                tpms_morphology="Solid", tpms_solid_phase="Phase A")
