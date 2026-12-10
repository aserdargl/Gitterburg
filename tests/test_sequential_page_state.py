"""Sequential pages preserve the generation boundary and persisted values."""

import json
from pathlib import Path

import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication

from mode_catalog import FUSION_METHOD_DEFAULTS
from source_behavior_fixtures import behavior_window as _behavior_window  # noqa: F401
from ui_components.sequential_page_state import create_sequential_pages

FIXTURES = Path(__file__).parent / "fixtures" / "sequential_pages"
MODES = ("Hybrid", "Advanced", "Architecture Regions", "Core Layers", "Fusion", "Nested", *FUSION_METHOD_DEFAULTS)


@pytest.fixture(autouse=True)
def flush_deleted_controls():
    yield
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_lazy_pages_and_language(window):
    page = window.sequential_pages["Nested"]
    assert page.container is None
    assert page.count_input is None
    assert page.structures == page.merges == []
    assert window._capture_sequential_project_state("Nested")["region_count"] == 0
    for language in ("TR", "EN"):
        window.set_language(language)
        assert page.container is None
    window._ensure_mode_page("Fusion")
    built = window.sequential_pages["Fusion"]
    built.structures[0]["name"].setText("Custom name")
    for language in ("TR", "EN"):
        window.set_language(language)
        assert built.structures[0]["name"].text() == "Custom name"
        assert page.container is None


def test_independent_registry_containers():
    first, second = create_sequential_pages(), create_sequential_pages()
    assert len({id(page) for page in first.values()}) == len(MODES)
    first["Hybrid"].structures.append({"name": "example"})
    first["Hybrid"].merges.append({"method": "example"})
    assert second["Hybrid"].structures == second["Hybrid"].merges == []
    assert first["Fusion"].structures == first["Fusion"].merges == []


def test_saved_project_restores_lazy_modes(window):
    saved = json.loads((FIXTURES / "project.json").read_text(encoding="utf-8"))
    for mode in ("Nested", "Core Layers"):
        assert window.sequential_pages[mode].container is None
    saved["inputs"]["Nested_mesh"] = "0.5"
    saved["inputs"]["Core Layers_lx"] = "17"
    assert window.apply_project_state(saved) == []
    for mode in ("Nested", "Core Layers"):
        assert window.sequential_pages[mode].container is not None
        _assert_restored_widgets(window, mode)
    assert float(window.inputs["Nested_mesh"].text()) == 0.5
    assert float(window.inputs["Core Layers_lx"].text()) == 17
    window.apply_project_state(json.loads((FIXTURES / "project.json").read_text(encoding="utf-8")))


def test_generation_golden(window, monkeypatch):
    monkeypatch.setattr("services.generation_request_builder.streamed_generation_enabled", lambda: True)
    actual = {}
    window.architecture_regions_sources = {window.current_main_tab: {
        "length": 8.0, "width": 6.0, "height": 4.0, "boundary": "Cuboid",
        "cell": 2.0, "density": 30.0, "tpms": "BCC", "mesh": 0.5,
        "lattice_family": "lattice",
    }}
    window.architecture_regions_active = {window.current_main_tab: True}
    for mode in MODES:
        window._ensure_mode_page(mode)
        if mode not in window.page_index_by_mode:
            window.page_builder.create_mode_page(mode).setParent(window)
        window.page_builder._rebuild_sequential_regions(mode, 2)
        page = window.sequential_pages[mode]
        structures = page.structures
        for index, region in enumerate(structures):
            region["name"].setText(f"Sample {index + 1}")
            region["density"].setText(str(35 + index * 10))
            if region.get("cell") is not None:
                region["cell"].setText(str(3 + index))
        request = window._prepare_generation_request(mode, True)
        actual[mode] = {key: getattr(request, key) for key in (
            "mode", "values", "preview", "mesh_override", "point_budget",
            "performance_profile", "cache_key",
        )}
    actual = json.loads(json.dumps(actual))
    assert actual == json.loads((FIXTURES / "generation.json").read_text(encoding="utf-8"))


def test_rebuild_preserves_values_and_mode_isolation(window):
    hybrid, fusion = (window.sequential_pages[mode] for mode in ("Hybrid", "Fusion"))
    other = window.page_builder._capture_sequential_state("Fusion")
    previous = hybrid.structures[0]
    previous["name"].setText("Independent")
    previous["density"].setText("42")
    window.page_builder._rebuild_sequential_regions("Hybrid", 3)
    assert window.sequential_pages["Hybrid"] is hybrid
    assert len(hybrid.structures) == 3
    assert hybrid.structures[0] is not previous
    assert hybrid.structures[0]["name"].text() == "Independent"
    assert hybrid.structures[0]["density"].text() == "42.0"
    assert fusion.container is not hybrid.container
    assert fusion.layout is not hybrid.layout
    assert window.page_builder._capture_sequential_state("Fusion") == other


@pytest.mark.parametrize("mode", ("Hybrid", "Fusion", "Nested", "Core Layers"))
def test_old_project_fixture_restores_widgets(window, mode):
    saved = json.loads((FIXTURES / "project.json").read_text(encoding="utf-8"))
    if mode == "Hybrid":
        window._restore_hybrid_state(saved)
    else:
        window._restore_fusion_state(mode, saved["fusion_sequential_states"][mode])
    _assert_restored_widgets(window, mode)


@pytest.mark.parametrize("mode", ("Hybrid", "Advanced", "Architecture Regions", "Core Layers", "Fusion", "Nested"))
def test_old_left_panel_fixture_and_round_trip(window, mode):
    saved = json.loads((FIXTURES / "left_panel.json").read_text(encoding="utf-8"))
    window._apply_left_panel_state(saved)
    window._apply_pending_left_panel_sequential_state(mode)
    _assert_restored_widgets(window, mode)
    before = window.page_builder._capture_sequential_state(mode)
    saved_again = json.loads(json.dumps(window._collect_left_panel_state()))
    window.sequential_pages[mode].structures[0]["name"].setText("Changed")
    window._apply_left_panel_state(saved_again)
    window._apply_pending_left_panel_sequential_state(mode)
    assert window.page_builder._capture_sequential_state(mode) == before


def test_project_round_trip(window):
    saved = json.loads(json.dumps(window.collect_project_state()))
    before = {mode: window._capture_sequential_project_state(mode) for mode in ("Hybrid", "Fusion", "Nested")}
    for mode in before:
        window.sequential_pages[mode].structures[0]["name"].setText("Changed")
    window.apply_project_state(saved)
    for mode, expected in before.items():
        assert window._capture_sequential_project_state(mode) == expected
    QApplication.processEvents()


def test_page_reconstruction_replaces_widget_references(window):
    state = window.sequential_pages["Hybrid"]
    previous = state.container, state.layout, state.structures, state.merges
    page = window.page_builder.create_mode_page("Hybrid")
    page.setParent(window)
    assert window.sequential_pages["Hybrid"] is state
    assert all(current is not old for current, old in zip(
        (state.container, state.layout, state.structures, state.merges), previous,
    ))
    assert state.count_input is not None
    assert state.apply_button is not None


def _assert_restored_widgets(window, mode):
    page = window.sequential_pages[mode]
    assert len(page.structures) == 2
    assert float(page.count_input.text()) == 2
    assert [region["name"].text() for region in page.structures] == ["Sample 1", "Sample 2"]
    assert [float(region["density"].text()) for region in page.structures] == [35, 45]
