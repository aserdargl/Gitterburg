"""Check actual mesh connectivity at grid-aligned sandwich interfaces."""

import numpy as np
import pytest
import trimesh
from scipy.spatial import cKDTree

from constants import SCHWARZ_PRIMITIVE_NAME
from core.analysis import extract_partitioned_solid_mesh
from services.model_mesh_parts import materialize_model_mesh
from services.model_service import generate_model
from services.sandwich_rounding import rounded_sandwich_union


def _sandwich_fields(axis):
    coordinates = np.meshgrid(
        np.linspace(-2, 2, 41), np.linspace(-2, 2, 25),
        np.linspace(-2, 2, 33), indexing="ij",
    )
    lateral = [coordinates[index] for index in range(3) if index != axis]
    position = coordinates[axis]
    core = np.maximum(np.hypot(*lateral) - 0.35, np.abs(position) - 1)
    panel = np.maximum(1 - np.abs(position), np.abs(position) - 1.5)
    return coordinates, core, panel


@pytest.mark.parametrize("axis", range(3))
@pytest.mark.parametrize("radius", [0.0, 0.02, 0.2, 0.4])
def test_both_panels_and_strut_form_one_closed_mesh(axis, radius):
    """Even a sub-voxel radius must retain both plate-to-strut contacts."""
    coordinates, core, panel = _sandwich_fields(axis)
    field = rounded_sandwich_union(core, panel, coordinates, radius)
    vertices, faces = extract_partitioned_solid_mesh(field, *coordinates, worker_count=1)
    mesh = trimesh.Trimesh(vertices, faces, process=False)
    assert mesh.is_watertight
    assert len(mesh.split(only_watertight=False)) == 1
    assert np.all(field <= np.minimum(core, panel))


def test_contact_repair_does_not_fill_a_real_gap():
    """A sharp union must not connect a core which ends before the panels."""
    coordinates, core, panel = _sandwich_fields(2)
    separated = np.maximum(core, np.abs(coordinates[2]) - 0.75)
    expected = np.minimum(separated, panel)
    actual = rounded_sandwich_union(separated, panel, coordinates, 0.0)
    np.testing.assert_array_equal(actual, expected)


@pytest.mark.parametrize("dtype", [np.float32, np.float64])
def test_radius_preserves_every_existing_solid_sample(dtype):
    """Rounding is additive for both supported field precisions."""
    coordinates, core, panel = _sandwich_fields(2)
    core, panel = core.astype(dtype), panel.astype(dtype)
    sharp = rounded_sandwich_union(core, panel, coordinates, 0.0)
    interior = np.minimum(core, panel) < 0
    for radius in (0.02, 0.2, 0.8):
        rounded = rounded_sandwich_union(core, panel, coordinates, radius)
        assert rounded.dtype == dtype
        assert np.all(rounded <= sharp)
        np.testing.assert_array_equal(rounded[interior], sharp[interior])


@pytest.mark.parametrize("spacing", [0.2, 0.25])
def test_bcc_generation_retains_z_panel_contacts(spacing):
    """The application BCC route must keep both 0.5 mm panels attached."""
    values = {
        "length": 4.0, "width": 4.0, "height": 4.0, "mesh": spacing,
        "boundary": "Cuboid", "radius": 0.0, "cell": 2.0, "density": 30.0,
        "tpms": "BCC", "lattice_family": "lattice", "tpms_morphology": "Solid",
        "tpms_solid_phase": "Phase A", "sandwich_enabled": True,
        "sandwich_axis": "z", "sandwich_thickness": 0.5, "sandwich_rounding_mm": 0.2,
    }
    model = generate_model("Normal", values)
    mesh = trimesh.Trimesh(model.vertices, model.faces, process=False)
    assert mesh.is_watertight
    assert len(mesh.split(only_watertight=False)) == 1


@pytest.mark.parametrize("chunked", [False, True])
def test_schwarz_primitive_core_is_symmetric_with_wider_panels(chunked):
    values = {
        "length": 15.0, "width": 15.0, "height": 37.5, "mesh": 0.1875,
        "boundary": "Cuboid", "cell": 7.5, "density": 35.0,
        "tpms": SCHWARZ_PRIMITIVE_NAME, "lattice_family": "tpms",
        "sandwich_enabled": True, "sandwich_axis": "z", "sandwich_thickness": 5.0,
        "sandwich_size_x": 20.0, "sandwich_size_y": 20.0, "sandwich_rounding_mm": 2.0,
        "streamed_generation_requested": chunked,
    }
    model = generate_model("Normal", values)
    stores = (model.mesh_chunks, model.solid_field_store, model.raw_field_store,
              model.threshold_field_store)
    try:
        vertices, _ = materialize_model_mesh(model)
        z_min, z_max = vertices[:, 2].min(), vertices[:, 2].max()
        for plate in (vertices[vertices[:, 2] < z_min + 1.0],
                      vertices[vertices[:, 2] > z_max - 1.0]):
            np.testing.assert_allclose(np.ptp(plate[:, :2], axis=0), [20.0, 20.0], atol=0.01)

        tree = cKDTree(vertices)
        for axis in (0, 1):
            reflected = vertices.copy()
            reflected[:, axis] = vertices[:, axis].min() + vertices[:, axis].max() - vertices[:, axis]
            distances, _ = tree.query(reflected)
            assert distances.max() < 0.001
    finally:
        for store in stores:
            if hasattr(store, "close"):
                store.close()
