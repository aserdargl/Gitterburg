"""Deterministic, bounded-memory bidirectional point-to-triangle checks."""

from itertools import product

import numpy as np

from services.model_mesh_parts import iter_model_mesh_parts

SURFACE_SAMPLE_COUNT = 4096
SURFACE_SAMPLE_SEED = 7381


def chunk_polydata(chunk):
    """Copy a single owned mesh chunk into VTK, including float64 coordinates."""
    import vtk
    from vtk.util.numpy_support import numpy_to_vtk

    points = vtk.vtkPoints()
    points.SetData(numpy_to_vtk(np.asarray(chunk.vertices), deep=True))
    cells = vtk.vtkCellArray()
    cells.SetData(3, numpy_to_vtk(np.asarray(chunk.faces, dtype=np.int64).ravel(),
                                deep=True, array_type=vtk.VTK_ID_TYPE))
    data = vtk.vtkPolyData()
    data.SetPoints(points)
    data.SetPolys(cells)
    return data


def surface_locator(chunk):
    import vtk

    locator = vtk.vtkStaticCellLocator()
    locator.SetDataSet(chunk_polydata(chunk))
    locator.BuildLocator()
    return locator


def closest_distance_squared(locator, point):
    import vtk

    closest = [0., 0., 0.]
    cell, sub, distance = vtk.mutable(0), vtk.mutable(0), vtk.mutable(0.)
    locator.FindClosestPoint(point, closest, cell, sub, distance)
    return float(distance)


def sample_chunk(chunk, count, rng):
    """Area-weighted barycentric samples, plus vertices for thin seam features."""
    triangles = chunk.vertices[chunk.faces]
    areas = np.linalg.norm(np.cross(triangles[:, 1] - triangles[:, 0],
                                    triangles[:, 2] - triangles[:, 0]), axis=1)
    if not len(areas) or areas.sum() <= 0:
        return np.empty((0, 3))
    selected = rng.choice(len(areas), size=count, p=areas / areas.sum())
    weights = rng.random((count, 2))
    reflected = weights.sum(axis=1) > 1
    weights[reflected] = 1 - weights[reflected]
    points = triangles[selected, 0] + (triangles[selected, 1] - triangles[selected, 0]) * weights[:, :1]
    points += (triangles[selected, 2] - triangles[selected, 0]) * weights[:, 1:]
    return np.concatenate((points, chunk.vertices[rng.choice(len(chunk.vertices), size=max(1, count // 4))]))


def sample_instances(display, count, rng):
    weights = []
    for source, positions in zip(display.sources, display.positions):
        triangles = source.vertices[source.faces]
        area = np.linalg.norm(np.cross(triangles[:, 1] - triangles[:, 0],
                                       triangles[:, 2] - triangles[:, 0]), axis=1).sum()
        weights.append(area * len(positions))
    weights = np.asarray(weights, dtype=np.float64)
    allocation = rng.multinomial(count, weights / weights.sum())
    samples = []
    for source, positions, size in zip(display.sources, display.positions, allocation):
        if size:
            points = sample_chunk(source, size, rng)
            samples.append(points + positions[rng.integers(len(positions), size=len(points))])
    return np.concatenate(samples)


def _instance_index(display):
    locators = [surface_locator(source) for source in display.sources]
    lookup = {}
    for locator, positions in zip(locators, display.positions):
        for origin in positions:
            lookup.setdefault(tuple(np.rint(origin / display.cell).astype(int)), []).append(locator)
    return lookup


def _distance_to_instances(point, display, lookup):
    base = np.floor(point / display.cell).astype(int)
    best = np.inf
    for offset in product((-1, 0, 1), repeat=3):
        index = tuple(base + offset)
        locators = lookup.get(index)
        if locators is None:
            continue
        origin = np.asarray(index) * display.cell
        # An axis-aligned lower bound avoids most expensive triangle queries.
        delta = np.maximum(np.maximum(origin - point, point - origin - display.cell) - display.spacing, 0.)
        if delta @ delta < best:
            for locator in locators:
                best = min(best, closest_distance_squared(locator, point - origin))
    return np.sqrt(best)


def measure_periodic_error(display, model, sample_count=SURFACE_SAMPLE_COUNT, cancel_check=None):
    """Sample both directions against actual triangles, one full chunk at a time.

    This is a sampled symmetric Hausdorff estimate, not a continuous proof.
    Reverse queries beyond one grid spacing may remain infinite: these reject
    the display conservatively without loading the complete export mesh.
    """
    from services.model_service_fields import _raise_if_cancelled

    rng = np.random.default_rng(SURFACE_SAMPLE_SEED)
    candidate = sample_instances(display, sample_count, rng)
    reverse = np.full(len(candidate), np.inf)
    lookup = _instance_index(display)
    forward, forward_weights, worst_forward = [], [], (0., None)
    chunks = getattr(model, "mesh_chunks", ())
    per_chunk = max(8, sample_count // max(1, len(chunks)))
    for chunk in iter_model_mesh_parts(model):
        _raise_if_cancelled(cancel_check)
        samples = sample_chunk(chunk, per_chunk, rng)
        distances = [_distance_to_instances(point, display, lookup) for point in samples]
        if len(distances) and max(distances) > worst_forward[0]:
            worst_forward = (max(distances), samples[np.argmax(distances)].tolist())
        forward.extend(distances)
        # Weight mean by triangle area rather than by partition count.
        triangles = chunk.vertices[chunk.faces]
        area = np.linalg.norm(np.cross(triangles[:, 1] - triangles[:, 0],
                                       triangles[:, 2] - triangles[:, 0]), axis=1).sum()
        forward_weights.extend([area / max(1, len(samples))] * len(samples))
        lower = chunk.vertices.min(axis=0) - display.reference_spacing
        upper = chunk.vertices.max(axis=0) + display.reference_spacing
        selected = np.flatnonzero(np.all((candidate >= lower) & (candidate <= upper), axis=1))
        locator = surface_locator(chunk)
        for index in selected:
            reverse[index] = min(reverse[index], np.sqrt(closest_distance_squared(locator, candidate[index])))
    maximum = max(max(forward, default=np.inf), float(reverse.max()))
    mean = (float(np.average(forward, weights=forward_weights)) + float(reverse.mean())) / 2
    return dict(hausdorff_mm=float(maximum), mean_mm=mean,
                hausdorff_grid_fraction=float(maximum / display.reference_spacing),
                mean_grid_fraction=mean / display.reference_spacing,
                forward_samples=len(forward), reverse_samples=len(reverse),
                worst_forward=worst_forward, worst_reverse=(float(reverse.max()), candidate[np.argmax(reverse)].tolist()),
                accepted=bool(maximum <= display.reference_spacing))
