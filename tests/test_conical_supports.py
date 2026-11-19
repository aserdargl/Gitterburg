"""Physical contact, reversible edits and support export regressions."""

from dataclasses import asdict, replace

import numpy as np
import pytest
import trimesh
from scipy.spatial.distance import pdist

from services.conical_supports import (
    MAX_SUPPORT_SITES, SUPPORT_SECTIONS, SUPPORTS_KEY, SupportSettings, add_conical_supports, support_source,
    remove_conical_support, support_at_triangle,
)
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
    assert all(np.isclose(piece.bounds[1, 2], 5.0) for piece in pieces[1:])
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


@pytest.mark.parametrize("chunked", [False, True])
def test_remove_only_the_picked_support_and_keep_edits_at_same_settings(chunked):
    source = box()
    if chunked:
        chunks = DiskMeshChunks()
        chunks.append(MeshChunk(source.vertices, source.faces))
        source = replace(source, mesh_chunks=chunks)
    settings = SupportSettings()
    model = add_conical_supports(source, settings)
    parts = list(iter_model_mesh_parts(model))
    support_part = parts[-1]
    face_offset = 0 if chunked else len(source.faces)
    triangles = support_part.vertices[support_part.faces[face_offset::4 * SUPPORT_SECTIONS]]
    assert support_at_triangle(model, parts[0].vertices[parts[0].faces[0]]) is None
    assert [support_at_triangle(model, triangle) for triangle in triangles] == [0, 1, 2, 3]
    edited = remove_conical_support(model, 1)
    assert edited.profile["support_count"] == 3
    assert model.profile["support_count"] == 4
    assert support_source(edited) is source
    assert add_conical_supports(edited, settings) is edited
    assert [support_at_triangle(edited, triangle) for triangle in triangles] == [0, None, 1, 2]
    assert bool(edited.mesh_chunks) == chunked
    for _ in range(3):
        edited = remove_conical_support(edited, 0)
    assert edited.profile["support_count"] == 0
    assert add_conical_supports(edited, settings) is edited
    assert add_conical_supports(edited, None) is source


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


@pytest.mark.parametrize("chunked", [False, True])
@pytest.mark.parametrize("z_offset", [-20., 0., 100.])
def test_supports_only_touch_the_plane_and_skip_raised_parts(chunked, z_offset):
    lower = trimesh.creation.box(extents=(2., 4., 1.))
    raised = lower.copy()
    lower.apply_translation((-4., 0., z_offset))
    raised.apply_translation((4., 0., z_offset + 3.))
    lid = lower.copy()
    lid.apply_translation((0., 0., 6.))
    mesh = trimesh.util.concatenate((lid, raised, lower))
    source = replace(box(), vertices=mesh.vertices, faces=mesh.faces)
    if chunked:
        chunks = DiskMeshChunks()
        for part in (lid, raised, lower):
            chunks.append(MeshChunk(part.vertices, part.faces))
        source = replace(source, vertices=np.empty((0, 3)),
                         faces=np.empty((0, 3), int), mesh_chunks=chunks)
    settings = SupportSettings(spacing=2.5, base_diameter=1.)
    result = add_conical_supports(source, settings)
    assert result.profile["support_count"] == 1
    parts = list(iter_model_mesh_parts(result))
    supports = parts[-1].vertices if chunked else result.vertices[len(source.vertices):]
    assert supports[:, 2].min() == 0
    assert supports[:, 0].max() < 0
    np.testing.assert_allclose(
        supports[2 * SUPPORT_SECTIONS + 1::2 * SUPPORT_SECTIONS + 2, 2],
        [settings.height],
    )
    specimen = parts[:-1] if chunked else [MeshChunk(result.vertices[:len(source.vertices)], source.faces)]
    assert min(part.vertices[:, 2].min() for part in specimen) == settings.height


def test_legacy_penetration_setting_is_ignored_for_coplanar_contact():
    settings = dict(asdict(SupportSettings()), embed=0.2)
    source = box()
    result = add_conical_supports(source, settings)
    assert result.vertices[len(source.vertices):, 2].max() == SupportSettings().height
    assert "embed" not in result.profile[SUPPORTS_KEY]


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
    {"height": -1.}, {"spacing": float("nan")},
])
def test_invalid_settings_rejected(options):
    with pytest.raises(ValueError):
        add_conical_supports(box(), replace(SupportSettings(), **options))


def test_small_specimen_scales_preferred_support_dimensions():
    source = box()
    small = replace(source, vertices=source.vertices * .01)
    result = add_conical_supports(small, SupportSettings())
    applied = result.profile[SUPPORTS_KEY]
    assert 0 < applied["height"] < 5.
    assert 0 < applied["tip_diameter"] < applied["base_diameter"] < applied["spacing"] <= .051
    assert add_conical_supports(result, SupportSettings()) is result


def test_grid_miss_uses_a_contact_on_the_lowest_plane():
    lower = trimesh.creation.box(extents=(1., 2., 1.))
    raised = lower.copy()
    lower.apply_translation((-4., 0., 0.))
    raised.apply_translation((4., 0., 3.))
    mesh = trimesh.util.concatenate((lower, raised))
    source = replace(box(), vertices=mesh.vertices, faces=mesh.faces)
    result = add_conical_supports(source, SupportSettings())
    support = result.vertices[len(source.vertices):]
    assert result.profile["support_count"] == 1
    center_x = support[-1, 0]
    assert -4.5 < center_x < -3.5
    height = result.profile[SUPPORTS_KEY]["height"]
    assert support[:, 2].max() == height


@pytest.mark.parametrize("chunked", [False, True])
def test_requested_count_ignores_the_raised_patch(chunked):
    lower = trimesh.creation.box(extents=(1., 2., 1.))
    raised = lower.copy()
    lower.apply_translation((-4., 0., 0.))
    raised.apply_translation((4., 0., 3.))
    source = box()
    if chunked:
        chunks = DiskMeshChunks()
        for part in (raised, lower):
            chunks.append(MeshChunk(part.vertices, part.faces))
        source = replace(source, vertices=np.empty((0, 3)),
                         faces=np.empty((0, 3), int), mesh_chunks=chunks)
    else:
        mesh = trimesh.util.concatenate((lower, raised))
        source = replace(source, vertices=mesh.vertices, faces=mesh.faces)

    result = add_conical_supports(source, SupportSettings(count=24))
    assert result.profile["support_count"] == 24
    applied = result.profile[SUPPORTS_KEY]
    assert applied["tip_diameter"] <= applied["base_diameter"] < applied["spacing"]
    assert bool(result.mesh_chunks) == chunked
    supports = result.mesh_chunks[-1].vertices if chunked else result.vertices[len(source.vertices):]
    centers = supports[48::50, :2]
    assert len(centers) == 24
    assert np.all((-4.5 < centers[:, 0]) & (centers[:, 0] < -3.5))
    assert np.all(np.abs(centers[:, 1]) < 1.)
    np.testing.assert_allclose(supports[49::50, 2], applied["height"])
    assert pdist(centers).min() > applied["base_diameter"]


def test_requested_count_cannot_add_contacts_above_a_curved_specimens_lowest_point():
    mesh = trimesh.creation.icosphere()
    source = replace(box(), vertices=mesh.vertices, faces=mesh.faces)
    result = add_conical_supports(source, SupportSettings(count=6))
    assert result.profile["support_count"] == 1
    np.testing.assert_allclose(result.vertices[-1], [0., 0., 2.])


@pytest.mark.parametrize("count", [0, 16])
def test_connected_specimens_recess_between_two_contact_patches_remains_empty(count):
    profile = np.array([[-5., 0.], [-3., 0.], [3., 0.], [5., 0.],
                        [-5., 2.], [-3., 2.], [3., 2.], [5., 2.],
                        [-5., 4.], [5., 4.]])
    triangles = np.array([[0, 1, 4], [1, 5, 4], [2, 3, 6], [3, 7, 6],
                          [4, 5, 8], [5, 6, 8], [6, 7, 9], [6, 9, 8]])
    mesh = trimesh.creation.extrude_triangulation(profile, triangles, 4.)
    vertices = mesh.vertices[:, [0, 2, 1]].copy()
    vertices[:, 1] *= -1
    source = replace(box(), vertices=vertices, faces=mesh.faces)
    result = add_conical_supports(source, SupportSettings(count=count, spacing=2.))
    assert result.profile["support_count"] == (count or 4)
    supports = result.vertices[len(vertices):].reshape(-1, 2 * SUPPORT_SECTIONS + 2, 3)
    centers = supports[:, -1]
    assert centers[:, 0].min() < -3. < 3. < centers[:, 0].max()
    assert np.all(np.abs(centers[:, 0]) >= 3.)
    np.testing.assert_allclose(centers[:, 2], result.profile[SUPPORTS_KEY]["height"])


@pytest.mark.parametrize("count", [0, 12])
def test_normal_bcc_supports_its_four_bed_contacts(count):
    from services.model_generation_result import generate_model_result
    from tests.test_beam_preview_strategy import _values

    values = dict(_values("BCC"), conical_supports={"count": count})
    result = generate_model_result("Normal", values, None, None, None, False)
    assert result.is_success, result.error
    assert result.value.profile["support_count"] == 4


def test_tight_spacing_is_increased_to_fit_site_budget():
    result = add_conical_supports(box(), SupportSettings(spacing=.02, base_diameter=.01, tip_diameter=.005))
    assert 0 < result.profile["support_count"] <= MAX_SUPPORT_SITES
    assert result.profile[SUPPORTS_KEY]["spacing"] > .02


def test_cancel_remains_explicit():
    from services.model_service_fields import GenerationCancelledError

    with pytest.raises(GenerationCancelledError):
        add_conical_supports(box(), SupportSettings(), lambda: True)


@pytest.mark.parametrize("sandwich_enabled, streamed, retain_chunks, disk_backed", [
    (True, False, False, False), (False, False, False, False), (False, True, False, False),
    (False, True, True, False), (False, True, True, True),
])
def test_gyroid_supports_follow_material_on_the_nominal_base(
    sandwich_enabled, streamed, retain_chunks, disk_backed, monkeypatch, tmp_path,
):
    from scipy.interpolate import RegularGridInterpolator

    from services.conical_support_base_section import bottom_section
    from services.model_generation_result import generate_model_result

    if disk_backed:
        monkeypatch.setattr("services.model_service._slab_target_voxels", lambda _: 8_000)
    values = dict(tpms="Gyroid", lattice_family="tpms", cell=2., length=4., width=4.,
                  height=4., boundary="Cuboid", density=30., mesh=18,
                  sandwich_enabled=sandwich_enabled, sandwich_thickness=.5,
                  z_origin_mode="centered", streamed_generation_requested=streamed,
                  retain_mesh_chunks=retain_chunks, conical_supports={"count": 12})
    result = generate_model_result("Normal", values, 18, None, None, False)
    assert result.is_success, result.error
    model = result.value
    assert model.profile["support_count"] == 12
    applied = model.profile[SUPPORTS_KEY]
    assert 0 < applied["tip_diameter"] <= applied["base_diameter"] < applied["spacing"]
    source = support_source(model)
    assert source is not model
    if disk_backed:
        assert isinstance(model.mesh_chunks, DiskMeshChunks)
    if model.mesh_chunks:
        support_vertices = model.mesh_chunks[-1].vertices
    else:
        support_vertices = model.vertices[len(source.vertices):]
    sites = support_vertices[49::50]
    assert support_vertices[:, 2].min() == 0.
    if sandwich_enabled:
        np.testing.assert_allclose(sites[:, 2], applied["height"])
        return
    section, layers = bottom_section(source)
    assert section is not None
    lower, upper = np.asarray(source.grid_min), np.asarray(source.grid_max)
    axes = [np.linspace(lower[i], upper[i], section.shape[i]) for i in range(2)]
    material = RegularGridInterpolator(axes, section)
    assert np.all(material(np.clip(sites[:, :2], lower[:2], upper[:2])) < 0)
    original_bottom = min(part.vertices[:, 2].min() for part in iter_model_mesh_parts(source))
    nominal_top = lower[2] - original_bottom + applied["height"]
    assert sites[:, 2].max() <= nominal_top + .05 * (upper[2] - lower[2]) / (layers - 1) + 1e-6
    assert sites[:, 2].max() > applied["height"] + .002
    if not streamed or disk_backed:
        from services.mesh_exporter import export_model_mesh

        path = tmp_path / "gyroid_with_supports.stl"
        export_model_mesh(str(path), model, "STL")
        exported = trimesh.load(path, force="mesh")
        bases = [part for part in exported.split() if part.bounds[0, 2] == 0.]
        assert len(bases) == 12
        footprints = np.asarray([part.vertices[part.vertices[:, 2] == 0, :2].mean(axis=0) for part in bases])
        from scipy.spatial.distance import cdist

        np.testing.assert_allclose(cdist(footprints, sites[:, :2]).min(axis=1), 0., atol=1e-6)


def test_empty_nominal_section_does_not_place_supports_on_higher_surfaces():
    from services.conical_support_base_section import TPMS_BASE_SECTION_KEY

    source = replace(box(), profile={TPMS_BASE_SECTION_KEY: True},
                     solid_signed_field=np.ones((3, 3, 3)))
    result = add_conical_supports(source, SupportSettings(count=8))
    assert result.profile["support_count"] == 0
    assert result.vertices is source.vertices
    assert add_conical_supports(result, None) is source
