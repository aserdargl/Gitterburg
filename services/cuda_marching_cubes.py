from __future__ import annotations

from typing import Any

import numpy as np

from services.cuda_classic_marching_kernel import CUDA_CLASSIC_MARCHING_KERNEL
from services.cuda_classic_marching_lut import classic_marching_cases
from services.cuda_marching_cubes_constants import (
    CUDA_MARCHING_COUNT_KERNEL_NAME,
    CUDA_MARCHING_GENERATE_KERNEL_NAME,
    CUDA_MARCHING_MARK_EDGES_KERNEL_NAME,
    CUDA_MARCHING_MEMORY_RATIO,
    CUDA_MARCHING_THREADS_PER_BLOCK,
    CUDA_MARCHING_VERTEX_KERNEL_NAME,
)
from services.result import Result

_KERNELS: tuple[Any, Any, Any, Any] | None = None


def extract_cuda_isosurface(
    cupy: Any,
    signed: Any,
    origin: tuple[float, float, float],
    spacing: tuple[float, float, float],
) -> Result[tuple[np.ndarray, np.ndarray]]:
    """Extract an indexed mesh on CUDA and transfer only compact arrays."""
    try:
        return Result.ok(_extract(cupy, signed, origin, spacing))
    except Exception as error:
        return Result.fail(f"CUDA isosurface extraction failed: {error}")


def _extract(cupy, signed, origin, spacing):
    shape = tuple(map(int, signed.shape))
    table = cupy.asarray(classic_marching_cases())
    edge_offsets, vertex_count = _edge_layout(cupy, signed, shape)
    triangle_offsets, triangle_count = _triangle_layout(
        cupy, signed, table, shape,
    )
    _ensure_mesh_memory(cupy, vertex_count, triangle_count)
    return _generate_mesh(
        cupy, signed, table, edge_offsets, triangle_offsets,
        vertex_count, triangle_count, shape, origin, spacing,
    )


def _edge_layout(cupy, signed, shape):
    point_count = int(np.prod(shape, dtype=np.int64))
    flags = cupy.zeros(point_count * 3, dtype=cupy.uint8)
    mark_kernel = _kernels(cupy)[1]
    mark_kernel((_block_count(point_count),), (CUDA_MARCHING_THREADS_PER_BLOCK,), (
        signed, flags, *shape,
    ))
    offsets = cupy.cumsum(flags, dtype=cupy.int64) - flags
    return (flags, offsets), _layout_count(flags, offsets)


def _triangle_layout(cupy, signed, table, shape):
    cube_count = int(np.prod(np.subtract(shape, 1), dtype=np.int64))
    counts = cupy.empty(cube_count, dtype=cupy.int32)
    count_kernel = _kernels(cupy)[0]
    count_kernel((_block_count(cube_count),), (CUDA_MARCHING_THREADS_PER_BLOCK,), (
        signed, table, counts, *shape,
    ))
    offsets = cupy.cumsum(counts, dtype=cupy.int64) - counts
    return offsets, _layout_count(counts, offsets)


def _layout_count(counts, offsets) -> int:
    if not counts.size:
        return 0
    return int((offsets[-1] + counts[-1]).get())


def _generate_mesh(
    cupy, signed, table, edge_layout, triangle_offsets,
    vertex_count, triangle_count, shape, origin, spacing,
):
    if triangle_count == 0:
        return _empty_mesh()
    flags, edge_offsets = edge_layout
    vertices, faces = _allocate_mesh_arrays(
        cupy, vertex_count, triangle_count,
    )
    _generate_vertices(
        cupy, signed, flags, edge_offsets, vertices,
        shape, origin, spacing,
    )
    _generate_faces(
        cupy, signed, table, triangle_offsets, edge_offsets, faces, shape,
    )
    _validate_manifold_edges(cupy, faces)
    return cupy.asnumpy(vertices), cupy.asnumpy(faces)


def _allocate_mesh_arrays(cupy, vertex_count, triangle_count):
    return (
        cupy.empty((vertex_count, 3), dtype=cupy.float32),
        cupy.empty((triangle_count, 3), dtype=cupy.int32),
    )


def _generate_vertices(
    cupy, signed, flags, offsets, vertices, shape, origin, spacing,
):
    edge_count = flags.size
    arguments = (
        signed, flags, offsets, vertices, *shape,
        *map(np.float32, (*origin, *spacing)),
    )
    _kernels(cupy)[2](
        (_block_count(edge_count),),
        (CUDA_MARCHING_THREADS_PER_BLOCK,),
        arguments,
    )


def _generate_faces(
    cupy, signed, table, triangle_offsets, edge_offsets, faces, shape,
):
    cube_count = int(np.prod(np.subtract(shape, 1), dtype=np.int64))
    arguments = (
        signed, table, triangle_offsets, edge_offsets, faces, *shape,
    )
    _kernels(cupy)[3](
        (_block_count(cube_count),),
        (CUDA_MARCHING_THREADS_PER_BLOCK,),
        arguments,
    )


def _kernels(cupy):
    global _KERNELS
    if _KERNELS is None:
        module = cupy.RawModule(code=CUDA_CLASSIC_MARCHING_KERNEL)
        _KERNELS = tuple(module.get_function(name) for name in (
            CUDA_MARCHING_COUNT_KERNEL_NAME,
            CUDA_MARCHING_MARK_EDGES_KERNEL_NAME,
            CUDA_MARCHING_VERTEX_KERNEL_NAME,
            CUDA_MARCHING_GENERATE_KERNEL_NAME,
        ))
    return _KERNELS


def _ensure_mesh_memory(cupy, vertex_count, triangle_count) -> None:
    required = (vertex_count + triangle_count) * 3 * 4
    free_bytes, _ = cupy.cuda.runtime.memGetInfo()
    if required > free_bytes * CUDA_MARCHING_MEMORY_RATIO:
        raise MemoryError(f"mesh requires {required / 2**30:.2f} GiB VRAM")


def _validate_manifold_edges(cupy, faces) -> None:
    edges = cupy.concatenate(
        (faces[:, (0, 1)], faces[:, (1, 2)], faces[:, (2, 0)]),
    )
    low = cupy.minimum(edges[:, 0], edges[:, 1]).astype(cupy.uint64)
    high = cupy.maximum(edges[:, 0], edges[:, 1]).astype(cupy.uint64)
    encoded = (low << cupy.uint64(32)) | high
    _values, counts = cupy.unique(encoded, return_counts=True)
    if counts.size and int(cupy.max(counts).get()) > 2:
        raise ValueError("GPU isosurface contains non-manifold edges")


def _block_count(item_count: int) -> int:
    return (
        item_count + CUDA_MARCHING_THREADS_PER_BLOCK - 1
    ) // CUDA_MARCHING_THREADS_PER_BLOCK


def _empty_mesh() -> tuple[np.ndarray, np.ndarray]:
    return np.empty((0, 3), np.float32), np.empty((0, 3), np.int32)
