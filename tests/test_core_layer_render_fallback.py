from __future__ import annotations

import importlib
import unittest
from types import SimpleNamespace

import numpy as np

from services.model_service_constants import (
    CORE_LAYER_CENTER_X_KEY,
    CORE_LAYER_CENTER_Y_KEY,
    CORE_LAYER_CENTER_Z_KEY,
    CORE_LAYER_BOX_SHELL,
    CORE_LAYER_HEIGHT_KEY,
    CORE_LAYER_LENGTH_X_KEY,
    CORE_LAYER_SUBTRACT_CENTER_X_KEY,
    CORE_LAYER_SUBTRACT_CENTER_Y_KEY,
    CORE_LAYER_SUBTRACT_CENTER_Z_KEY,
    CORE_LAYER_SUBTRACT_ENABLED_KEY,
    CORE_LAYER_SUBTRACT_HEIGHT_KEY,
    CORE_LAYER_SUBTRACT_LENGTH_X_KEY,
    CORE_LAYER_VOLUME_CYLINDER,
    CORE_LAYER_VOLUME_SHAPE_KEY,
    CORE_LAYER_VOLUME_SPHERE,
    CORE_LAYER_SUBTRACT_WIDTH_Y_KEY,
    CORE_LAYER_WIDTH_Y_KEY,
)
from ui_components.render_scalar_mixin import RenderScalarMixin, _physical_core_overlay_colors


class CoreLayerRenderFallbackTest(unittest.TestCase):
    """Regression checks for Core Layers render fallback coloring."""

    def test_physical_core_material_overlay_blocks_scalar_actor_bypass(self) -> None:
        """Physical material colors take priority even when a model has mesh chunks."""
        from ui_components.render_mixin import RenderMixin

        renderer = RenderMixin()
        renderer.current_model = SimpleNamespace(
            overlay_info={"mode": "Core Layers", "axis": CORE_LAYER_BOX_SHELL,
                          "structures": [_outer_structure(), _inner_structure()]},
            wall_layer_parts={"outer": object()}, mesh_chunks=(),
        )
        renderer.current_mesh_parts = []
        renderer.field_view_enabled = True
        self.assertTrue(renderer._physical_core_material_overlay_active())
        self.assertFalse(renderer._add_wall_layer_actor_meshes())
        self.assertFalse(renderer._chunked_scalar_render_required())

        mesh_data = _two_face_mesh_data()
        import vedo
        mesh = vedo.Mesh(mesh_data)
        self.assertTrue(renderer._apply_sequential_structure_cell_colors(mesh, mesh_data))
        np.testing.assert_array_equal(_cell_rgba(mesh)[:, :3], [[255, 128, 0], [0, 0, 255]])

        renderer.current_model.mesh_chunks = (object(), object())
        renderer.current_mesh_parts = [mesh_data, mesh_data.copy()]
        self.assertFalse(renderer._chunked_scalar_render_required(),
                         "Chunked scalar rendering bypasses physical Core Layers material colors")

    def test_wall_layer_mesh_uses_physical_core_material_colors(self) -> None:
        """Wall-layer coating actors must not keep the hard-coded outer color."""
        vedo = importlib.import_module("vedo")
        mesh_data = _two_face_mesh_data()
        mesh = vedo.Mesh(mesh_data, c="#3A6DB5", alpha=1.0)
        renderer = _ScalarRenderer([_outer_structure(), _inner_structure()])

        self.assertTrue(renderer._apply_physical_core_material_colors(mesh, mesh_data))

        colors = _cell_rgba(mesh)
        np.testing.assert_array_equal(colors[0, :3], np.asarray([255, 128, 0], dtype=np.uint8))
        np.testing.assert_array_equal(colors[1, :3], np.asarray([0, 0, 255], dtype=np.uint8))

    def test_coating_faces_use_structure_material_color(self) -> None:
        """Physical Core Layer coating faces must use their structure material color."""
        colors = _physical_core_overlay_colors(
            _FakePv(),
            _structures(),
            np.asarray([[2.0, 5.0, 5.0], [25.0, 5.0, 5.0], [5.0, 5.0, 5.0]], dtype=np.float32),
            (0.0, 20.0, 0.0, 20.0, 0.0, 10.0),
            3,
        )

        np.testing.assert_array_equal(colors[0, :3], np.asarray([255, 0, 0], dtype=np.uint8))
        np.testing.assert_array_equal(colors[1, :3], np.asarray([0, 0, 255], dtype=np.uint8))
        np.testing.assert_array_equal(colors[2, :3], np.asarray([0, 0, 255], dtype=np.uint8))

    def test_inner_box_color_overrides_outer_box_on_cut_faces(self) -> None:
        """Overlapping Core Layer boxes must show the inner material color."""
        colors = _physical_core_overlay_colors(
            _FakePv(),
            [_outer_structure(), _inner_structure()],
            np.asarray([[0.0, 0.0, 4.5], [4.5, 4.5, 4.5]], dtype=np.float32),
            (-5.0, 5.0, -5.0, 5.0, -5.0, 5.0),
            2,
        )

        np.testing.assert_array_equal(colors[0, :3], np.asarray([255, 128, 0], dtype=np.uint8))
        np.testing.assert_array_equal(colors[1, :3], np.asarray([0, 0, 255], dtype=np.uint8))

    def test_inner_box_color_survives_top_boundary_render_tolerance(self) -> None:
        """Top cut faces must not fall back to the outer color at box boundaries."""
        colors = _physical_core_overlay_colors(
            _FakePv(),
            [_outer_structure(), _inner_structure()],
            np.asarray([[0.0, 0.0, 5.0005]], dtype=np.float32),
            (-5.0, 5.0, -5.0, 5.0, -5.0, 5.0),
            1,
        )

        np.testing.assert_array_equal(colors[0, :3], np.asarray([255, 128, 0], dtype=np.uint8))

    def test_fusion_sequence_color_keeps_structure_two_over_structure_one(self) -> None:
        """Fusion overlap must follow S1-to-S2 order instead of smaller-volume priority."""
        colors = _physical_core_overlay_colors(
            _FakePv(), [_volume_structure("#FF0000", 0.0, 4.0), _volume_structure("#0000FF", 1.0, 10.0)],
            np.asarray([[0.0, 0.0, 0.0]], dtype=np.float32), (-5.0, 6.0, -5.0, 5.0, -5.0, 5.0), 1,
            fusion_sequence=True,
        )

        np.testing.assert_array_equal(colors[0, :3], np.asarray([0, 0, 255], dtype=np.uint8))

    def test_round_core_shapes_color_with_their_own_masks(self) -> None:
        """Cylinder and sphere overlays must not use the old box-only mask."""
        colors = _physical_core_overlay_colors(
            _FakePv(),
            [_round_structure("#0000FF", CORE_LAYER_VOLUME_CYLINDER, 10.0), _round_structure("#FF8000", CORE_LAYER_VOLUME_SPHERE, 4.0)],
            np.asarray([[0.0, 0.0, 0.0], [3.0, 0.0, 0.0], [0.0, 0.0, 5.0]], dtype=np.float32),
            (-6.0, 6.0, -6.0, 6.0, -6.0, 6.0),
            3,
        )

        np.testing.assert_array_equal(colors[0, :3], np.asarray([255, 128, 0], dtype=np.uint8))
        np.testing.assert_array_equal(colors[1, :3], np.asarray([0, 0, 255], dtype=np.uint8))
        np.testing.assert_array_equal(colors[2, :3], np.asarray([255, 128, 0], dtype=np.uint8))


def _structures() -> list[dict[str, object]]:
    return [
        _structure("#FF0000", 5.0, 5.0, 5.0, 10.0, True),
        _structure("#0000FF", 20.0, 5.0, 5.0, 20.0, False),
    ]


def _structure(color: str, cx: float, cy: float, cz: float, lx: float, subtract: bool) -> dict[str, object]:
    return {
        "color": color,
        CORE_LAYER_CENTER_X_KEY: cx,
        CORE_LAYER_CENTER_Y_KEY: cy,
        CORE_LAYER_CENTER_Z_KEY: cz,
        CORE_LAYER_LENGTH_X_KEY: lx,
        CORE_LAYER_WIDTH_Y_KEY: 10.0,
        CORE_LAYER_HEIGHT_KEY: 10.0,
        CORE_LAYER_SUBTRACT_ENABLED_KEY: subtract,
        CORE_LAYER_SUBTRACT_CENTER_X_KEY: 5.0,
        CORE_LAYER_SUBTRACT_CENTER_Y_KEY: 5.0,
        CORE_LAYER_SUBTRACT_CENTER_Z_KEY: 5.0,
        CORE_LAYER_SUBTRACT_LENGTH_X_KEY: 2.0,
        CORE_LAYER_SUBTRACT_WIDTH_Y_KEY: 2.0,
        CORE_LAYER_SUBTRACT_HEIGHT_KEY: 2.0,
    }


def _outer_structure() -> dict[str, object]:
    return _volume_structure("#0000FF", 0.0, 10.0)


def _inner_structure() -> dict[str, object]:
    return _volume_structure("#FF8000", 0.0, 5.0, 10.0)


def _volume_structure(color: str, center: float, size: float, height: float | None = None) -> dict[str, object]:
    height = size if height is None else height
    return {
        "color": color,
        CORE_LAYER_CENTER_X_KEY: center,
        CORE_LAYER_CENTER_Y_KEY: center,
        CORE_LAYER_CENTER_Z_KEY: center,
        CORE_LAYER_LENGTH_X_KEY: size,
        CORE_LAYER_WIDTH_Y_KEY: size,
        CORE_LAYER_HEIGHT_KEY: height,
    }


def _round_structure(color: str, shape: str, diameter: float) -> dict[str, object]:
    structure = _volume_structure(color, 0.0, diameter, 8.0)
    structure[CORE_LAYER_VOLUME_SHAPE_KEY] = shape
    return structure


class _FakePv:
    def Color(self, value):
        return _FakeColor(value)


class _FakeColor:
    def __init__(self, value: str) -> None:
        raw = value.strip().lstrip("#")
        self.float_rgb = tuple(int(raw[index:index + 2], 16) / 255.0 for index in range(0, 6, 2))


class _ScalarRenderer(RenderScalarMixin):
    def __init__(self, structures: list[dict[str, object]]) -> None:
        self.current_model = SimpleNamespace(
            overlay_info={"mode": "Core Layers", "axis": CORE_LAYER_BOX_SHELL, "structures": structures}
        )


def _two_face_mesh_data():
    import pyvista as pv

    points = np.asarray(
        [[0, 0, 0], [0, 1, 0], [1, -1, 0], [4, 4, 0], [4, 5, 0], [5, 4, 0]],
        dtype=float,
    )
    faces = np.asarray([[3, 0, 1, 2], [3, 3, 4, 5]], dtype=np.int64)
    return pv.PolyData(points, faces.flatten())


def _cell_rgba(mesh) -> np.ndarray:
    from vtk.util.numpy_support import vtk_to_numpy

    data = mesh.actor.GetMapper().GetInput()
    return vtk_to_numpy(data.GetCellData().GetScalars())


if __name__ == "__main__":
    unittest.main()
