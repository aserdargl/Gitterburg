from __future__ import annotations

from pathlib import Path
import unittest

import numpy as np

from services.model_mesh_extractor import MeshExtractionDependencies, MeshExtractionInput, extract_model_mesh


class ModelMeshExtractorTest(unittest.TestCase):
    """Regression tests for extracted mesh generation."""

    def test_signed_field_uses_boundary_maximum(self) -> None:
        """Base signed field must still be clipped by the boundary field."""
        result = extract_model_mesh(_input(), _dependencies())
        np.testing.assert_allclose(result.signed_field, np.array([0.2, 1.0], dtype=np.float32))

    def test_generated_twist_uses_injected_dependency(self) -> None:
        """Generated twist must remain dependency-driven."""
        values = {"twist_after_generated": True, "twist_components": {}}
        result = extract_model_mesh(_input(values), _dependencies())
        np.testing.assert_allclose(result.vertices, np.array([[10.0, 10.0, 10.0]]))

    def test_fdm_layering_snaps_extracted_vertices(self) -> None:
        """FDM layering must snap extracted mesh vertices centrally."""
        values = {
            "fdm_enabled": True,
            "fdm_layer_thickness_enabled": True,
            "fdm_layer_thickness": 0.25,
        }
        vertices = np.array([[0.0, 0.0, 0.12], [0.0, 0.0, 0.38], [0.0, 0.0, 0.64]])
        result = extract_model_mesh(_input(values), _dependencies(vertices=vertices))
        np.testing.assert_allclose(result.vertices[:, 2], np.array([0.12, 0.37, 0.62]))

    def test_model_service_delegates_mesh_extraction(self) -> None:
        """Model service must not reintroduce inline mesh extraction."""
        source = Path("services/model_service.py").read_text(encoding="utf-8")
        self.assertIn("extract_model_mesh(", source)
        self.assertNotIn("extract_solid_mesh(", source)


def _input(values: dict | None = None) -> MeshExtractionInput:
    array = np.array([1.0, 2.0], dtype=np.float32)
    return MeshExtractionInput(
        values=values or {},
        field_values=array,
        thickness_field=1.0,
        boundary_field=np.array([0.2, -1.0], dtype=np.float32),
        signed_field_override=None,
        object_real_x=array,
        object_real_y=array,
        object_real_z=array,
        real_x=array,
        real_y=array,
        real_z=array,
        lengths=[1.0, 1.0, 1.0],
        boundary_type="Cuboid",
        radius_value=0.0,
        imported_geometry=None,
        sandwich_thickness=0.0,
        cancel_check=None,
    )


def _dependencies(vertices: np.ndarray | None = None) -> MeshExtractionDependencies:
    mesh_vertices = vertices if vertices is not None else np.array([[0.0, 0.0, 0.0]])
    return MeshExtractionDependencies(
        boundary_layers_signed_field=lambda *_args: None,
        outward_sandwich_signed_field=lambda *_args: np.array([1.0, 1.0], dtype=np.float32),
        wall_layer_meshes_from_signed_field=lambda signed, *_args: (signed, None),
        apply_twist_to_vertices=lambda vertices, *_args: vertices + 10.0,
        extract_solid_mesh=lambda *_args: (mesh_vertices, np.array([[0, 0, 0]])),
    )


if __name__ == "__main__":
    unittest.main()
