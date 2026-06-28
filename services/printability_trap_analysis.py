from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from services.printability_constants import (
    TRAP_ANALYSIS_MIN_COMPONENT_FACES,
    TRAP_ANALYSIS_NON_WATERTIGHT_WARNING,
)
from services.result import Result


@dataclass(frozen=True)
class TrapCavity:
    """Closed internal surface that can trap resin or powder."""

    voxel_count: int
    volume_mm3: float
    center_mm: tuple[float, float, float]


@dataclass(frozen=True)
class TrapOverlayMesh:
    """Mesh used to color trapped internal surfaces in the preview."""

    vertices: np.ndarray
    faces: np.ndarray


@dataclass(frozen=True)
class TrapAnalysisReport:
    """Printability trap analysis summary."""

    cavities: tuple[TrapCavity, ...]
    overlay_mesh: TrapOverlayMesh | None
    voxel_size_mm: float
    is_watertight: bool
    warning: str | None

    @property
    def total_volume_mm3(self) -> float:
        return sum(cavity.volume_mm3 for cavity in self.cavities)


def analyze_trapped_material(vertices: np.ndarray, faces: np.ndarray) -> Result[TrapAnalysisReport]:
    """Find sealed internal voids that trap resin or powder.

    Algorithm — connected-component analysis with STL sign convention:

    1. Split mesh into edge-connected surface components.
    2. The component with the largest |signed volume| is the outer shell.
    3. A remaining component is a *sealed void* if and only if:
         a. It forms a closed (watertight) surface.
         b. Its signed volume is NEGATIVE — meaning its face normals point into
            the void (reversed winding), which is the STL convention for hollow
            regions.  Solid structural elements (gyroid lattices, ribs, bosses)
            have positive signed volume and are therefore NOT flagged.
         c. Its geometric centre lies inside the outer shell.

    This avoids the false-positive that the voxelisation approach produces on
    complex geometries such as gyroids, where parity-based point-in-mesh tests
    are unreliable near thin, intricate surfaces.
    """
    verts = np.asarray(vertices, dtype=float)
    tris = np.asarray(faces, dtype=np.int64)
    if verts.ndim != 2 or verts.shape[1] != 3 or len(verts) == 0:
        return Result.fail("Mesh vertices are not valid 3D points.")
    if tris.ndim != 2 or tris.shape[1] != 3 or len(tris) == 0:
        return Result.fail("Mesh faces are not valid triangles.")
    return _analyze(verts, tris)


def _analyze(vertices: np.ndarray, faces: np.ndarray) -> Result[TrapAnalysisReport]:
    import pyvista as pv

    components = _mesh_components(vertices, faces)
    is_watertight = all(c.is_closed for c in components)
    warning = None if is_watertight else TRAP_ANALYSIS_NON_WATERTIGHT_WARNING

    if len(components) <= 1:
        return Result.ok(TrapAnalysisReport((), None, 0.0, is_watertight, warning))

    outer = _outer_component(components)
    outer_pd = _polydata(outer.vertices, outer.faces, pv)
    voids = tuple(c for c in components if _is_sealed_void(c, outer, outer_pd, pv))

    overlay = _overlay_mesh(voids)
    cavities = tuple(_trap_cavity(c) for c in voids)
    return Result.ok(TrapAnalysisReport(cavities, overlay, 0.0, is_watertight, warning))


# ---------------------------------------------------------------------------
# Sealed-void classification
# ---------------------------------------------------------------------------

def _is_sealed_void(component: _MeshComponent, outer: _MeshComponent, outer_pd, pv) -> bool:
    if component is outer:
        return False
    if len(component.faces) < TRAP_ANALYSIS_MIN_COMPONENT_FACES:
        return False
    if not component.is_closed:
        return False
    # Negative signed volume → face normals point INTO the void (STL hollow convention).
    # Positive signed volume → solid structural element (gyroid, rib, boss …) → not a trap.
    if component.volume_mm3 >= 0.0:
        return False
    return _point_inside(component.center_mm, outer_pd, pv)


def _point_inside(point: tuple[float, float, float], polydata, pv) -> bool:
    cloud = pv.PolyData(np.asarray([point], dtype=float))
    if hasattr(cloud, "select_interior_points"):
        result = cloud.select_interior_points(polydata, check_surface=False)
    else:
        result = cloud.select_enclosed_points(polydata, tolerance=0.0, check_surface=False)
    key = "selected_points" if "selected_points" in result.point_data else "SelectedPoints"
    return bool(np.asarray(result.point_data[key], dtype=bool)[0])


# ---------------------------------------------------------------------------
# Mesh-component decomposition
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class _MeshComponent:
    face_indices: np.ndarray
    vertices: np.ndarray
    faces: np.ndarray
    center_mm: tuple[float, float, float]
    volume_mm3: float
    is_closed: bool


def _mesh_components(vertices: np.ndarray, faces: np.ndarray) -> tuple[_MeshComponent, ...]:
    groups = _face_groups(faces)
    return tuple(_mesh_component(vertices, faces, g) for g in groups)


def _face_groups(faces: np.ndarray) -> list[list[int]]:
    adjacency = _face_adjacency(faces)
    seen: set[int] = set()
    return [_walk(start, adjacency, seen) for start in range(len(faces)) if start not in seen]


def _face_adjacency(faces: np.ndarray) -> list[set[int]]:
    edge_map = _edge_to_faces(faces)
    adj: list[set[int]] = [set() for _ in range(len(faces))]
    for owners in edge_map.values():
        for a in owners:
            adj[a].update(b for b in owners if b != a)
    return adj


def _edge_to_faces(faces: np.ndarray) -> dict[tuple[int, int], list[int]]:
    out: dict[tuple[int, int], list[int]] = {}
    for fi, face in enumerate(faces):
        for e in (_ekey(face[0], face[1]), _ekey(face[1], face[2]), _ekey(face[2], face[0])):
            out.setdefault(e, []).append(fi)
    return out


def _ekey(a: int, b: int) -> tuple[int, int]:
    a, b = int(a), int(b)
    return (min(a, b), max(a, b))


def _walk(start: int, adj: list[set[int]], seen: set[int]) -> list[int]:
    stack = [start]
    seen.add(start)
    group: list[int] = []
    while stack:
        cur = stack.pop()
        group.append(cur)
        for nb in adj[cur]:
            if nb not in seen:
                seen.add(nb)
                stack.append(nb)
    return group


def _mesh_component(vertices: np.ndarray, faces: np.ndarray, group: list[int]) -> _MeshComponent:
    fi = np.asarray(group, dtype=np.int64)
    local_v, local_f = _local_mesh(vertices, faces[fi])
    return _MeshComponent(
        fi,
        local_v,
        local_f,
        _center(local_v),
        _signed_volume(local_v, local_f),
        _is_closed(faces[fi]),
    )


def _local_mesh(vertices: np.ndarray, faces: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    unique, inverse = np.unique(faces.ravel(), return_inverse=True)
    return vertices[unique], inverse.reshape(faces.shape)


def _center(vertices: np.ndarray) -> tuple[float, float, float]:
    c = np.mean(vertices, axis=0)
    return tuple(float(v) for v in c)


def _signed_volume(vertices: np.ndarray, faces: np.ndarray) -> float:
    t = vertices[faces]
    vols = np.einsum("ij,ij->i", t[:, 0], np.cross(t[:, 1], t[:, 2])) / 6.0
    return float(np.sum(vols))


def _is_closed(faces: np.ndarray) -> bool:
    return all(len(v) == 2 for v in _edge_to_faces(faces).values())


def _outer_component(components: tuple[_MeshComponent, ...]) -> _MeshComponent:
    return max(components, key=lambda c: abs(c.volume_mm3))


# ---------------------------------------------------------------------------
# Output helpers
# ---------------------------------------------------------------------------

def _trap_cavity(c: _MeshComponent) -> TrapCavity:
    return TrapCavity(int(len(c.faces)), abs(c.volume_mm3), c.center_mm)


def _overlay_mesh(voids: tuple[_MeshComponent, ...]) -> TrapOverlayMesh | None:
    if not voids:
        return None
    vparts: list[np.ndarray] = []
    fparts: list[np.ndarray] = []
    offset = 0
    for c in voids:
        vparts.append(c.vertices)
        fparts.append(c.faces + offset)
        offset += len(c.vertices)
    return TrapOverlayMesh(np.vstack(vparts), np.vstack(fparts))


def _polydata(vertices: np.ndarray, faces: np.ndarray, pv):
    pad = np.full((len(faces), 1), 3, dtype=np.int64)
    return pv.PolyData(vertices, np.hstack((pad, faces)).ravel()).triangulate()
