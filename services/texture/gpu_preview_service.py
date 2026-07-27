"""VTK OpenGL integration for real-time Texture Studio previews."""

from __future__ import annotations

import numpy as np

from services.result import Result
from services.texture.gpu_preview_constants import (
    GPU_DIRECTION_IDS,
    GPU_PROJECTION_IDS,
    GPU_SUPPORTED_OPERATIONS,
    GPU_TEXTURE_IDS,
    GPU_TEXTURE_NORMAL_ARRAY,
    GPU_TEXTURE_NORMAL_ATTRIBUTE,
    GPU_TEXTURE_WEIGHT_ARRAY,
    GPU_TEXTURE_WEIGHT_ATTRIBUTE,
    GPU_UNSUPPORTED_TEXTURE_TYPES,
    VTK_POINT_NORMALS_ARRAY,
)
from services.texture.gpu_preview_shader import (
    GPU_FRAGMENT_NORMAL_DECLARATIONS,
    GPU_FRAGMENT_NORMAL_IMPLEMENTATION,
    GPU_VERTEX_DECLARATIONS,
    GPU_VERTEX_IMPLEMENTATION,
)
from services.texture.mask_falloff import selected_vertex_weights


def supports_gpu_texture_preview(operation: str, options: dict) -> bool:
    """Return whether the active texture can be represented by the GPU shader."""
    texture_type = options.get("texture_type", "")
    return operation in GPU_SUPPORTED_OPERATIONS and texture_type not in GPU_UNSUPPORTED_TEXTURE_TYPES and texture_type in GPU_TEXTURE_IDS


def prepare_gpu_texture_mesh(mesh, selected_faces, mask_rings: int) -> Result:
    """Attach the point-weight attribute consumed by the vertex shader."""
    try:
        point_weights = _gpu_preview_weights(mesh, selected_faces, mask_rings)
        mesh.point_data[GPU_TEXTURE_WEIGHT_ARRAY] = point_weights
        mesh.point_data[GPU_TEXTURE_NORMAL_ARRAY] = _gpu_preview_normals(mesh)
        return Result.ok(mesh)
    except (RuntimeError, ValueError) as error:
        return Result.fail(str(error))


def _gpu_preview_weights(mesh, selected_faces, mask_rings: int) -> np.ndarray:
    """Return a fast whole-object mask or a boundary-safe partial mask."""
    selected = set(selected_faces)
    if _is_full_selection(mesh, selected):
        return np.ones(mesh.n_points, dtype=np.float32)
    vertices, weights = selected_vertex_weights(mesh, selected, mask_rings, True)
    point_weights = np.zeros(mesh.n_points, dtype=np.float32)
    point_weights[vertices] = weights
    return point_weights


def _is_full_selection(mesh, selected: set[int]) -> bool:
    """Return whether every mesh face is selected exactly once."""
    return bool(selected) and len(selected) == mesh.n_cells and min(selected) == 0 and max(selected) == mesh.n_cells - 1


def _gpu_preview_normals(mesh) -> np.ndarray:
    """Reuse existing point normals before requesting a topology pass."""
    existing = mesh.point_data.get(VTK_POINT_NORMALS_ARRAY)
    if existing is not None and len(existing) == mesh.n_points:
        return np.asarray(existing, dtype=np.float32)
    computed = mesh.compute_normals(point_normals=True, cell_normals=False)
    return np.asarray(computed.point_data[VTK_POINT_NORMALS_ARRAY], dtype=np.float32)


def configure_gpu_texture_actor(actor, options: dict, bounds) -> Result:
    """Install or update the VTK vertex shader on one preview actor."""
    try:
        mapper = _ensure_gpu_mapper(actor)
        _map_weight_attribute(mapper)
        shader = actor.GetShaderProperty()
        if shader.GetNumberOfShaderReplacements() == 0:
            _install_shader(shader)
        _update_uniforms(shader.GetVertexCustomUniforms(), options, bounds)
        mapper.Modified()
        return Result.ok(True)
    except (AttributeError, RuntimeError, ValueError) as error:
        return Result.fail(str(error))


def _ensure_gpu_mapper(actor):
    """Return an OpenGL mapper capable of custom vertex attributes."""
    import vtk

    mapper = actor.GetMapper()
    if hasattr(mapper, "MapDataArrayToVertexAttribute"):
        return mapper
    gpu_mapper = vtk.vtkOpenGLPolyDataMapper()
    gpu_mapper.SetInputData(mapper.GetInput())
    actor.SetMapper(gpu_mapper)
    return gpu_mapper


def update_gpu_texture_mask(actor, mesh, selected_faces, mask_rings: int) -> Result:
    """Refresh shader mask data on both the editable mesh and mapper input."""
    prepared = prepare_gpu_texture_mesh(mesh, selected_faces, mask_rings)
    if not prepared.is_success:
        return prepared
    try:
        _replace_mapper_weight_array(actor.GetMapper(), prepared.value.point_data[GPU_TEXTURE_WEIGHT_ARRAY])
        return Result.ok(True)
    except (AttributeError, RuntimeError, ValueError) as error:
        return Result.fail(str(error))


def _map_weight_attribute(mapper) -> None:
    import vtk

    mapper.MapDataArrayToVertexAttribute(
        GPU_TEXTURE_WEIGHT_ATTRIBUTE,
        GPU_TEXTURE_WEIGHT_ARRAY,
        vtk.vtkDataObject.FIELD_ASSOCIATION_POINTS,
        -1,
    )
    mapper.MapDataArrayToVertexAttribute(
        GPU_TEXTURE_NORMAL_ATTRIBUTE,
        GPU_TEXTURE_NORMAL_ARRAY,
        vtk.vtkDataObject.FIELD_ASSOCIATION_POINTS,
        -1,
    )


def _replace_mapper_weight_array(mapper, values) -> None:
    from vtk.util.numpy_support import numpy_to_vtk

    array = numpy_to_vtk(np.asarray(values, dtype=np.float32), deep=True)
    array.SetName(GPU_TEXTURE_WEIGHT_ARRAY)
    point_data = mapper.GetInput().GetPointData()
    point_data.RemoveArray(GPU_TEXTURE_WEIGHT_ARRAY)
    point_data.AddArray(array)
    mapper.GetInput().Modified()
    mapper.Modified()


def _install_shader(shader) -> None:
    shader.ClearAllShaderReplacements()
    shader.AddVertexShaderReplacement("//VTK::PositionVC::Dec", True, GPU_VERTEX_DECLARATIONS, False)
    shader.AddVertexShaderReplacement("//VTK::PositionVC::Impl", True, GPU_VERTEX_IMPLEMENTATION, False)
    shader.AddFragmentShaderReplacement("//VTK::Normal::Dec", True, GPU_FRAGMENT_NORMAL_DECLARATIONS, False)
    shader.AddFragmentShaderReplacement("//VTK::Normal::Impl", True, GPU_FRAGMENT_NORMAL_IMPLEMENTATION, False)


def _update_uniforms(uniforms, options: dict, bounds) -> None:
    minimum = (float(bounds[0]), float(bounds[2]), float(bounds[4]))
    maximum = (float(bounds[1]), float(bounds[3]), float(bounds[5]))
    uniforms.SetUniformi("gbTextureType", GPU_TEXTURE_IDS[options["texture_type"]])
    uniforms.SetUniformi("gbProjection", GPU_PROJECTION_IDS.get(options.get("proj_mode"), 0))
    uniforms.SetUniformi("gbDirection", GPU_DIRECTION_IDS.get(options.get("direction"), 0))
    uniforms.SetUniformf("gbDepth", float(options.get("strength", 0.2)))
    uniforms.SetUniformf("gbPatternScale", float(options.get("scale", 3.0)))
    _update_mapping_uniforms(uniforms, options)
    uniforms.SetUniform3f("gbBoundsMin", minimum)
    uniforms.SetUniform3f("gbBoundsMax", maximum)
    uniforms.SetUniform3f("gbCenter", tuple((a + b) * 0.5 for a, b in zip(minimum, maximum)))


def _update_mapping_uniforms(uniforms, options: dict) -> None:
    uniforms.SetUniformf("gbScaleU", float(options.get("scale_u", 1.0)))
    uniforms.SetUniformf("gbScaleV", float(options.get("scale_v", 1.0)))
    uniforms.SetUniformf("gbOffsetU", float(options.get("offset_u", 0.0)))
    uniforms.SetUniformf("gbOffsetV", float(options.get("offset_v", 0.0)))
    uniforms.SetUniformf("gbRotation", float(options.get("rotation_degrees", 0.0)))
    uniforms.SetUniformf("gbTransition", float(options.get("transition_smoothing", 0.5)))
