from __future__ import annotations

import unittest

import numpy as np
import pytest

from constants import TPMS_ITEMS
from services.model_mesh_parts import iter_model_mesh_parts
from services.model_service import generate_model
from services.model_service_constants import STREAMED_GENERATION_REQUESTED_KEY
from services.merge_methods import MergeFieldState
from services.model_service_fields import _sequential_signed_field
from services.tpms_morphology import (
    TPMS_MORPHOLOGY_KEY,
    TPMS_PHASE_A,
    TPMS_PHASE_B,
    TPMS_SHEET,
    TPMS_SOLID,
    TPMS_SOLID_PHASE_KEY,
    TPMS_SURFACE,
    morphology_density_threshold,
    morphology_signed_field,
)
from services.streamed_generation_settings import set_streamed_generation_enabled


class TpmsMorphologyTest(unittest.TestCase):
    """Regression coverage for shared TPMS morphology generation."""

    def test_sheet_keeps_two_sided_wall_field(self) -> None:
        """Sheet must remain the absolute two-sided field used before this feature."""
        field = np.asarray([-2.0, -0.5, 0.5, 2.0], dtype=np.float32)
        signed = morphology_signed_field(field, 1.0, TPMS_SHEET, TPMS_PHASE_A)
        np.testing.assert_allclose(signed, [1.0, -0.5, -0.5, 1.0])

    def test_surface_uses_the_zero_level_field(self) -> None:
        """Surface must extract F=0 without applying sheet thickness."""
        field = np.asarray([-1.0, 0.0, 1.0], dtype=np.float32)
        signed = morphology_signed_field(field, 9.0, TPMS_SURFACE, TPMS_PHASE_A)
        np.testing.assert_array_equal(signed, field)

    def test_solid_phases_select_opposite_labyrinths(self) -> None:
        """Phase A and Phase B must occupy opposite tails at equal density."""
        field = np.linspace(-1.0, 1.0, 101, dtype=np.float32)
        mask = np.ones(field.shape, dtype=bool)
        phase_a = self._solid_mask(field, mask, TPMS_PHASE_A)
        phase_b = self._solid_mask(field, mask, TPMS_PHASE_B)
        self.assertLessEqual(abs(int(phase_a.sum()) - 30), 1)
        self.assertLessEqual(abs(int(phase_b.sum()) - 30), 1)
        self.assertFalse(np.any(phase_a & phase_b))

    def test_generation_changes_between_sheet_and_solid(self) -> None:
        """The selector value must reach real model generation."""
        sheet = generate_model("Normal", _generation_values(TPMS_SHEET))
        solid = generate_model("Normal", _generation_values(TPMS_SOLID))
        self.assertAlmostEqual(sheet.stats.relative_density, 0.30, delta=0.03)
        self.assertAlmostEqual(solid.stats.relative_density, 0.30, delta=0.03)
        self.assertNotEqual(len(sheet.faces), len(solid.faces))

    def test_surface_generation_is_open_and_has_no_material_volume(self) -> None:
        """Surface must remain an open zero-thickness F=0 manifold."""
        surface = generate_model("Normal", _generation_values(TPMS_SURFACE))
        self.assertEqual(0.0, surface.stats.relative_density)
        self.assertEqual(0.0, surface.stats.solid_volume)
        self.assertIsNone(surface.solid_signed_field)
        self.assertGreater(_open_edge_count(surface.vertices, surface.faces), 0)

    def test_streaming_cannot_restore_the_old_thick_surface_path(self) -> None:
        """Optional streaming must fall back to the zero-thickness extractor."""
        set_streamed_generation_enabled(True)
        try:
            surface = generate_model("Normal", _generation_values(TPMS_SURFACE))
        finally:
            set_streamed_generation_enabled(False)
        self.assertEqual(0.0, surface.stats.solid_volume)
        self.assertIsNone(surface.solid_signed_field)

    def test_streaming_preserves_solid_network_density(self) -> None:
        """Streamed Solid must not fall back to the two-sided Sheet field."""
        set_streamed_generation_enabled(True)
        try:
            solid = generate_model("Normal", _generation_values(TPMS_SOLID))
        finally:
            set_streamed_generation_enabled(False)
        self.assertAlmostEqual(solid.stats.relative_density, 0.30, delta=0.03)

    def test_hybrid_blend_does_not_restore_sheet_formula(self) -> None:
        """A blended TPMS Solid field must not fall back to abs(F)-threshold."""
        raw = np.asarray([-1.0, 0.0, 1.0], dtype=np.float32)
        threshold = np.full(raw.shape, -0.25, dtype=np.float32)
        state = MergeFieldState("Gyroid", "tpms", raw, threshold, np.abs(raw) - threshold)
        structures = [_solid_structure(), _solid_structure()]
        signed = _sequential_signed_field(state, structures)
        np.testing.assert_allclose(signed, raw - threshold)

    @staticmethod
    def _solid_mask(field: np.ndarray, mask: np.ndarray, phase: str) -> np.ndarray:
        threshold = morphology_density_threshold(field, mask, 30.0, TPMS_SOLID, phase)
        return morphology_signed_field(field, threshold, TPMS_SOLID, phase) <= 0.0


@pytest.mark.parametrize("structure", TPMS_ITEMS)
@pytest.mark.parametrize("chunked", [False, True])
def test_catalog_generates_zero_thickness_surfaces(structure, chunked, monkeypatch):
    monkeypatch.setattr("services.tiled_model_generation.FIELD_BLOCK_POINTS", 24_000)
    values = _generation_values(TPMS_SURFACE)
    values.update({"tpms": structure, "mesh": 0.1, STREAMED_GENERATION_REQUESTED_KEY: chunked})
    model = generate_model("Normal", values)
    try:
        parts = list(iter_model_mesh_parts(model))
        assert parts and all(len(part.faces) and np.isfinite(part.vertices).all() for part in parts)
        assert model.thickness_field == 0.0
        assert model.stats.relative_density == model.stats.solid_volume == 0.0
        assert model.stats.surface_area > 0.0
        assert model.solid_signed_field is None
        if chunked:
            assert model.profile["generation_blocks"] > 1
            assert model.profile["mesh_volume"] == 0.0
            assert not model.profile["mesh_topology"]["watertight"]
    finally:
        if model.mesh_chunks:
            model.mesh_chunks.close()


def _generation_values(morphology: str) -> dict[str, float | str | bool]:
    """Return a compact deterministic Gyroid generation request."""
    return {
        "length": 4.0, "width": 4.0, "height": 4.0, "mesh": 0.5,
        "boundary": "Cuboid", "radius": 0.0, "cell": 2.0,
        "density": 30.0, "tpms": "Gyroid", "lattice_family": "tpms",
        TPMS_MORPHOLOGY_KEY: morphology, TPMS_SOLID_PHASE_KEY: TPMS_PHASE_A,
    }


def _solid_structure() -> dict[str, str]:
    """Return a TPMS structure using the shared Solid Phase A morphology."""
    return {
        "family": "tpms",
        TPMS_MORPHOLOGY_KEY: TPMS_SOLID,
        TPMS_SOLID_PHASE_KEY: TPMS_PHASE_A,
    }


def _open_edge_count(vertices: np.ndarray, faces: np.ndarray) -> int:
    """Return the number of triangle edges used by only one face."""
    del vertices
    edges = np.concatenate((faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]))
    edges = np.sort(edges, axis=1)
    _, counts = np.unique(edges, axis=0, return_counts=True)
    return int(np.count_nonzero(counts == 1))


if __name__ == "__main__":
    unittest.main()
