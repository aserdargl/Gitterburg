from __future__ import annotations

import importlib
import unittest
from unittest.mock import patch

import numpy as np

import browser.api.mesh_orientation as mesh_orientation
import browser.api.mesh_topology as mesh_topology
import core.analysis as analysis
import services.streamed_mesh_geometry as streamed_mesh_geometry
from core.acceleration_settings import set_rust_acceleration_enabled
from core.rust_backend import RustGridBackend


def _native_module():
    try:
        return importlib.import_module("gitterburg_accel")
    except ImportError:
        return None


class RustMeshOperationTests(unittest.TestCase):
    """Protect the shared Rust mesh-operation boundary."""

    def setUp(self) -> None:
        self.analysis_backend = analysis._RUST_ANALYSIS_BACKEND
        self.topology_backend = mesh_topology._RUST_MESH_BACKEND
        self.orientation_backend = mesh_orientation._RUST_MESH_BACKEND
        self.area_backend = streamed_mesh_geometry._RUST_MESH_BACKEND

    def tearDown(self) -> None:
        analysis._RUST_ANALYSIS_BACKEND = self.analysis_backend
        mesh_topology._RUST_MESH_BACKEND = self.topology_backend
        mesh_orientation._RUST_MESH_BACKEND = self.orientation_backend
        streamed_mesh_geometry._RUST_MESH_BACKEND = self.area_backend
        set_rust_acceleration_enabled(False)

    def test_vertex_welding_prefers_rust_result(self) -> None:
        """A native weld must prevent the retired NumPy path from returning."""
        backend = _MeshBackendStub(welded=_tetrahedron())
        analysis._RUST_ANALYSIS_BACKEND = backend
        with patch.object(analysis, "_weld_vertices_numpy", side_effect=AssertionError("old path restored")):
            actual = analysis.weld_vertices(*_tetrahedron())
        np.testing.assert_array_equal(_tetrahedron()[0], actual[0])

    def test_unavailable_rust_welding_preserves_numpy_geometry(self) -> None:
        """Missing native support must keep the proven NumPy fallback usable."""
        vertices, faces = _duplicated_triangle()
        analysis._RUST_ANALYSIS_BACKEND = _MeshBackendStub()
        welded_vertices, welded_faces = analysis.weld_vertices(vertices, faces, 4)
        self.assertEqual((3, 3), welded_vertices.shape)
        self.assertEqual((2, 3), welded_faces.shape)

    def test_browser_topology_prefers_shared_rust_result(self) -> None:
        """Browser solid classification must use the common Rust source."""
        mesh_topology._RUST_MESH_BACKEND = _MeshBackendStub(topology=(True, True, True, 2))
        with patch.object(mesh_topology, "_analyze_mesh_topology_trimesh", side_effect=AssertionError("old path restored")):
            result = mesh_topology.analyze_mesh_topology(*_tetrahedron())
        self.assertTrue(result.is_solid)
        self.assertEqual(2, result.body_count)

    def test_browser_orientation_prefers_shared_rust_result(self) -> None:
        """Browser winding must not restore its NumPy calculation."""
        expected = _tetrahedron()[1]
        mesh_orientation._RUST_MESH_BACKEND = _MeshBackendStub(oriented=expected)
        with patch.object(mesh_orientation, "_outward_faces_numpy", side_effect=AssertionError("old path restored")):
            actual = mesh_orientation.outward_faces(*_tetrahedron())
        np.testing.assert_array_equal(expected, actual)

    def test_streamed_surface_area_prefers_shared_rust_result(self) -> None:
        """A native area result must prevent the retired NumPy path returning."""
        streamed_mesh_geometry._RUST_MESH_BACKEND = _MeshBackendStub(area=2.5)
        with patch.object(np, "cross", side_effect=AssertionError("old area path")):
            actual = streamed_mesh_geometry.surface_area(*_tetrahedron())
        self.assertEqual(2.5, actual)

    def test_wrapper_sends_contiguous_mesh_arrays(self) -> None:
        """The PyO3 boundary must receive stable mesh dtypes."""
        module = _NativeMeshModuleStub()
        with patch("core.acceleration_settings.importlib.util.find_spec", return_value=object()):
            set_rust_acceleration_enabled(True)
        RustGridBackend(module).weld_vertices(*_tetrahedron(), 4)
        RustGridBackend(module).weld_vertices_by_tolerance(*_tetrahedron(), 1.0e-5)
        self.assertEqual(np.float32, module.vertex_dtype)
        RustGridBackend(module).calculate_surface_area(*_tetrahedron())
        self.assertEqual(np.float64, module.vertex_dtype)
        self.assertEqual(np.int32, module.face_dtype)

    @unittest.skipUnless(
        all(
            hasattr(_native_module(), name)
            for name in (
                "weld_vertices",
                "weld_vertices_by_tolerance",
                "analyze_mesh_topology",
                "calculate_surface_area",
                "outward_faces",
            )
        ),
        "Rust mesh operations are not built",
    )
    def test_native_mesh_operations_preserve_tetrahedron(self) -> None:
        """The native mesh operations must preserve a closed physical solid."""
        module = _native_module()
        vertices, faces = _tetrahedron()
        welded = module.weld_vertices(vertices, faces, 4)
        topology = module.analyze_mesh_topology(*welded, 1.0e-12, 1.0e-9)
        area = module.calculate_surface_area(*welded)
        np.testing.assert_array_equal(welded[1], module.outward_faces(*welded))
        self.assertEqual((True, True, True, 1), topology)
        self.assertAlmostEqual(2.3660254, area, places=6)

    @unittest.skipUnless(
        hasattr(_native_module(), "weld_vertices_by_tolerance"),
        "Rust tolerance welding is not built",
    )
    def test_native_tolerance_weld_crosses_rounding_boundary(self) -> None:
        """Tolerance welding must merge neighbors split by decimal bins."""
        vertices, faces = _duplicated_triangle()
        vertices[3, 0] = 0.000006
        vertices[0, 0] = 0.000004
        welded = _native_module().weld_vertices_by_tolerance(vertices, faces, 1.0e-5)
        self.assertEqual((3, 3), welded[0].shape)
        self.assertEqual((1, 3), welded[1].shape)

    @unittest.skipUnless(
        hasattr(_native_module(), "analyze_mesh_topology"),
        "Rust mesh topology is not built",
    )
    def test_native_topology_ignores_collapsed_validation_faces(self) -> None:
        """The old validated-solid result must survive zero-area VTK faces."""
        vertices, faces = _tetrahedron()
        collapsed = np.vstack((faces, [0, 0, 1])).astype(np.int32)
        result = _native_module().analyze_mesh_topology(vertices, collapsed, 1.0e-12, 1.0e-9)
        self.assertEqual((True, True, True, 1), result)


class _MeshBackendStub:
    def __init__(self, welded=None, topology=None, oriented=None, area=None) -> None:
        self.welded = welded
        self.topology = topology
        self.oriented = oriented
        self.area = area

    def weld_vertices(self, *_args):
        return self.welded

    def analyze_mesh_topology(self, *_args):
        return self.topology

    def outward_faces(self, *_args):
        return self.oriented

    def calculate_surface_area(self, *_args):
        return self.area


class _NativeMeshModuleStub:
    def weld_vertices(self, vertices, faces, _decimals):
        self.vertex_dtype = vertices.dtype
        self.face_dtype = faces.dtype
        return vertices, faces

    def weld_vertices_by_tolerance(self, vertices, faces, _tolerance):
        self.vertex_dtype = vertices.dtype
        self.face_dtype = faces.dtype
        return vertices, faces

    def calculate_surface_area(self, vertices, faces):
        self.vertex_dtype = vertices.dtype
        self.face_dtype = faces.dtype
        return 0.0


def _tetrahedron():
    vertices = np.asarray([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], dtype=np.float32)
    faces = np.asarray([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]], dtype=np.int32)
    return vertices, faces


def _duplicated_triangle():
    vertices = np.asarray(
        [[0, 0, 0], [1, 0, 0], [0, 1, 0], [0.00001, 0, 0]],
        dtype=np.float32,
    )
    faces = np.asarray([[0, 1, 2], [3, 1, 2]], dtype=np.int32)
    return vertices, faces
