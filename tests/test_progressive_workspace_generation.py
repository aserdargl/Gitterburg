"""Generate real workspace defaults through the shared chunked toggle."""

import numpy as np
import pytest

from source_behavior_fixtures import behavior_window as window  # noqa: F401
from services.model_service import generate_model
from services.streamed_generation_settings import set_streamed_generation_enabled


@pytest.mark.parametrize("chunked", [False, True])
def test_model_workspaces_generate_with_chunked_toggle(window, monkeypatch, chunked):
    from mode_catalog import NON_GENERATIVE_MODES
    from services.advanced_assembly_constants import generation_mode

    monkeypatch.setattr(window, "schedule_live_preview", lambda *args, **kwargs: None)
    monkeypatch.setattr("services.performance_runtime.current_generation_target_voxels", lambda: 2_000)
    checked = []
    try:
        for family, modes in window.sub_tabs_by_main.items():
            if family in {"regions", "texture", "printing", "topology", "multiple"}:
                continue
            window.switch_main_tab(family)
            for mode in modes:
                if mode in NON_GENERATIVE_MODES:
                    continue
                window.switch_sub_tab(mode)
                if mode == "Architecture Regions":
                    window.architecture_regions_sources = getattr(window, "architecture_regions_sources", {})
                    window.architecture_regions_active = getattr(window, "architecture_regions_active", {})
                    window.architecture_regions_sources[family] = dict(length=4., width=4., height=4.,
                        mesh=.4, boundary="Cuboid", radius=0., cell=2., density=30.,
                        tpms="Gyroid" if family == "tpms" else "BCC", lattice_family=family)
                    window.architecture_regions_active[family] = True
                values = window._collect_mode_values(mode)
                values.update(length=4., width=4., height=4., mesh=.4, grid_size=12,
                              iteration_count=3, parameter_samples=12, _preview=True)
                if mode.startswith("Weierstrass"):
                    values["surface_thickness"] = .4
                if mode == "Custom Field":
                    values["custom_equation"] = "sin(X)*cos(Y)+sin(Y)*cos(Z)+sin(Z)*cos(X)"
                reports = []
                compare = chunked and (family == "fusion" or mode in {"Hybrid", "Core Layers", "Architecture Regions"})
                set_streamed_generation_enabled(False)
                baseline = generate_model(generation_mode(mode, values), dict(values)) if compare else None
                set_streamed_generation_enabled(chunked)
                model = generate_model(generation_mode(mode, values), values,
                                       is_preview=not compare, mesh_chunk_reporter=reports.append)
                if chunked:
                    assert reports, (family, mode, "no blocks")
                else:
                    assert not reports, (family, mode, "unexpected blocks")
                    assert not getattr(model, "mesh_chunks", ()), (family, mode, "unexpected disk mesh")
                assert len(model.faces) or getattr(model, "mesh_chunks", ()), (family, mode, "empty model")
                assert all(np.isfinite(p.chunk.vertices).all() for p in reports if hasattr(p, "chunk")), (family, mode)
                if baseline is not None:
                    assert model.stats.solid_volume == pytest.approx(baseline.stats.solid_volume), (family, mode)
                    assert model.stats.surface_area == pytest.approx(baseline.stats.surface_area, rel=.02), (family, mode)
                checked.append((family, mode))
    finally:
        set_streamed_generation_enabled(False)
    expected = {(family, mode) for family, modes in window.sub_tabs_by_main.items()
                if family not in {"regions", "texture", "printing", "topology", "multiple"}
                for mode in modes if mode not in NON_GENERATIVE_MODES}
    assert set(checked) == expected
