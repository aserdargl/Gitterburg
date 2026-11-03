from __future__ import annotations

import unittest
from unittest.mock import patch

import numpy as np

import services.advanced_porous_model_builder as builder_module
from services.advanced_porous_domain import AdvancedPorousModel
from services.advanced_porous_generators import AdvancedPorousModel as GeneratorAdvancedPorousModel
from services.advanced_porous_model_builder import (
    BinaryModelBuildDependencies,
    BinaryModelBuildInput,
    build_advanced_porous_model_from_binary,
)


class AdvancedPorousModelBuilderTests(unittest.TestCase):
    """Regression tests for the extracted advanced porous model builder."""

    def test_generator_delegates_binary_model_building_to_service(self) -> None:
        """The generator forwards all geometry and metadata to the shared builder."""
        import services.advanced_porous_generators as generators

        input_data = _input_data()
        result = object()
        with patch.object(generators, "build_advanced_porous_model_from_binary", return_value=result) as build:
            actual = generators._build_model_from_binary(
                input_data.binary, input_data.values, input_data.title, input_data.description,
                input_data.visualization_field, input_data.visualization_label, input_data.profile,
            )
        self.assertIs(actual, result)
        self.assertIs(GeneratorAdvancedPorousModel, AdvancedPorousModel)
        forwarded, dependencies = build.call_args.args
        self.assertEqual(build.call_count, 1)
        self.assertIs(forwarded.binary, input_data.binary)
        self.assertIs(forwarded.values, input_data.values)
        self.assertEqual(forwarded.title, input_data.title)
        self.assertEqual(forwarded.description, input_data.description)
        self.assertIs(forwarded.visualization_field, input_data.visualization_field)
        self.assertEqual(forwarded.visualization_label, input_data.visualization_label)
        self.assertIs(forwarded.profile, input_data.profile)
        self.assertIsInstance(dependencies, BinaryModelBuildDependencies)

    def test_builder_uses_injected_profile_and_geometry_dependencies(self) -> None:
        """Builder must build model payload through injected geometry helpers."""
        calls: list[tuple[tuple[int, int, int], int | None]] = []
        input_data = _input_data()
        dependencies = _dependencies(calls)

        with patch.object(builder_module, "extract_partitioned_solid_mesh", return_value=_mesh()):
            model = build_advanced_porous_model_from_binary(input_data, dependencies)

        self.assertEqual((3, 3, 5), calls[0][0])
        self.assertIsNone(calls[0][1])
        self.assertEqual((3, 3, 5), model.grid_shape)
        self.assertIn("Sandwich=1", model.description)
        self.assertIn("Boundary Layers inward 0.5 mm", model.description)
        self.assertEqual(77.0, model.profile["resolution_applied_mesh"])
        self.assertEqual(0.5, model.profile["boundary_layer_thickness"])
        self.assertGreaterEqual(model.profile["total"], model.profile["mesh_extract"])


def _input_data() -> BinaryModelBuildInput:
    values = {
        "length": 2.0,
        "width": 2.0,
        "height": 2.0,
        "sandwich_enabled": True,
        "sandwich_thickness": 1.0,
        "boundary_layers_enabled": True,
        "boundary_layer_thickness": 0.5,
        "boundary_layer_direction": "Inward",
    }
    binary = np.zeros((3, 3, 3), dtype=bool)
    binary[1, 1, 1] = True
    return BinaryModelBuildInput(binary, values, "Model", "Base description", None, "Binary", {"field": 1.0, "total": 1.0})


def _dependencies(calls: list[tuple[tuple[int, int, int], int | None]]) -> BinaryModelBuildDependencies:
    return BinaryModelBuildDependencies(
        boundary_layer_pad_voxels=lambda *_: (0, 0, 0, 0, 0, 0),
        boundary_layer_mask=_empty_mask,
        boundary_mask=_full_mask,
        force_mixed_binary=lambda binary, _: binary,
        int3=_int3,
        mesh_area=lambda *_: 12.5,
        real_coordinate_grids=_real_coordinate_grids,
        resolution_profile=lambda _, shape, base: _resolution_profile(calls, shape, base),
    )


def _mesh() -> tuple[np.ndarray, np.ndarray]:
    vertices = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]], dtype=np.float32)
    faces = np.array([[0, 1, 2]], dtype=np.int32)
    return vertices, faces


def _empty_mask(real_x: np.ndarray, *_: object) -> np.ndarray:
    return np.zeros(real_x.shape, dtype=bool)


def _full_mask(real_x: np.ndarray, *_: object) -> np.ndarray:
    return np.ones(real_x.shape, dtype=bool)


def _int3(values: object) -> tuple[int, int, int]:
    array = np.asarray(values, dtype=int).reshape(-1)
    return (int(array[0]), int(array[1]), int(array[2]))


def _real_coordinate_grids(shape: tuple[int, int, int], lengths: tuple[float, float, float]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    x = np.linspace(0.0, lengths[0], shape[0], dtype=np.float32)
    y = np.linspace(0.0, lengths[1], shape[1], dtype=np.float32)
    z = np.linspace(0.0, lengths[2], shape[2], dtype=np.float32)
    return np.meshgrid(x, y, z, indexing="ij")


def _resolution_profile(
    calls: list[tuple[tuple[int, int, int], int | None]],
    shape: tuple[int, int, int],
    base: int | None,
) -> dict[str, float]:
    calls.append((shape, base))
    return {"resolution_applied_mesh": 77.0}


if __name__ == "__main__":
    unittest.main()
