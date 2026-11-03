from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REMOVED_LOD_FILES = (
    "services/viewport_mesh_proxy.py",
    "services/viewport_mesh_proxy_constants.py",
    "services/viewport_mesh_reducer.py",
    "services/viewport_signed_field_lod.py",
    "services/streamed_viewport_field.py",
    "services/preview_model_compactor.py",
    "services/texture/safe_qem_decimation.py",
)


def test_removed_lod_sources_do_not_return() -> None:
    """LOD sources and their fallback paths must remain absent."""
    for relative_path in REMOVED_LOD_FILES:
        assert not (ROOT / relative_path).exists()


def test_generation_and_renderer_use_exact_mesh_parts() -> None:
    """Generation and rendering must not create a reduced display mesh."""
    import numpy as np
    from types import SimpleNamespace
    from services.mesh_chunk import MeshChunk
    from ui_components.main_window_generation_mixin import MainWindowGenerationMixin
    vertices = np.array([[0., 0., 0.], [1., 0., 0.], [0., 1., 0.]], dtype=np.float32)
    faces = np.array([[0, 1, 2]], dtype=np.int32)
    model = SimpleNamespace(mesh_chunks=(MeshChunk(vertices, faces),), volume_mesh=None)
    host = MainWindowGenerationMixin()
    host._build_pyvista_mesh(model)
    np.testing.assert_array_equal(host.current_mesh.points, vertices)
    np.testing.assert_array_equal(host.current_mesh.regular_faces, faces)
    assert model.mesh_chunks[0].faces is faces
    from unittest.mock import patch
    from services import model_generation_result as result_module
    from test_region_project_mesh_generation import _minimal_model
    from services.result import Result

    exact = _minimal_model()
    exact.vertices, exact.faces = vertices, faces
    with patch.object(result_module, "generate_model", return_value=exact), patch.object(result_module, "_attach_volume_mesh", return_value=Result.ok(exact)):
        result = result_module.generate_model_result("Normal", {}, 9, None, None, False)
    assert result.is_success, result.error
    np.testing.assert_array_equal(result.value.vertices, vertices)
    np.testing.assert_array_equal(result.value.faces, faces)
    from ui_components.main_window_geometry_project_mixin import MainWindowGeometryProjectMixin
    texture_host = MainWindowGeometryProjectMixin()
    texture_host._selected_texture_operation = lambda: "equation"
    texture_host._texture_equation_options = lambda: {}
    with patch("services.texture.equation_displacement.apply_equation_displacement", return_value=Result.ok(exact)) as displace:
        assert texture_host._displaced_texture_mesh(model, {0}) is exact
    displace.assert_called_once_with(model, {0})
