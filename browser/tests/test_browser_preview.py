from __future__ import annotations

import unittest
from types import SimpleNamespace

import numpy as np

from browser.api.preview_family import PreviewFamily
from browser.api.preview_family_catalog import PreviewFamilyCatalog
from browser.api.preview_generation_values import generation_values
from browser.api.mesh_topology import analyze_mesh_topology
from browser.api.model_generation_service import BrowserModelGenerationService
from browser.api.preview_mesh import preview_mesh_from_model
from browser.api.preview_request import parse_preview_request
from browser.api.preview_service import PreviewService
from constants import MESH_SPACING_MAX_MM, MESH_SPACING_MIN_MM
from services.compute_backend_constants import (
    COMPUTE_BACKEND_AUTO,
    COMPUTE_BACKEND_CPU,
    COMPUTE_BACKEND_PREFERENCE_KEY,
    OPENCL_COMPUTE_BACKEND,
)
from services.mesh_representation import MESH_REPRESENTATION_KEY, SURFACE_MESH
from services.result import Result
from services.tetra_interior_policy import ADAPTIVE_TETRA_INTERIOR_KEY


class _GeneratorStub:
    def __init__(self, model: SimpleNamespace | None = None) -> None:
        self.calls: list[tuple] = []
        self.model = model or _tetrahedron_model(inward=False)

    def generate(self, *args):
        self.calls.append(args)
        return Result.ok(self.model)


class BrowserPreviewTest(unittest.TestCase):
    """Protect the browser mesh-spacing and solid-render contracts."""

    def test_mesh_size_reaches_engine_as_millimeters(self) -> None:
        """The browser value must reach the shared engine without point conversion."""
        request = parse_preview_request(_payload(), _catalog()).value
        self.assertIsNotNone(request)
        values = generation_values(request)
        self.assertEqual(0.07, values["mesh"])
        self.assertNotIn("preview_preserve_mesh_spacing", values)
        self.assertEqual(
            COMPUTE_BACKEND_AUTO,
            values[COMPUTE_BACKEND_PREFERENCE_KEY],
        )
        self.assertEqual(SURFACE_MESH, values[MESH_REPRESENTATION_KEY])

    def test_tetrahedral_representation_reaches_shared_engine_values(self) -> None:
        """The browser request must carry material-volume generation unchanged."""
        payload = {**_payload(), "meshRepresentation": "tetrahedral"}
        request = parse_preview_request(payload, _catalog()).value

        self.assertIsNotNone(request)
        self.assertEqual("tetrahedral", generation_values(request)[MESH_REPRESENTATION_KEY])
        self.assertTrue(generation_values(request)[ADAPTIVE_TETRA_INTERIOR_KEY])

    def test_browser_can_disable_adaptive_tetra_interior(self) -> None:
        """The web checkbox must retain the shared dense-volume fallback."""
        payload = {
            **_payload(),
            "meshRepresentation": "tetrahedral",
            "adaptiveTetraInterior": False,
        }
        request = parse_preview_request(payload, _catalog()).value
        self.assertFalse(generation_values(request)[ADAPTIVE_TETRA_INTERIOR_KEY])

    def test_old_resolution_field_cannot_restore_removed_path(self) -> None:
        """Legacy point detail must not substitute for millimeter spacing."""
        payload = _payload()
        payload.pop("meshSize")
        payload["resolution"] = 28
        self.assertFalse(parse_preview_request(payload, _catalog()).is_success)

    def test_bounded_parameter_errors_include_limits(self) -> None:
        """Parameters with bounded ranges must expose their limits."""
        cases = (
            ("cellSize", 0, "0.2 to 50 mm"),
            ("density", 0, "1 to 99%"),
            ("meshSize", 0, f"{MESH_SPACING_MIN_MM:g} to {MESH_SPACING_MAX_MM:g} mm"),
        )
        for parameter, value, limits in cases:
            with self.subTest(parameter=parameter):
                payload = _payload()
                payload[parameter] = value
                result = parse_preview_request(payload, _catalog())
                self.assertFalse(result.is_success)
                self.assertIn(limits, result.error or "")

    def test_dimensions_have_no_artificial_upper_limit(self) -> None:
        """Large positive physical dimensions must reach the shared engine."""
        payload = {**_payload(), "length": 1_000_000, "width": 2_000_000, "height": 3_000_000}
        result = parse_preview_request(payload, _catalog())
        self.assertTrue(result.is_success)

    def test_non_positive_dimensions_remain_invalid(self) -> None:
        """Zero and negative dimensions are not physically valid geometry."""
        for value in (0, -1):
            with self.subTest(value=value):
                result = parse_preview_request({**_payload(), "length": value}, _catalog())
                self.assertFalse(result.is_success)
                self.assertIn("greater than 0", result.error or "")

    def test_old_general_mesh_range_error_cannot_return(self) -> None:
        """The mesh validation path must not return the former limit-free error."""
        payload = _payload()
        payload["meshSize"] = 0
        result = parse_preview_request(payload, _catalog())
        self.assertNotEqual(
            "Mesh size is outside the supported millimeter range.",
            result.error,
        )

    def test_solid_request_marks_mesh_for_cut_face_rendering(self) -> None:
        """Only a real solid request should activate solid boundary rendering."""
        generator = _GeneratorStub()
        request = parse_preview_request(_payload(), _catalog()).value
        result = _preview_service(generator).generate(request)
        self.assertTrue(result.is_success)
        self.assertTrue(result.value.is_solid)
        self.assertIsNone(generator.calls[0][2])

    def test_closed_sheet_is_recognized_as_a_real_solid(self) -> None:
        """A finite-thickness Sheet must be classified from its closed mesh."""
        payload = {**_payload(), "morphology": "Sheet"}
        request = parse_preview_request(payload, _catalog()).value
        result = _preview_service(_GeneratorStub()).generate(request)
        self.assertTrue(result.value.is_solid)

    def test_solid_label_cannot_relabel_an_open_surface(self) -> None:
        """Legacy morphology metadata must not bypass topology validation."""
        generator = _GeneratorStub(_open_surface_model())
        request = parse_preview_request(_payload(), _catalog()).value
        result = _preview_service(generator).generate(request)
        self.assertFalse(result.value.is_solid)

    def test_solid_mesh_winding_faces_outward(self) -> None:
        """An inward engine mesh must not expose its back faces in Three.js."""
        model = _tetrahedron_model(inward=True)
        preview = preview_mesh_from_model(model, analyze_mesh_topology)
        self.assertGreater(_signed_six_volume(preview), 0.0)

    def test_surface_mesh_preserves_engine_winding(self) -> None:
        """An open or non-solid mesh must keep its original surface meaning."""
        model = _open_surface_model()
        preview = preview_mesh_from_model(model, analyze_mesh_topology)
        self.assertEqual([0, 2, 1], preview.indices.tolist())
        self.assertFalse(preview.is_solid)

    def test_gradient_mode_reaches_shared_engine_with_its_parameters(self) -> None:
        """Gradient must never fall back to the Normal generation path."""
        generator = _GeneratorStub()
        payload = _payload()
        payload.update({"mode": "Gradient", "modeParameters": {
            "grad_z": True, "z_start": 75, "z_middle": 90, "z_end": 20,
        }})
        request = parse_preview_request(payload, _catalog()).value
        result = _preview_service(generator).generate(request)
        self.assertTrue(result.is_success)
        self.assertEqual("Gradient", generator.calls[0][0])
        self.assertEqual(75.0, generator.calls[0][1]["z_start"])
        self.assertEqual(90.0, generator.calls[0][1]["z_middle"])

    def test_invalid_accelerated_mesh_retries_with_cpu_field(self) -> None:
        """An invalid GPU result must not bypass the shared CPU fallback."""
        gpu_model = _open_surface_model()
        gpu_model.profile["field_backend"] = OPENCL_COMPUTE_BACKEND
        generator = _SequenceGeneratorStub((gpu_model, _tetrahedron_model(False)))
        request = parse_preview_request(_payload(), _catalog()).value

        result = _preview_service(generator).generate(request)

        self.assertTrue(result.is_success)
        self.assertTrue(result.value.is_solid)
        self.assertEqual(2, len(generator.calls))
        self.assertEqual(
            COMPUTE_BACKEND_CPU,
            generator.calls[1][1][COMPUTE_BACKEND_PREFERENCE_KEY],
        )


def _catalog() -> PreviewFamilyCatalog:
    family = PreviewFamily(
        "tpms", "TPMS", "Normal", ("Gyroid",), ("Sheet", "Solid"), ("Normal", "Gradient"),
    )
    return PreviewFamilyCatalog((family,))


def _preview_service(generator: _GeneratorStub) -> PreviewService:
    generation_service = BrowserModelGenerationService(generator, analyze_mesh_topology)
    return PreviewService(generation_service, _catalog())


class _SequenceGeneratorStub(_GeneratorStub):
    def __init__(self, models: tuple[SimpleNamespace, ...]) -> None:
        super().__init__(models[0])
        self._models = iter(models)

    def generate(self, *args):
        self.calls.append(args)
        return Result.ok(next(self._models))


def _payload() -> dict[str, object]:
    return {
        "family": "tpms", "structure": "Gyroid", "morphology": "Solid",
        "length": 4, "width": 4, "height": 4, "cellSize": 2,
        "density": 30, "meshSize": 0.07,
    }


def _model() -> SimpleNamespace:
    stats = SimpleNamespace(relative_density=0.3, porosity=0.7, solid_volume=19.2, surface_area=1.0)
    profile = {
        "resolution_requested_spacing_mm": 0.07,
        "resolution_applied_spacing_mm": 0.07,
        "resolution_budget_limited": 0.0,
    }
    return SimpleNamespace(vertices=[[0, 0, 0]], faces=[[0, 0, 0]], stats=stats, profile=profile, title="Gyroid")


def _open_surface_model() -> SimpleNamespace:
    model = _model()
    model.vertices = [[0, 0, 0], [1, 0, 0], [0, 1, 0]]
    model.faces = [[0, 2, 1]]
    return model


def _tetrahedron_model(inward: bool) -> SimpleNamespace:
    model = _model()
    model.vertices = [[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]]
    outward = [[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]]
    model.faces = [list(reversed(face)) for face in outward] if inward else outward
    return model


def _signed_six_volume(preview) -> float:
    vertices = np.asarray(preview.vertices).reshape(-1, 3)
    triangles = vertices[np.asarray(preview.indices).reshape(-1, 3)]
    return float(np.sum(triangles[:, 0] * np.cross(triangles[:, 1], triangles[:, 2])))
