from __future__ import annotations

import unittest

import numpy as np

from services.tetrahedral_section_mesh import tetrahedral_section_edges
from ui_components.render_mixin import RenderMixin


class TetrahedralSectionMeshTest(unittest.TestCase):
    """Protect visible cut-cell evidence for tetrahedral volume sections."""

    def test_midplane_section_contains_real_tetrahedral_edges(self) -> None:
        try:
            import pyvista as pv
        except Exception as exc:
            self.skipTest(f"pyvista is unavailable: {exc}")
        mesh = pv.UnstructuredGrid(
            np.asarray([4, 0, 1, 2, 3]),
            np.asarray([10], dtype=np.uint8),
            np.asarray([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], dtype=float),
        )

        result = tetrahedral_section_edges(mesh, (0, 0, 1), (0, 0, 0.25))

        self.assertTrue(result.is_success)
        self.assertGreater(result.value.n_cells, 0)

    def test_solid_section_always_uses_cut_edges(self) -> None:
        probe = _SectionRenderProbe()
        probe.section_enabled = True
        probe._sync_solid_volume_section()

        self.assertEqual(["edges"], probe.synced)


class _SectionRenderProbe(RenderMixin):
    def __init__(self) -> None:
        self.synced: list[str] = []

    def _clear_volume_section_edges_actor(self) -> None:
        pass

    def _section_plane_definition(self):
        return (0, 0, 1), (0, 0, 0.5)

    def _sync_volume_section_edges_actor(self, _normal, _origin) -> None:
        self.synced.append("edges")


if __name__ == "__main__":
    unittest.main()
