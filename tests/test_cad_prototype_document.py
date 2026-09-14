"""Focused tests for the isolated CAD prototype document."""

import unittest

import numpy as np

from cad_workspace.cad_boolean_operation import CadBooleanOperation
from cad_workspace.cad_mesh_preparation import CadMeshPreparationService
from cad_workspace.cad_kernel import CadKernel
from cad_workspace.cad_tpms_bridge import CadTpmsBridge
from cad_workspace.command_availability import command_availability
from cad_workspace.constants import (
    COMMAND_CHAMFER, COMMAND_CIRCLE, COMMAND_CUT, COMMAND_EXTRUDE,
    COMMAND_FILLET, COMMAND_FINISH_SKETCH, COMMAND_RECTANGLE,
    COMMAND_START_SKETCH, RUST_MESH_BACKEND_LABEL,
)
from cad_workspace.document import CadDocument
from cad_workspace.models import ProfileKind, SketchProfile
from cad_workspace.ocp_cad_kernel import OcpCadKernel
from cad_workspace.shape_metrics import shape_bounds, shape_volume
from cad_workspace.sketch_controller import SketchInteractionController
from services.brep_tessellation import tessellate_shape


class CadPrototypeDocumentTest(unittest.TestCase):
    """Verify the first sketch-to-solid prototype workflow."""

    def test_rectangle_sketch_extrudes_into_feature_history(self) -> None:
        document = CadDocument()
        self.assertTrue(document.start_sketch().is_success)
        profile = SketchProfile(ProfileKind.RECTANGLE, (-10.0, -5.0), (10.0, 5.0))
        self.assertTrue(document.set_profile(profile).is_success)
        self.assertTrue(document.finish_sketch().is_success)
        built = OcpCadKernel().extrude(profile, 20.0, None)
        self.assertTrue(built.is_success)
        vertices, faces = tessellate_shape(built.value)
        self.assertGreater(len(vertices), 0)
        self.assertGreater(len(faces), 0)
        self.assertTrue(document.commit_extrude(built.value, 20.0).is_success)
        self.assertEqual(["Sketch1", "Extrude1 (20 mm)"], [item.name for item in document.features])

    def test_ocp_backend_satisfies_central_kernel_contract(self) -> None:
        service: CadKernel = OcpCadKernel()
        profile = SketchProfile(ProfileKind.RECTANGLE, (0.0, 0.0), (2.0, 3.0))
        built = service.extrude(profile, 4.0, None)
        self.assertTrue(built.is_success)
        self.assertTrue(service.validate(built.value).is_success)
        tessellation = service.tessellate(built.value)
        self.assertTrue(tessellation.is_success)
        self.assertGreater(len(tessellation.value[1]), 0)

    def test_exact_primitives_and_translation_preserve_brep(self) -> None:
        service = OcpCadKernel()
        box = service.create_box(2.0, 3.0, 4.0)
        cylinder = service.create_cylinder(2.0, 5.0)
        sphere = service.create_sphere(3.0)
        self.assertAlmostEqual(24.0, shape_volume(box.value))
        self.assertAlmostEqual(20.0 * np.pi, shape_volume(cylinder.value))
        self.assertAlmostEqual(36.0 * np.pi, shape_volume(sphere.value))
        moved = service.translate(box.value, (10.0, -2.0, 3.0))
        self.assertTrue(service.validate(moved.value).is_success)
        self.assertAlmostEqual(9.0, shape_bounds(moved.value)[0], places=6)

    def test_render_triangles_keep_source_brep_face_identifiers(self) -> None:
        service = OcpCadKernel()
        topology = service.tessellate_topology(service.create_box(2.0, 3.0, 4.0).value)
        self.assertTrue(topology.is_success)
        self.assertEqual(len(topology.value.faces), len(topology.value.face_identifiers))
        self.assertEqual({1, 2, 3, 4, 5, 6}, set(topology.value.face_identifiers.tolist()))

    def test_exact_primitives_reject_non_positive_dimensions(self) -> None:
        service = OcpCadKernel()
        self.assertFalse(service.create_box(1.0, 0.0, 1.0).is_success)
        self.assertFalse(service.create_cylinder(-1.0, 2.0).is_success)
        self.assertFalse(service.create_sphere(0.0).is_success)

    def test_exact_cad_booleans_return_valid_brep_volumes(self) -> None:
        service = OcpCadKernel()
        left = service.create_box(2.0, 2.0, 2.0).value
        right = service.translate(service.create_box(2.0, 2.0, 2.0).value, (1.0, 0.0, 0.0)).value
        union = service.boolean(left, right, CadBooleanOperation.UNION)
        intersection = service.boolean(left, right, CadBooleanOperation.INTERSECTION)
        difference = service.boolean(left, right, CadBooleanOperation.DIFFERENCE)
        self.assertAlmostEqual(12.0, shape_volume(union.value))
        self.assertAlmostEqual(4.0, shape_volume(intersection.value))
        self.assertAlmostEqual(4.0, shape_volume(difference.value))

    def test_exact_brep_samples_through_canonical_tpms_domain(self) -> None:
        service = OcpCadKernel()
        shape = service.create_box(2.0, 1.0, 1.0).value
        axis = np.linspace(0.0, 4.0, 9, dtype=np.float32)
        coordinates = np.meshgrid(axis, axis, axis, indexing="ij")
        sampled = CadTpmsBridge(service).sample_boundary(
            shape, "Box1", coordinates, np.array([4.0, 4.0, 4.0]),
        )
        self.assertTrue(sampled.is_success, sampled.error)
        mask, boundary_field, _mesh = sampled.value
        self.assertTrue(mask[4, 4, 4])
        self.assertFalse(mask[0, 0, 0])
        self.assertLessEqual(boundary_field[4, 4, 4], 0.0)

    def test_command_rules_follow_document_mode(self) -> None:
        document = CadDocument()
        idle = command_availability(document.command_context())
        self.assertTrue(idle[COMMAND_START_SKETCH])
        document.start_sketch()
        editing = command_availability(document.command_context())
        self.assertTrue(editing[COMMAND_RECTANGLE])
        self.assertTrue(editing[COMMAND_CIRCLE])
        self.assertFalse(editing[COMMAND_FINISH_SKETCH])
        document.set_profile(SketchProfile(ProfileKind.CIRCLE, (0.0, 0.0), (4.0, 0.0)))
        ready_to_finish = command_availability(document.command_context())
        self.assertTrue(ready_to_finish[COMMAND_FINISH_SKETCH])
        document.finish_sketch()
        self.assertTrue(command_availability(document.command_context())[COMMAND_EXTRUDE])

    def test_new_sketch_preserves_existing_solid_history(self) -> None:
        document = _extruded_document()
        original_shape = document.solid_shape
        self.assertTrue(document.start_sketch().is_success)
        self.assertEqual(["Sketch1", "Extrude1 (5 mm)", "Sketch2"], [item.name for item in document.features])
        self.assertIs(original_shape, document.solid_shape)

    def test_ocp_cut_fillet_and_chamfer_are_available(self) -> None:
        document = _extruded_document()
        solid_context = command_availability(document.command_context())
        self.assertTrue(solid_context[COMMAND_FILLET])
        self.assertTrue(solid_context[COMMAND_CHAMFER])
        cut_profile = SketchProfile(ProfileKind.CIRCLE, (1.0, 1.5), (1.5, 1.5))
        document.start_sketch()
        document.set_profile(cut_profile)
        document.finish_sketch()
        self.assertTrue(command_availability(document.command_context())[COMMAND_CUT])
        service = OcpCadKernel()
        cut = service.cut(document.solid_shape, cut_profile, 5.0)
        self.assertTrue(cut.is_success)
        self.assertLess(shape_volume(cut.value), shape_volume(document.solid_shape))
        self.assertTrue(service.fillet(cut.value, 0.1).is_success)
        self.assertTrue(service.chamfer(cut.value, 0.1).is_success)

    def test_cad_mesh_preparation_prefers_injected_rust_backend(self) -> None:
        vertices = np.array([[0, 0, 0], [0, 0, 0], [1, 0, 0]], dtype=np.float32)
        faces = np.array([[0, 1, 2]], dtype=np.int32)
        prepared = CadMeshPreparationService(_FakeRustBackend()).prepare(vertices, faces)
        self.assertEqual(RUST_MESH_BACKEND_LABEL, prepared.backend)
        self.assertEqual((2, 3), prepared.vertices.shape)

    def test_mouse_controller_commits_a_two_click_rectangle(self) -> None:
        document = CadDocument()
        document.start_sketch()
        viewport = _FakeViewport()
        controller = SketchInteractionController(document, viewport, lambda: None)
        controller.activate(ProfileKind.RECTANGLE)
        viewport.point_clicked.emit(-3.0, -2.0)
        viewport.pointer_moved.emit(4.0, 5.0)
        viewport.point_clicked.emit(4.0, 5.0)
        self.assertEqual(SketchProfile(ProfileKind.RECTANGLE, (-3.0, -2.0), (4.0, 5.0)), document.profile)
        self.assertFalse(viewport.interaction_enabled)


def _extruded_document() -> CadDocument:
    document = CadDocument()
    profile = SketchProfile(ProfileKind.RECTANGLE, (0.0, 0.0), (2.0, 3.0))
    document.start_sketch()
    document.set_profile(profile)
    document.finish_sketch()
    shape = OcpCadKernel().extrude(profile, 5.0, None).value
    document.commit_extrude(shape, 5.0)
    return document


class _FakeSignal:
    def __init__(self) -> None:
        self.callback = None

    def connect(self, callback) -> None:
        self.callback = callback

    def emit(self, *values) -> None:
        self.callback(*values)


class _FakeViewport:
    def __init__(self) -> None:
        self.point_clicked = _FakeSignal()
        self.pointer_moved = _FakeSignal()
        self.interaction_enabled = False
        self.last_profile = None

    def set_sketch_interaction(self, enabled: bool) -> None:
        self.interaction_enabled = enabled

    def clear_preview(self) -> None:
        self.last_profile = None

    def show_profile(self, profile, preview=False) -> None:
        self.last_profile = (profile, preview)


class _FakeRustBackend:
    def weld_vertices(self, vertices, faces, decimals):
        return vertices[[0, 2]], np.array([[0, 0, 1]], dtype=np.int32)


if __name__ == "__main__":
    unittest.main()
