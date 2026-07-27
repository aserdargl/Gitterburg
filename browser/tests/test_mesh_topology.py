from __future__ import annotations

import unittest

import numpy as np

from browser.api.mesh_topology import analyze_mesh_topology


class MeshTopologyTest(unittest.TestCase):
    """Protect topology-derived solid classification."""

    def test_closed_tetrahedron_is_a_solid(self) -> None:
        """A closed consistently oriented shell must bound a real volume."""
        topology = analyze_mesh_topology(_vertices(), _faces())
        self.assertTrue(topology.is_solid)
        self.assertEqual(1, topology.body_count)

    def test_multiple_closed_bodies_remain_real_solids(self) -> None:
        """Separated watertight bodies must remain valid multi-body geometry."""
        vertices = np.vstack((_vertices(), _vertices() + np.array([2, 0, 0])))
        faces = np.vstack((_faces(), _faces() + len(_vertices())))
        topology = analyze_mesh_topology(vertices, faces)
        self.assertTrue(topology.is_solid)
        self.assertEqual(2, topology.body_count)

    def test_open_surface_is_not_a_solid(self) -> None:
        """An open F=0-style surface must never be reported as a solid."""
        topology = analyze_mesh_topology(_vertices(), np.array([[0, 1, 2]]))
        self.assertFalse(topology.is_solid)
        self.assertFalse(topology.is_watertight)


def _vertices() -> np.ndarray:
    return np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], dtype=np.float64)


def _faces() -> np.ndarray:
    return np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]], dtype=np.int32)

