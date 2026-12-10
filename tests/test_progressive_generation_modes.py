"""Global-field generators contour real blocks without changing their fields."""

import numpy as np
import pytest

from core.analysis import extract_solid_mesh
from core.surface_extraction_context import active_surface_extractor, use_surface_extractor
from services.progressive_generation import ProgressiveSurfaceExtractor, progressive_generation
from services.model_service import generate_model
from services.model_service_fields import GenerationCancelledError


def test_xyz_blocks_stitch_to_closed_surface_and_report_before_completion():
    axis = np.linspace(-2, 2, 21)
    grids = np.meshgrid(axis, axis, axis, indexing="ij")
    signed = sum(grid ** 2 for grid in grids) - 1.7
    reports = []
    extractor = ProgressiveSurfaceExtractor(reports.append, None, 200)
    vertices, faces = extractor(signed, *grids)
    assert len(reports) > 1
    assert [p.generation_index for p in reports] == list(range(1, len(reports) + 1))
    assert all(p.generation_total == len(reports) for p in reports)
    edges = np.sort(np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]), axis=1)
    assert np.all(np.unique(edges, axis=0, return_counts=True)[1] == 2)
    assert len(vertices) > 0


def test_cancel_between_blocks_restores_extractor():
    grids = np.meshgrid(*(np.linspace(-1, 1, 12),) * 3, indexing="ij")
    reports = []
    with pytest.raises(GenerationCancelledError):
        with use_surface_extractor(ProgressiveSurfaceExtractor(reports.append, lambda: len(reports) == 1, 100)):
            extract_solid_mesh(sum(grid ** 2 for grid in grids) - .5, *grids)
    assert len(reports) == 1
    assert active_surface_extractor() is None


@pytest.mark.parametrize("preview", [False, True])
def test_reporter_and_preview_flags_do_not_enable_chunked_mode(monkeypatch, preview):
    from services.preview_generation_policy import with_memory_optimized_preview

    monkeypatch.setattr("services.streamed_generation_settings._enabled", False)
    values = with_memory_optimized_preview(BASE) if preview else BASE
    with progressive_generation(values, lambda progress: None):
        assert active_surface_extractor() is None


BASE = dict(length=4., width=4., height=4., mesh=.4, boundary="Cuboid", radius=0.,
            cell=2., density=30., tpms="Gyroid", lattice_family="tpms")


@pytest.mark.parametrize("mode,extra", [
    ("Voronoi Cell", {"seed_count": 12, "compute_backend": "cpu"}),
    ("Stochastic Foam", {"foam_sigma": 1.2}),
    ("Gaussian Random Field", {"grid_size": 14}),
])
def test_native_porous_tiles_match_fallback_fields_and_vertices(monkeypatch, mode, extra):
    from core import acceleration_settings
    from core.rust_backend import RustGridBackend

    native = pytest.importorskip("gitterburg_accel")
    if not hasattr(native, "finish_binary_porous_tile"):
        pytest.skip("Rust extension lacks the Porous tile kernels")
    monkeypatch.setattr(acceleration_settings, "_settings", acceleration_settings.AccelerationSettings(rust_enabled=True))
    kernel = RustGridBackend._call_merge_kernel
    calls = []

    def measure(self, name, *arguments):
        result = kernel(self, name, *arguments)
        if result is not None:
            calls.append(name)
        return result

    def tile_generator(self, *, binary=False):
        name = "finish_binary_porous_tile" if binary else "finish_porous_tile"

        def finish(*arguments):
            result = getattr(native, name)(*arguments)
            calls.append(name)
            return result

        return finish

    values = dict(BASE, **extra, random_seed=42, streamed_generation_requested=True)

    def generate(generator):
        monkeypatch.setattr(RustGridBackend, "porous_tile_generator", generator)
        with use_surface_extractor(ProgressiveSurfaceExtractor(None, None, 400)):
            return generate_model(mode, dict(values))

    def close(model):
        for name in ("mesh_chunks", "solid_field_store", "raw_field_store", "threshold_field_store"):
            resource = getattr(model, name, None)
            if hasattr(resource, "close"):
                resource.close()

    expected = generate(lambda self, **kwargs: None)
    actual = None
    try:
        monkeypatch.setattr(RustGridBackend, "_call_merge_kernel", measure)
        actual = generate(tile_generator)
        blocks = actual.profile["generation_blocks"]
        assert blocks > 1
        if mode == "Gaussian Random Field":
            assert calls.count("finish_binary_porous_tile") == blocks
            assert "porous_threshold_binary" in calls
        else:
            assert calls.count("finish_porous_tile") == blocks
        if mode == "Voronoi Cell":
            assert calls.count("porous_voronoi_gap") >= blocks
        assert actual.profile["mesh_volume"] == expected.profile["mesh_volume"]
        assert actual.profile["mesh_topology"] == expected.profile["mesh_topology"]
        np.testing.assert_array_equal(actual.solid_signed_field, expected.solid_signed_field)
        np.testing.assert_array_equal(actual.field_view_field, expected.field_view_field)
        for first, second in zip(expected.mesh_chunks, actual.mesh_chunks, strict=True):
            np.testing.assert_array_equal(first.vertices.view(np.uint64), second.vertices.view(np.uint64))
            np.testing.assert_array_equal(first.faces, second.faces)
    finally:
        close(expected)
        if actual is not None:
            close(actual)


@pytest.mark.parametrize("mode,extra", [
    ("Anisotropic", dict(cell_x=1.5, cell_y=2., cell_z=2.5)),
    ("Graded", dict(gr_xs=1., gr_ys=1., gr_zs=1., gr_xe=2., gr_ye=2., gr_ze=2.)),
    ("Shift", dict(shift_angle=15., shift_axis="Z")),
    ("Hierarchic", dict(primary_cell=2., secondary_cell=.8, tpms_secondary="Diamond", secondary_family="tpms", blend_ratio=.3)),
    ("Custom Field", dict(custom_equation="sin(X)*cos(Y)+sin(Y)*cos(Z)+sin(Z)*cos(X)")),
    ("Equation", dict(custom_equation="X**2+Y**2+Z**2-12", equation_type="Implicit")),
    ("Weierstrass Parametric", dict(parameter_min=-1.5, parameter_max=1.5, parameter_samples=12, surface_thickness=.3)),
    ("Weierstrass Implicit", dict(custom_equation="X**2+Y**2-Z**2", surface_thickness=.3)),
    ("Gradient", dict(gradient_mode="cell_pitch", cp_density=30., grad_x=True, grad_y=False, grad_z=False,
                      x_start=2., x_end=4., y_start=2., y_end=2., z_start=2., z_end=2.)),
    ("Voronoi Cell", dict(seed_count=12, random_seed=42)),
    ("Advanced Voronoi", dict(seed_count=12, random_seed=42, centroidal_iterations=1)),
    ("Stochastic Foam", dict(foam_sigma=1.2, random_seed=42)),
    ("Waffle Slabs", dict(plate_thickness=.6, rib_width=.6, rib_depth=1., spacing_x=2., spacing_y=2.)),
    ("Folded Plate Structures", dict(plate_thickness=.6, fold_count=2, fold_amplitude=.7)),
    ("Shell Structures", dict(plate_thickness=.6, shell_type="Dome", shell_rise=1.)),
])
def test_specialized_model_emits_blocks_and_matches_unsplit(mode, extra):
    values = {**BASE, **extra}
    disabled_reports = []
    full = generate_model(mode, dict(values), mesh_chunk_reporter=disabled_reports.append)
    assert not disabled_reports
    assert not full.mesh_chunks
    reports = []
    # Exercise small real blocks independently of machine performance settings.
    with use_surface_extractor(ProgressiveSurfaceExtractor(reports.append, None, 200)):
        chunked = generate_model(mode, dict(values), mesh_chunk_reporter=reports.append)
    from services.model_mesh_parts import materialize_model_mesh

    materialize_model_mesh(chunked)
    assert len(reports) > 1
    assert len(chunked.faces) > 0 or chunked.mesh_chunks
    assert chunked.stats.solid_volume == pytest.approx(full.stats.solid_volume)
    assert chunked.stats.surface_area == pytest.approx(full.stats.surface_area, rel=.02)
    from services.model_mesh_parts import iter_model_mesh_parts

    parts = [part for part in iter_model_mesh_parts(chunked) if len(part.vertices)]
    np.testing.assert_allclose(np.min([part.vertices.min(axis=0) for part in parts],axis=0), full.vertices.min(axis=0), atol=1e-5)
    np.testing.assert_allclose(np.max([part.vertices.max(axis=0) for part in parts],axis=0), full.vertices.max(axis=0), atol=1e-5)


@pytest.mark.parametrize("mode", ["Gaussian Random Field", "Reaction-Diffusion", "Wang Tile",
                                  "Stochastic Reconstruction", "Spinodal / Cahn-Hilliard"])
def test_global_porous_fields_preserve_seed_and_geometry(mode, monkeypatch):
    from services.advanced_porous_registry import get_advanced_porous_generator

    generator = get_advanced_porous_generator(mode)
    values = {**BASE, **{parameter.key: parameter.default for parameter in generator.parameter_definitions()},
              "grid_size": 12, "iteration_count": 3, "_preview": True}
    full = generate_model(mode, dict(values))
    reports = []
    monkeypatch.setattr("services.performance_runtime.current_generation_target_voxels", lambda: 200)
    with progressive_generation(values, reports.append, enabled=True):
        chunked = generate_model(mode, dict(values))
    assert len(reports) > 1
    assert chunked.profile["generation_blocks"] == len(reports)
    np.testing.assert_array_equal(chunked.solid_signed_field, full.solid_signed_field)
    assert chunked.stats.surface_area == pytest.approx(full.stats.surface_area, rel=.02)


def test_multiple_reports_translated_samples_and_materializes_child_chunks(monkeypatch):
    from services.multiple_design_constants import MULTIPLE_SAMPLE_VALUES_KEY, MULTIPLE_SAMPLE_FAMILY_KEY, MULTIPLE_SAMPLE_STRUCTURE_KEY
    from services.streamed_generation_settings import set_streamed_generation_enabled

    samples = [{**BASE, MULTIPLE_SAMPLE_FAMILY_KEY: "tpms", MULTIPLE_SAMPLE_STRUCTURE_KEY: structure}
               for structure in ("Gyroid", "Diamond")]
    values = {MULTIPLE_SAMPLE_VALUES_KEY: samples}
    reports = []
    set_streamed_generation_enabled(True)
    try:
        model = generate_model("Multiple", values, mesh_chunk_reporter=reports.append)
    finally:
        set_streamed_generation_enabled(False)
    assert len(reports) == len(samples)
    assert all(len(part.chunk.faces) for part in reports)
    assert reports[1].chunk.vertices[:, 0].min() > reports[0].chunk.vertices[:, 0].min()
    np.testing.assert_allclose(np.concatenate([part.chunk.vertices for part in reports]), model.vertices)
