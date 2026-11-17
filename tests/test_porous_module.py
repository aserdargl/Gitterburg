"""Integration contracts for the Porous feature extraction."""

from types import SimpleNamespace
from unittest.mock import Mock
import subprocess
import sys

import pytest

from modules.porous.catalog import ADVANCED_POROUS_MODES, MAIN_TAB, MODES, STANDARD_MODES
from source_behavior_fixtures import behavior_window, select_mode  # noqa: F401


def test_catalog_preserves_navigation_and_compatibility():
    from mode_catalog import MAIN_TABS, SUB_TABS
    from services.advanced_porous_mode_constants import ADVANCED_POROUS_MODES as legacy
    from ui_components.porous_pages import PorousPageMixin as legacy_pages
    from modules.porous.pages import PorousPageMixin

    assert MAIN_TABS[2] == MAIN_TAB == ("porous", "Porous")
    assert SUB_TABS["porous"] == list(MODES) == [
        "Stochastic Foam", "Gaussian Random Field", "Reaction-Diffusion",
        "Voronoi Cell", "Advanced Voronoi", "Wang Tile",
        "Stochastic Reconstruction", "Spinodal / Cahn-Hilliard",
    ]
    assert legacy is ADVANCED_POROUS_MODES
    assert legacy_pages is PorousPageMixin


def test_catalog_import_keeps_ui_and_engines_lazy():
    result = subprocess.run([sys.executable, "-c", (
        "import sys; import modules.porous; import mode_catalog; "
        "assert not any(name in sys.modules for name in "
        "('PySide6', 'numpy', 'scipy', 'services.advanced_porous_generators'))"
    )], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("mode", MODES)
def test_porous_routes_win_before_placeholder_fallback(mode):
    from ui_components.mode_page_registry import DEFAULT_MODE_PAGE_REGISTRY

    owner = SimpleNamespace(
        app=SimpleNamespace(placeholder_modes={mode}),
        _is_fusion_mode=lambda _: False,
        _create_porous_page=Mock(return_value="standard"),
        _create_advanced_porous_page=Mock(return_value="advanced"),
        _create_placeholder_page=Mock(),
    )
    result = DEFAULT_MODE_PAGE_REGISTRY.resolve(owner, mode)
    assert result.matched
    assert result.page == ("standard" if mode in STANDARD_MODES else "advanced")
    owner._create_placeholder_page.assert_not_called()


@pytest.mark.parametrize("mode", MODES)
def test_real_porous_pages_collect_original_generation_payload(window, mode):
    from services.advanced_porous_registry import get_advanced_porous_generator

    select_mode(window, "porous", mode)
    window.inputs[f"{mode}_dens"].setText("37")
    window.inputs[f"{mode}_lx"].setText("7")
    values = window._collect_mode_values(mode)
    assert values["lattice_family"] == "porous"
    assert values["tpms"] == mode
    assert values["density"] == 37
    assert values["length"] == 7
    assert mode in window.page_meta
    if mode in ADVANCED_POROUS_MODES:
        for parameter in get_advanced_porous_generator(mode).parameter_definitions():
            widget = window.inputs[f"{mode}_{parameter.key}"]
            expected = (widget.currentData() if widget.currentData() is not None else widget.currentText()) if parameter.choices else window.get_val(f"{mode}_{parameter.key}")
            assert values[parameter.key] == expected
            assert values[f"advanced_param_{parameter.key}"] == expected
    else:
        assert values["cell"] == 1.2
        assert values["random_seed"] == 42
        if mode == "Stochastic Foam":
            assert values["foam_sigma"] == 1.6
        elif mode == "Voronoi Cell":
            assert values["seed_count"] == 24
        else:
            assert values["seed_count"] == 32
            assert values["weighted_voronoi"] is True
            assert values["centroidal_voronoi"] is True


def test_advanced_generation_preserves_validation_progress_and_cancellation(monkeypatch):
    from modules.porous import generation

    calls = []
    values = {"density": 37}
    cancel = object()
    model = object()
    generator = SimpleNamespace(generate=Mock(return_value=model))
    monkeypatch.setattr(generation, "get_advanced_porous_generator", lambda mode: generator)
    command = SimpleNamespace(mode=ADVANCED_POROUS_MODES[0], values=values, cancel_check=cancel)
    validate = Mock(side_effect=lambda mode, values: calls.append("validated"))
    progress = calls.append
    assert generation.generate_advanced_porous(command, validate, progress) is model
    validate.assert_called_once_with(command.mode, values)
    generator.generate.assert_called_once_with(values, cancel, progress)
    assert calls == ["input validation", "validated", "advanced porous generator"]
    validate.side_effect = ValueError("invalid")
    generator.generate.reset_mock()
    with pytest.raises(ValueError, match="invalid"):
        generation.generate_advanced_porous(command, validate, progress)
    generator.generate.assert_not_called()


def test_advanced_generation_propagates_cancellation(monkeypatch):
    from modules.porous import generation
    from services.model_service_fields import GenerationCancelledError

    generator = SimpleNamespace(generate=Mock(side_effect=GenerationCancelledError("cancelled")))
    monkeypatch.setattr(generation, "get_advanced_porous_generator", lambda mode: generator)
    command = SimpleNamespace(mode=ADVANCED_POROUS_MODES[0], values={}, cancel_check=lambda: True)
    with pytest.raises(GenerationCancelledError):
        generation.generate_advanced_porous(command, Mock(), Mock())
