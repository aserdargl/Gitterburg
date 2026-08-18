from __future__ import annotations

from unittest.mock import patch

import pytest

from services.model_generation_result import generate_model_result
from services.generation_request_constants import GENERATION_DIRECT_GEOMETRY_VALUE_KEY
from services.preview_strategy import PreviewStrategy, resolve_preview_strategy
from ui_components.main_window_generation_mixin import MainWindowGenerationMixin


@pytest.mark.parametrize("structure", ("BCC", "FCC", "Octet Truss", "Cubic"))
def test_classic_strut_lattices_select_beam_instances(structure: str) -> None:
    """Complete cuboid strut lattices must bypass the mesh Preview route."""
    assert resolve_preview_strategy("Normal", _values(structure)) is PreviewStrategy.BEAM_INSTANCES


@pytest.mark.parametrize(
    ("key", "value"),
    (
        ("twist_enabled", True),
        ("sandwich_enabled", True),
        ("boundary_layers_enabled", True),
        ("wall_layers_enabled", True),
        ("lattice_variant", "Sheet"),
        ("boundary", "Cylindrical"),
    ),
)
def test_complex_requests_keep_mesh_fallback(key: str, value: object) -> None:
    """Unsupported geometry modifiers must retain the existing mesh Preview."""
    values = {**_values("BCC"), key: value}
    assert resolve_preview_strategy("Normal", values) is PreviewStrategy.MESH


def test_partial_cells_keep_mesh_fallback() -> None:
    """Cut unit cells must not be represented by an uncut beam graph."""
    values = {**_values("BCC"), "length": 6.5}
    assert resolve_preview_strategy("Normal", values) is PreviewStrategy.MESH


def test_direct_preview_never_restores_mesh_generation() -> None:
    """Eligible Preview must succeed even when the old mesh generator is unavailable."""
    with patch("services.model_generation_result.generate_model", side_effect=AssertionError("old path restored")) as generate:
        result = generate_model_result("Normal", _values("BCC"), None, None, None, True)
    assert result.is_success
    assert len(result.value.faces) == 0
    assert result.value.beam_preview_geometry is not None
    assert result.value.beam_lattice_geometry is None
    generate.assert_not_called()


def test_twist_restores_the_mesh_fallback() -> None:
    """Twisted Preview must still call the established mesh generator."""
    values = {**_values("BCC"), "twist_enabled": True}
    with patch("services.model_generation_result.generate_model", side_effect=AssertionError("mesh fallback")) as generate:
        result = generate_model_result("Normal", values, None, None, None, True)
    assert not result.is_success
    assert "mesh fallback" in str(result.error)
    generate.assert_called_once()


def test_generate_keeps_the_exact_mesh_path() -> None:
    """A full Generate request must never return the lightweight Preview model."""
    with patch("services.model_generation_result.generate_model", side_effect=AssertionError("exact product path")) as generate:
        result = generate_model_result("Normal", _values("BCC"), None, None, None, False)
    assert not result.is_success
    assert "exact product path" in str(result.error)
    generate.assert_called_once()


def test_direct_production_builds_beam_graph_without_preview_or_mesh() -> None:
    """P production must create the primary beam graph on a non-preview request."""
    values = {**_values("BCC"), GENERATION_DIRECT_GEOMETRY_VALUE_KEY: True}
    with patch("services.model_generation_result.generate_model", side_effect=AssertionError("mesh path restored")) as generate:
        result = generate_model_result("Normal", values, None, None, None, False)
    assert result.is_success
    assert result.value.beam_lattice_geometry is not None
    assert result.value.beam_preview_geometry is None
    assert "Direct mesh-free beam lattice" in result.value.description
    assert len(result.value.faces) == 0
    generate.assert_not_called()


def test_unsupported_direct_production_does_not_fall_back_to_coarse_mesh() -> None:
    """P production must reject unsupported geometry instead of making a visual fallback."""
    values = {
        **_values("BCC"),
        "twist_enabled": True,
        GENERATION_DIRECT_GEOMETRY_VALUE_KEY: True,
    }
    with patch("services.model_generation_result.generate_model") as generate:
        result = generate_model_result("Normal", values, None, None, None, False)
    assert not result.is_success
    assert "Direct parametric production is not supported" in str(result.error)
    generate.assert_not_called()


def test_direct_production_always_resets_camera_for_its_bounds() -> None:
    """A direct model must stay visible after replacing a differently scaled mesh."""
    host = object.__new__(MainWindowGenerationMixin)
    host.current_model_is_direct_geometry = True
    host._live_preview_reset_pending = set()
    assert host._reset_camera_for_current_render("Normal", False, True)


def _values(structure: str) -> dict[str, object]:
    return {
        "length": 6.0, "width": 6.0, "height": 6.0, "mesh": 0.25,
        "boundary": "Cuboid", "radius": 0.0, "cell": 2.0,
        "density": 30.0, "tpms": structure,
        "lattice_family": "lattice", "lattice_variant": "Strut",
    }
