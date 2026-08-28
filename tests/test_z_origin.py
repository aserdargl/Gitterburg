from __future__ import annotations

import numpy as np

from core.analysis import MeshStats
from services.beam_preview_geometry import BeamPreviewGeometry
from services.mesh_chunk import MeshChunk
from services.model_entities import GeneratedModel
from services.model_generation_result import generate_model_result
from services.z_origin import apply_model_z_origin, normalized_z_origin
from services.z_origin_constants import (
    Z_ORIGIN_CENTERED,
    Z_ORIGIN_CENTERED_LABEL,
    Z_ORIGIN_MODE_KEY,
    Z_ORIGIN_POSITIVE,
)
from ui_components.main_window_mode_value_mixin import MainWindowModeValueMixin


def test_missing_mode_preserves_legacy_positive_z_model() -> None:
    model = _model()

    result = apply_model_z_origin(model, {"height": 10.0})

    assert result is model
    assert normalized_z_origin(None) == Z_ORIGIN_POSITIVE


def test_centered_mode_moves_all_geometry_to_half_height_bounds() -> None:
    model = _model()

    result = apply_model_z_origin(
        model, {"height": 10.0, Z_ORIGIN_MODE_KEY: Z_ORIGIN_CENTERED_LABEL},
    )

    np.testing.assert_allclose(result.vertices[:, 2], [-5.0, 5.0])
    np.testing.assert_allclose(result.mesh_chunks[0].vertices[:, 2], [-5.0, 5.0])
    np.testing.assert_allclose(result.wall_layer_parts["wall"]["vertices"][:, 2], [-5.0, 5.0])
    assert result.grid_min == (0.0, 0.0, -5.0)
    assert result.grid_max == (2.0, 2.0, 5.0)
    assert normalized_z_origin(Z_ORIGIN_CENTERED_LABEL) == Z_ORIGIN_CENTERED


def test_centered_mode_moves_direct_beam_geometry_once() -> None:
    model = _model()

    first = apply_model_z_origin(model, {"height": 10.0, Z_ORIGIN_MODE_KEY: Z_ORIGIN_CENTERED})
    second = apply_model_z_origin(first, {"height": 10.0, Z_ORIGIN_MODE_KEY: Z_ORIGIN_CENTERED})

    assert first is second
    np.testing.assert_allclose(first.beam_preview_geometry.nodes[:, 2], [-5.0, 5.0])
    assert first.beam_preview_geometry.bounds == (0.0, 2.0, 0.0, 2.0, -5.0, 5.0)


def test_generation_keeps_old_path_and_centers_only_when_selected() -> None:
    values = _generation_values()

    positive = generate_model_result("Normal", values, None, None, None, False).value
    centered = generate_model_result(
        "Normal", {**values, Z_ORIGIN_MODE_KEY: Z_ORIGIN_CENTERED},
        None, None, None, False,
    ).value

    assert positive.grid_min[2] == 0.0
    assert positive.grid_max[2] == 4.0
    assert centered.grid_min[2] == -2.0
    assert centered.grid_max[2] == 2.0
    np.testing.assert_array_equal(centered.faces, positive.faces)
    np.testing.assert_allclose(centered.vertices[:, 2], positive.vertices[:, 2] - 2.0)


def test_mode_value_collection_uses_shared_selector_and_positive_fallback() -> None:
    collector = MainWindowModeValueMixin()
    collector.inputs = {"Normal_z_origin": _TextControl(Z_ORIGIN_CENTERED_LABEL)}

    centered = collector._with_z_origin("Normal", {})
    collector.inputs = {}
    positive = collector._with_z_origin("Normal", {})

    assert centered[Z_ORIGIN_MODE_KEY] == Z_ORIGIN_CENTERED
    assert positive[Z_ORIGIN_MODE_KEY] == Z_ORIGIN_POSITIVE


def _model() -> GeneratedModel:
    vertices = np.asarray([[0.0, 0.0, 0.0], [2.0, 2.0, 10.0]], dtype=np.float32)
    faces = np.asarray([[0, 1, 1]], dtype=np.int32)
    geometry = BeamPreviewGeometry(vertices.copy(), vertices.copy(), np.ones(2), vertices.copy(), 0.1, (0.0, 2.0, 0.0, 2.0, 0.0, 10.0))
    return GeneratedModel(
        vertices, faces, MeshStats(0.2, 0.8, 8.0, 4.0), 0.1, None,
        "Density", "Test", "Model", {}, (0.0, 0.0, 0.0),
        (2.0, 2.0, 10.0), (2, 2, 2),
        wall_layer_parts={"wall": {"vertices": vertices.copy(), "faces": faces}},
        mesh_chunks=(MeshChunk(vertices.copy(), faces),),
        beam_preview_geometry=geometry,
    )


def _generation_values() -> dict[str, float | str]:
    return {
        "length": 4.0, "width": 4.0, "height": 4.0, "mesh": 0.5,
        "boundary": "Cuboid", "radius": 0.0, "cell": 2.0,
        "density": 30.0, "tpms": "Gyroid", "lattice_family": "tpms",
    }


class _TextControl:
    def __init__(self, text: str) -> None:
        self._text = text

    def currentText(self) -> str:
        return self._text
