"""Resolve selected source entities onto the optimization grid without box expansion."""
from __future__ import annotations

from collections import defaultdict
from numbers import Integral

import numpy as np
import pyvista as pv
from scipy.spatial import cKDTree

from services.result import Result
from services.import_geometry_constants import IMPORTED_CAD_FACE_ID_ARRAY
from services.surface_interaction_constants import SURFACE_FEATURE_ANGLE_DEGREES
from services.topology_models import LINE_SELECTION, POINT_SELECTION, SURFACE_SELECTION, TopologyRegion

GRID_SELECTION_RADIUS_FACTOR = np.sqrt(3.0) / 2.0


def selection_geometry(source, region: TopologyRegion) -> Result:
    """Return the exact selected point/edge/triangle geometry or a validation error."""
    if region.selection == POINT_SELECTION:
        if not _valid_indices(region.point_ids, source.n_points):
            return Result.fail("Select at least one valid source point.")
        return Result.ok(pv.PolyData(np.asarray(source.points)[list(region.point_ids)]))
    faces = np.asarray(source.regular_faces)
    if region.selection == SURFACE_SELECTION:
        if not _valid_indices(region.face_ids, len(faces)):
            return Result.fail("Select at least one valid source surface.")
        return Result.ok(_primitive_mesh(source.points, faces[list(region.face_ids)], 3))
    if region.selection == LINE_SELECTION:
        if not region.edges or any(len(edge) != 2 or not _valid_indices(edge, source.n_points) or edge[0] == edge[1] for edge in region.edges):
            return Result.fail("Select at least one valid source edge.")
        valid_edges = {tuple(edge) for edge in _triangle_edges(faces)}
        if any(tuple(sorted(edge)) not in valid_edges for edge in region.edges):
            return Result.fail("A selected line is not an edge of the source model.")
        return Result.ok(_primitive_mesh(source.points, np.asarray(region.edges), 2))
    return Result.fail("Unknown topology selection method.")


def selected_grid_mask(query, geometry, selection: str, spacing: float) -> np.ndarray:
    """Map points to single nearest grid nodes; map lines/faces by geometric distance."""
    mask = np.zeros(len(query), dtype=bool)
    if not len(query):
        return mask
    radius = spacing * GRID_SELECTION_RADIUS_FACTOR + 1e-9
    if selection == POINT_SELECTION:
        distance, indices = cKDTree(query).query(geometry.points)
        mask[np.asarray(indices)[np.asarray(distance) <= radius]] = True
    else:
        _, closest = geometry.find_closest_cell(query, return_closest_point=True)
        mask = np.linalg.norm(query - closest, axis=1) <= radius
    return mask


def selection_bounds(source, geometry) -> tuple[float, ...]:
    """Return normalized bounds for inspecting/converting a picked selection."""
    bounds = np.asarray(source.bounds).reshape(3, 2)
    selected = np.asarray(geometry.bounds).reshape(3, 2)
    lengths = np.maximum(bounds[:, 1] - bounds[:, 0], np.finfo(float).eps)
    return tuple(np.clip((selected - bounds[:, :1]) / lengths[:, None], 0, 1).ravel())


def _valid_indices(indices, count):
    return bool(len(indices)) and all(isinstance(index, Integral) and 0 <= index < count for index in indices)


def _primitive_mesh(points, primitives, size):
    used, indices = np.unique(primitives, return_inverse=True)
    cells = np.column_stack((np.full(len(primitives), size), indices.reshape(-1, size))).ravel()
    kwargs = {"faces" if size == 3 else "lines": cells}
    return pv.PolyData(np.asarray(points)[used], **kwargs)


def _triangle_edges(faces):
    edges = np.vstack((faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]))
    return np.unique(np.sort(edges, axis=1), axis=0)


def _cad_face_edges(source):
    """Include native CAD seams even when adjacent faces are coplanar."""
    faces = np.asarray(source.regular_faces)
    edges = np.sort(np.vstack((faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]])), axis=1)
    unique, inverse = np.unique(edges, axis=0, return_inverse=True)
    identifiers = np.tile(np.asarray(source.cell_data[IMPORTED_CAD_FACE_ID_ARRAY], dtype=np.int64), 3)
    minimum = np.full(len(unique), np.iinfo(np.int64).max, dtype=np.int64)
    maximum = np.full(len(unique), np.iinfo(np.int64).min, dtype=np.int64)
    np.minimum.at(minimum, inverse, identifiers)
    np.maximum.at(maximum, inverse, identifiers)
    return unique[minimum != maximum]


class TopologyPickGeometry:
    """Cache source edge chains and smooth/native surfaces for viewport picking."""

    def __init__(self, source):
        self.source = source
        self._edge_geometry = None
        self._edges = None
        self._adjacency = None
        self._surfaces = {}

    @property
    def edge_geometry(self):
        """Display feature edges, with mesh-edge fallback on smooth objects."""
        if self._edge_geometry is None:
            mesh = self.source.extract_feature_edges(feature_angle=SURFACE_FEATURE_ANGLE_DEGREES,
                boundary_edges=True, non_manifold_edges=False, feature_edges=True, manifold_edges=False)
            if mesh.n_cells:
                _, ids = cKDTree(self.source.points).query(mesh.points)
                edges = np.asarray(ids)[mesh.lines.reshape(-1, 3)[:, 1:]]
                self._edges = np.unique(np.sort(edges, axis=1), axis=0)
            else:
                self._edges = _triangle_edges(np.asarray(self.source.regular_faces))
            if IMPORTED_CAD_FACE_ID_ARRAY in self.source.cell_data:
                native_edges = _cad_face_edges(self.source)
                self._edges = native_edges if not mesh.n_cells and len(native_edges) else np.unique(np.vstack((self._edges, native_edges)), axis=0)
            self._edge_geometry = _primitive_mesh(self.source.points, self._edges, 2)
            self._adjacency = defaultdict(list)
            for edge_id, edge in enumerate(self._edges):
                for vertex in edge:
                    self._adjacency[int(vertex)].append(edge_id)
        return self._edge_geometry

    def point(self, cell_id: int, hit) -> int:
        """Snap a hit to the nearest vertex of the hit triangle."""
        ids = np.asarray(self.source.regular_faces)[cell_id]
        distances = np.linalg.norm(np.asarray(self.source.points)[ids] - hit, axis=1)
        return int(ids[np.argmin(distances)])

    def edge(self, cell_id: int) -> tuple[tuple[int, int], ...]:
        """Select one continuous feature chain without turning across a corner."""
        _ = self.edge_geometry
        if cell_id < 0 or cell_id >= len(self._edges):
            return ()
        selected, pending = {cell_id}, [cell_id]
        minimum_dot = np.cos(np.deg2rad(SURFACE_FEATURE_ANGLE_DEGREES))
        while pending:
            current = self._edges[pending.pop()]
            for vertex in current:
                adjacent = self._adjacency[int(vertex)]
                if len(adjacent) != 2:
                    continue
                for neighbor in adjacent:
                    if neighbor in selected:
                        continue
                    other = self._edges[neighbor]
                    incoming = self.source.points[vertex] - self.source.points[current[current != vertex][0]]
                    outgoing = self.source.points[other[other != vertex][0]] - self.source.points[vertex]
                    denominator = np.linalg.norm(incoming) * np.linalg.norm(outgoing)
                    if denominator > 0 and np.dot(incoming, outgoing) / denominator >= minimum_dot:
                        selected.add(neighbor)
                        pending.append(neighbor)
        return tuple(tuple(int(vertex) for vertex in self._edges[index]) for index in sorted(selected))

    def surface(self, cell_id: int) -> frozenset[int]:
        """Keep imported CAD faces intact; otherwise reuse Rust-backed surface growth."""
        if cell_id not in self._surfaces:
            if IMPORTED_CAD_FACE_ID_ARRAY in self.source.cell_data:
                identifiers = np.asarray(self.source.cell_data[IMPORTED_CAD_FACE_ID_ARRAY])
                selected = frozenset(int(index) for index in np.flatnonzero(identifiers == identifiers[cell_id]))
            else:
                from services.texture.feature_surface import select_feature_surface

                selected = frozenset(select_feature_surface(self.source, cell_id, SURFACE_FEATURE_ANGLE_DEGREES))
            for index in selected:
                self._surfaces[index] = selected
        return self._surfaces[cell_id]
