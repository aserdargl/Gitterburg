"""Tests for sharp-edge-aware Texture Studio feature selection."""

import importlib
import unittest
from unittest.mock import patch

import numpy as np

from core.acceleration_settings import set_rust_acceleration_enabled
from core.rust_backend import RustGridBackend
from services.texture import feature_surface
from services.texture.feature_surface import select_feature_surface


class _Mesh:
    points = np.array(((0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (1, 0, 1)), dtype=float)
    regular_faces = np.array(((0, 1, 2), (0, 2, 3), (2, 1, 4)), dtype=int)


class TextureFeatureSurfaceTest(unittest.TestCase):
    """Ensure Feature selection stops at a sharp roof-to-wall edge."""

    def tearDown(self) -> None:
        """Restore the default disabled acceleration state."""
        set_rust_acceleration_enabled(False)

    def test_selects_coplanar_roof_triangles_without_crossing_sharp_edge(self) -> None:
        """A 45 degree threshold must stop before the perpendicular wall."""
        self.assertEqual({0, 1}, select_feature_surface(_Mesh(), 0, 45))

    def test_crosses_edge_when_the_threshold_allows_it(self) -> None:
        """An obtuse threshold must include the neighboring wall triangle."""
        self.assertEqual({0, 1, 2}, select_feature_surface(_Mesh(), 0, 95))

    def test_native_selection_bypasses_python_adjacency_loop(self) -> None:
        """A native result must prevent the old interpreted graph path."""
        backend = _FeatureBackend(np.array([0, 1], dtype=np.int64))
        with patch.object(feature_surface, "_RUST_FEATURE_BACKEND", backend):
            with patch.object(feature_surface, "_face_adjacency", side_effect=AssertionError("old path restored")):
                selected = select_feature_surface(_Mesh(), 0, 45)
        self.assertEqual({0, 1}, selected)

    def test_native_selection_matches_established_feature_boundary(self) -> None:
        """The installed native graph traversal must preserve selected faces."""
        try:
            module = importlib.import_module("gitterburg_accel")
        except ImportError:
            self.skipTest("Rust acceleration module is not installed.")
        set_rust_acceleration_enabled(True)
        faces = np.asarray(_Mesh.regular_faces, dtype=np.int32)
        normals = feature_surface._face_normals(_Mesh.points, faces)
        selected = RustGridBackend(module).select_smooth_faces(faces, normals, 0, np.cos(np.deg2rad(45)))
        self.assertEqual({0, 1}, set(int(index) for index in selected))


class _FeatureBackend:
    def __init__(self, result) -> None:
        self._result = result

    def select_smooth_faces(self, *_args):
        return self._result
