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
    generation = (ROOT / "services/model_generation_result.py").read_text()
    renderer = (ROOT / "ui_components/main_window_generation_mixin.py").read_text()
    texture = (ROOT / "ui_components/main_window_geometry_project_mixin.py").read_text()
    assert "prepare_model_viewport_proxy" not in generation
    assert "prepare_model_viewport_proxy" not in renderer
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
    assert "_reduce_texture_result" not in texture
    assert "safe_qem_decimate" not in texture
