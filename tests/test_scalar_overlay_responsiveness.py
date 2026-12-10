"""Scalar/section orchestration preserves responsiveness without a renderer."""
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
import pyvista as pv
import vtk
from ui_components.main_window_generation_mixin import MainWindowGenerationMixin
from ui_components.render_mixin import RenderMixin
from ui_components.appearance_section_mixin import AppearanceSectionMixin

@pytest.mark.parametrize("mode", ["gradient", "csa", "field"])
def test_scalar_values_are_prepared_outside_the_ui_thread(mode):
    host = MainWindowGenerationMixin()
    host.current_model = object()
    meshes = (object(), object())
    host._scalar_overlay_meshes = lambda: meshes
    host._record_scalar_overlay_step = Mock()
    host._start_background_task = Mock()
    host._prepare_scalar_overlay = Mock(return_value="prepared")
    host._commit_scalar_overlay_preparation = Mock()
    host._start_scalar_overlay_preparation(mode)
    host._prepare_scalar_overlay.assert_not_called()
    args = host._start_background_task.call_args.args
    assert args[2]() == "prepared"
    host._prepare_scalar_overlay.assert_called_once_with(mode, host.current_model, meshes)
    assert args[3] == host._commit_scalar_overlay_preparation
    host._selected_scalar_overlay_mode = lambda: mode
    host._queue_scalar_overlay_render = Mock()
    host._start_scalar_overlay_preparation = Mock()
    for cached in (False, True):
        host._scalar_overlay_cache_ready = lambda _: cached
        host._schedule_scalar_overlay_render()
    host._start_scalar_overlay_preparation.assert_called_once_with(mode)
    host._queue_scalar_overlay_render.assert_called_once_with()

def test_scalar_buttons_reuse_the_current_actor_when_safe():
    host = RenderMixin()
    host._mesh_for_display = lambda: "mesh"
    host._scalar_actor_update_available = lambda mesh: mesh == "mesh"
    host._scalar_overlay_enabled = lambda: True
    host._chunked_scalar_actor_update_available = lambda: False
    host._cached_gradient_values_for_vertices = lambda mesh: ("values", 0, 1)
    host._apply_scalar_actor_values = Mock(return_value=True)
    host.apply_render_settings = Mock()
    assert host._try_update_scalar_overlay()
    host._apply_scalar_actor_values.assert_called_once_with("values", 0, 1)
    host.apply_render_settings.assert_not_called()

def test_chunked_scalar_preparation_never_materializes_the_model():
    host = MainWindowGenerationMixin()
    class ChunkModel:
        def materialize(self):
            pytest.fail("Chunk scalar preparation must not join the complete model")
    model = ChunkModel()
    meshes = (object(), object())
    host._scalar_values_for_meshes = Mock(return_value="scalars")
    result = host._prepare_scalar_overlay("field", model, meshes)
    host._scalar_values_for_meshes.assert_called_once_with(meshes, "field")
    assert result == ("field", id(model), tuple(map(id, meshes)), "scalars")

def test_chunked_scalar_fallback_is_intercepted_before_materialization():
    host = RenderMixin()
    host.current_mode = "Normal"
    host.current_model = SimpleNamespace(mesh_chunks=(object(),))
    host.current_mesh_parts = (object(),)
    host.current_mesh = object()
    host._scalar_overlay_enabled = lambda: True
    host._physical_core_material_overlay_active = lambda: False
    host._ensure_render_viewport = Mock()
    host._current_material_render_color = lambda: "#ffffff"
    host._sync_material_color_controls = Mock()
    host.preview_hint = Mock()
    host._render_mesh_chunks = Mock()
    host._try_update_scalar_overlay = Mock(return_value=True)
    host._materialize_chunks_for_advanced_render = Mock(side_effect=AssertionError("Scalar chunks must render before materialization"))
    host.apply_render_settings(False)
    host._render_mesh_chunks.assert_called_once_with("#ffffff", False)
    host._try_update_scalar_overlay.assert_called_once_with()

def test_chunked_section_render_does_not_require_materialization():
    host = RenderMixin()
    host.section_enabled = True
    host.current_model = SimpleNamespace(mesh_chunks=(object(),))
    host.current_mesh_parts = (pv.Cube().triangulate(),)
    host._scalar_overlay_enabled = lambda: False
    assert host._chunked_render_allowed()
    host._prepare_chunked_scene = Mock()
    host._style_main_mesh_actor = Mock()
    host._apply_fast_section_plane = Mock()
    host._finish_render_view = Mock()
    host.plotter = SimpleNamespace(add=Mock())
    host._render_mesh_chunks("#ffffff", False)
    host._apply_fast_section_plane.assert_called_once_with(render=False)
    assert len(host.current_region_mesh_actors) == 1
    assert host.current_mesh_actor.GetMapper().GetStatic()

@pytest.mark.parametrize(("dragging", "cap_enabled"), [(False, False), (True, False), (True, True)])
def test_section_clipping_is_visible_before_area_calculation_starts(dragging, cap_enabled):
    host = RenderMixin()
    mapper = vtk.vtkPolyDataMapper()
    actor = vtk.vtkActor()
    actor.SetMapper(mapper)
    host.current_mesh_actor = actor
    host.section_enabled = True
    host.section_cap_enabled = cap_enabled
    host._section_interaction_active = dragging
    normal, origin = (0, 0, 1), (0, 0, 0)
    host._section_plane_definition = lambda: (normal, origin)
    calls = []
    host.plotter = SimpleNamespace(render=lambda: calls.append("render"))
    host._refresh_embedded_preview = lambda: calls.append("refresh")
    host._schedule_section_area_update = lambda *args: calls.append("area")
    assert host._apply_fast_section_plane()
    assert mapper.GetNumberOfClippingPlanes() == 1
    assert calls == (["render", "refresh"] if dragging and not cap_enabled else ["render", "refresh", "area"])
    assert actor.GetVisibility()

def test_section_area_uses_the_shared_background_worker():
    host = AppearanceSectionMixin()
    host.current_model = object()
    host._start_background_task = Mock(return_value=False)
    host._calculate_section_area = Mock(return_value="area")
    host._schedule_section_area_update((0, 0, 1), (0, 0, 0))
    host._calculate_section_area.assert_not_called()
    task = host._start_background_task.call_args.args[2]
    assert task() == "area"
    host._calculate_section_area.assert_called_once_with(host._pending_section_area_request)

def test_csa_uses_the_surface_section_area():
    host = RenderMixin()
    host._cross_section_mesh_with_quality = Mock(return_value=(SimpleNamespace(n_cells=2, area=3.25), True))
    host._csa_origin = lambda z: (0, 0, z)
    assert host._csa_area_at_z(0.5) == 3.25
    host._cross_section_mesh_with_quality.assert_called_once()
    normal, origin = host._cross_section_mesh_with_quality.call_args.args
    assert tuple(normal) == (0, 0, 1)
    assert origin == (0, 0, 0.5)

def test_section_slider_defers_area_until_interaction_finishes():
    host = AppearanceSectionMixin()
    host._pending_section_area_request = "old"
    host._apply_section_plane_now = Mock()
    host._on_section_slider_pressed()
    assert host._section_interaction_active
    assert host._pending_section_area_request is None
    host._apply_section_plane_now.assert_not_called()
    host._on_section_slider_released()
    assert not host._section_interaction_active
    host._apply_section_plane_now.assert_called_once_with()

def test_section_slider_keeps_live_full_mesh_clipping():
    host = AppearanceSectionMixin()
    host.current_mesh_actor = vtk.vtkActor()
    host._apply_section_plane_now = Mock()
    host._on_section_slider_pressed()
    host._render_section_from_timer()
    assert host.current_mesh_actor.GetVisibility()
    host._apply_section_plane_now.assert_called_once_with()
