from __future__ import annotations

import unittest

import numpy as np
import pyvista as pv
import vtk

from ui_components.render_camera_scene_mixin import RenderCameraSceneMixin
from ui_components.render_style_constants import TETRA_VOLUME_DEFAULT_COLOR


class TetraVolumeMaterialColorTest(unittest.TestCase):
    """Protect uniform material colors on tetrahedral volume actors."""

    def test_user_color_replaces_default_red_without_scalar_blending(self) -> None:
        solid = _tetrahedral_mesh(pv)
        probe = _VolumeRenderProbe(vtk, solid)

        probe._add_solid_volume_actor(solid, "#3B5323")
        self.assertEqual(_rgb(TETRA_VOLUME_DEFAULT_COLOR), probe.actor_color)

        probe.current_color = "#2563EB"
        probe._add_solid_volume_actor(solid, probe.current_color)

        self.assertEqual(0, probe.current_mesh_actor.GetMapper().GetScalarVisibility())
        self.assertEqual(_rgb("#2563EB"), probe.actor_color)


class _VolumeRenderProbe(RenderCameraSceneMixin):
    def __init__(self, vtk, solid) -> None:
        self.current_solid_mesh = solid
        self.current_color = "#3B5323"
        self.plotter = type("Plotter", (), {"renderer": vtk.vtkRenderer()})()
        self.synced_colors: list[str] = []

    @property
    def actor_color(self) -> tuple[float, float, float]:
        """Return the active volume actor color."""
        return tuple(round(value, 6) for value in self.current_mesh_actor.GetProperty().GetColor())

    def _style_main_mesh_actor(self, _actor) -> None:
        pass

    def _sync_material_color_controls(self, color: str) -> None:
        self.synced_colors.append(color)


def _tetrahedral_mesh(pyvista):
    cells = np.asarray([4, 0, 1, 2, 3])
    types = np.asarray([10], dtype=np.uint8)
    points = np.asarray([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], dtype=float)
    mesh = pyvista.UnstructuredGrid(cells, types, points)
    mesh.cell_data["warning_scalar"] = np.asarray([1.0])
    return mesh


def _rgb(color: str) -> tuple[float, float, float]:
    raw = color.lstrip("#")
    return tuple(round(int(raw[index:index + 2], 16) / 255.0, 6) for index in (0, 2, 4))


if __name__ == "__main__":
    unittest.main()
