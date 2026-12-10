"""Boundary rims must follow the sheet instead of the voxel-grid staircase."""

import numpy as np
import pytest
import trimesh

from services.model_mesh_parts import iter_model_mesh_parts
from services.tpms_morph_field import MorphParameters
from services.tpms_morph_mesh import generate_morph


def test_rust_and_vtk_agree_on_all_hexahedron_contour_cases():
    import vtk
    from vtkmodules.util.numpy_support import numpy_to_vtk

    from core.precise_surface_contour import precise_contour_mesh

    native = getattr(pytest.importorskip("gitterburg_accel"), "extract_morph_contour", None)
    if native is None:
        pytest.skip("Installed accelerator predates precise Morph contouring")
    corners = ((0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0),
               (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1))
    origin, spacing = (.234123456789, 1.45, -2.7), (.16, .23, .31)
    image = vtk.vtkImageData()
    image.SetDimensions(2, 2, 2)
    image.SetOrigin(*origin)
    image.SetSpacing(*spacing)

    def triangles(vertices, faces):
        return sorted(tuple(sorted(map(tuple, triangle))) for triangle in np.round(vertices[faces], 12))

    for case in range(256):
        values = np.empty((2, 2, 2), np.float32)
        for i, corner in enumerate(corners, 1):
            values[corner] = -i if case & (1 << (i - 1)) else i
        image.GetPointData().SetScalars(numpy_to_vtk(values.ravel(order="F"), deep=True))
        assert triangles(*native(values, origin, spacing)) == triangles(*precise_contour_mesh(image)), case


@pytest.mark.parametrize("chunked", [False, True])
def test_oblique_sheet_has_exact_boundary_rims_and_closed_stl(monkeypatch, tmp_path, chunked):
    def plane(axes, parameters):
        x, y, z = np.meshgrid(*axes, indexing="ij", sparse=True)
        return np.abs(x + .4 * y + .2 * z - 1.5) / np.sqrt(1.2), 0., 0.

    monkeypatch.setattr("services.tpms_morph_mesh.sample_morph_grid", plane)
    monkeypatch.setattr("services.tpms_morph_streamed.sample_morph_grid", plane)
    parameters = MorphParameters(dimensions=(2., 2., 2.), cell=2., spacing=.16,
                                 match_density=False, thickness=.5)
    model = generate_morph(parameters, chunked_enabled=chunked,
                           block_target_points=1_000 if chunked else None)
    try:
        mesh = trimesh.util.concatenate([
            trimesh.Trimesh(part.vertices, part.faces, process=False)
            for part in iter_model_mesh_parts(model)])
        mesh.merge_vertices(digits_vertex=7)
        cap = np.zeros(len(mesh.faces), dtype=bool)
        for axis in range(3):
            for coordinate in (0., 2.):
                cap |= np.all(np.isclose(mesh.triangles[:, :, axis], coordinate, atol=1e-7), axis=1)
        adjacency = mesh.face_adjacency
        rim_edges = mesh.face_adjacency_edges[cap[adjacency[:, 0]] != cap[adjacency[:, 1]]]
        assert len(rim_edges) > 20
        rim = mesh.vertices[np.unique(rim_edges)]
        distance = np.abs(rim @ np.array([1., .4, .2]) - 1.5) / np.sqrt(1.2)
        # The old boundary max field pulls this rim inward by almost one voxel.
        np.testing.assert_allclose(distance, parameters.thickness / 2, atol=2e-7)
        assert mesh.is_watertight and mesh.is_winding_consistent
        path = tmp_path / "oblique-sheet.stl"
        mesh.export(path)
        loaded = trimesh.load_mesh(path)
        assert loaded.is_watertight and loaded.volume == pytest.approx(mesh.volume, rel=1e-6)
    finally:
        for name in ("mesh_chunks", "solid_field_store", "raw_field_store"):
            resource = getattr(model, name, None)
            if resource is not None and hasattr(resource, "close"):
                resource.close()


def test_fine_fixed_blend_keeps_requested_spacing_and_valid_caps():
    parameters = MorphParameters(dimensions=(4.5, 4.5, 4.5), cell=4.5, spacing=.05,
                                 fixed_blend=True, phase_shift=(0., 0., .3), target=.2)
    model = generate_morph(parameters, chunked_enabled=True)
    try:
        assert model.profile["mesh_spacing_mm"] == .05
        assert model.profile["morph_quality"]["valid"]
        assert abs(model.stats.relative_density - .2) <= .001
    finally:
        for resource in (model.mesh_chunks, model.solid_field_store, model.raw_field_store):
            resource.close()
