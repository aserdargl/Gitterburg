"""Physical contact, reversible edits and support export regressions."""

from dataclasses import asdict, replace

import numpy as np
import pytest
import trimesh

from services.conical_supports import SUPPORTS_KEY, SupportSettings, add_conical_supports, support_source
from services.disk_mesh_chunks import DiskMeshChunks
from services.mesh_chunk import MeshChunk
from services.model_mesh_parts import iter_model_mesh_parts
from services.solid_primitive_constants import SOLID_SURFACE_XY
from services.solid_primitive_model import build_solid_primitive_model
from services.solid_primitive_spec import SolidPrimitiveSpec


def box():
    return build_solid_primitive_model(SolidPrimitiveSpec(
        "test", "box", "Sample", SOLID_SURFACE_XY,
        length=10., width=10., height=2.,
    )).value


def test_closed_supports_touch_specimen_and_plate_without_mutating_source():
    source = box()
    original = source.vertices.copy()
    result = add_conical_supports(source, SupportSettings())
    assert result.profile["support_count"] == 4
    assert result.vertices[:, 2].min() == 0.
    assert result.vertices[:len(original), 2].min() == 5.
    np.testing.assert_array_equal(source.vertices, original)
    mesh = trimesh.Trimesh(result.vertices, result.faces, process=False)
    pieces = mesh.split(only_watertight=True)
    assert len(pieces) == 5
    assert all(piece.is_volume for piece in pieces)
    assert all(np.isclose(piece.bounds[1, 2], 5.2) for piece in pieces[1:])
    assert support_source(result) is source
    assert add_conical_supports(result, None) is source
    assert result.stats is source.stats


def test_settings_update_replaces_supports_instead_of_accumulating():
    source = box()
    first = add_conical_supports(source, SupportSettings())
    assert add_conical_supports(first, SupportSettings()) is first
    second = add_conical_supports(first, SupportSettings(height=8., spacing=3.))
    assert second.profile["support_count"] == 9
    assert support_source(second) is source
    assert np.isclose(second.vertices[:len(source.vertices), 2].min(), 8.)


def test_rays_skip_empty_space_between_separate_parts():
    source = box()
    left = trimesh.creation.box(extents=(2., 4., 1.))
    right = left.copy()
    left.apply_translation((-4., 0., 0.))
    right.apply_translation((4., 0., 0.))
    mesh = trimesh.util.concatenate((left, right))
    source = replace(source, vertices=mesh.vertices, faces=mesh.faces)
    result = add_conical_supports(source, SupportSettings(spacing=2.5, base_diameter=1.))
    # The two inner grid sites fall in empty air; only outer sites hit material.
    assert result.profile["support_count"] == 2


def test_disk_chunks_remain_disk_backed_and_export_contains_supports(tmp_path):
    from services.mesh_exporter import export_model_mesh

    source = box()
    chunks = DiskMeshChunks()
    chunks.append(MeshChunk(source.vertices, source.faces))
    source = replace(source, vertices=np.empty((0, 3)), faces=np.empty((0, 3), int), mesh_chunks=chunks)
    result = add_conical_supports(source, SupportSettings())
    assert isinstance(result.mesh_chunks, DiskMeshChunks)
    assert len(result.mesh_chunks) == 2
    assert len(source.mesh_chunks) == 1
    assert not len(result.vertices)
    for kind in ("STL", "3MF"):
        path = tmp_path / ("supports." + kind.lower())
        export_model_mesh(str(path), result, kind)
        assert path.stat().st_size > 100
    exported = trimesh.load(tmp_path / "supports.stl", force="mesh")
    assert exported.bounds[0, 2] == 0.
    assert len(exported.split()) == 5


@pytest.mark.parametrize("options", [
    {"spacing": 1.}, {"tip_diameter": 3.}, {"height": -1.}, {"embed": float("nan")},
])
def test_invalid_settings_rejected(options):
    with pytest.raises(ValueError):
        add_conical_supports(box(), replace(SupportSettings(), **options))


def test_site_limit_and_cancel_are_explicit():
    from services.model_service_fields import GenerationCancelledError

    with pytest.raises(ValueError, match="Increase support spacing"):
        add_conical_supports(box(), SupportSettings(spacing=.02, base_diameter=.01, tip_diameter=.005))
    with pytest.raises(GenerationCancelledError):
        add_conical_supports(box(), SupportSettings(), lambda: True)


def test_generation_applies_supports_after_centering():
    from services.model_generation_result import generate_model_result

    values = dict(tpms="Gyroid", lattice_family="tpms", cell=2., length=4., width=4.,
                  height=4., boundary="Cuboid", density=30., mesh=18,
                  z_origin_mode="centered", conical_supports=asdict(SupportSettings(spacing=3.)))
    result = generate_model_result("Normal", values, 18, None, None, False)
    assert result.is_success, result.error
    assert SUPPORTS_KEY in result.value.profile
    parts = list(iter_model_mesh_parts(result.value))
    assert min(part.vertices[:, 2].min() for part in parts) == 0.
    assert support_source(result.value) is not result.value
