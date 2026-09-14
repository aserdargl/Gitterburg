"""Independent analytic sampling and reference metrics for the full-cell experiment."""

import numpy as np
from OCP.BRep import BRep_Tool
from OCP.Geom import Geom_BSplineSurface
from OCP.TopAbs import TopAbs_FACE
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS

from tools.tpms_cell_experiment_atlas import patch_grid


def evaluate_grid(surface, size):
    """Evaluate a uniform independent parameter grid over the surface bounds."""
    u0, u1, v0, v1 = surface.Bounds()
    return np.asarray([[surface.Value(float(u), float(v)).Coord()
                        for v in np.linspace(v0, v1, size)] for u in np.linspace(u0, u1, size)])


def sampled_errors(surfaces, descriptors, size):
    """Measure paired analytic-to-CAD distances, upper bounds on closest distances."""
    return np.concatenate([np.linalg.norm(evaluate_grid(surface, size) - patch_grid(index, reflection, size),
                                         axis=-1).ravel()
                           for surface, (index, reflection) in zip(surfaces, descriptors)])


def restored_surfaces(shape, originals):
    """Match reimported spline faces by their unique parameter-centre positions."""
    explorer, surfaces = TopExp_Explorer(shape, TopAbs_FACE), []
    while explorer.More():
        surface = BRep_Tool.Surface_s(TopoDS.Face_s(explorer.Current()))
        if isinstance(surface, Geom_BSplineSurface):
            surfaces.append(surface)
        explorer.Next()
    if len(surfaces) != len(originals):
        raise RuntimeError("STEP did not retain every spline patch")
    centers = np.asarray([surface.Value(.5, .5).Coord() for surface in surfaces])
    indices = [int(np.argmin(np.linalg.norm(centers - surface.Value(.5, .5).Coord(), axis=1))) for surface in originals]
    if len(set(indices)) != len(originals):
        raise RuntimeError("Reimported patch correspondence is ambiguous")
    return tuple(surfaces[index] for index in indices)


def analytic_surface_area(descriptors, size):
    """Estimate curved interface area using a separate dense analytic triangulation."""
    area = 0.
    for index, reflection in descriptors:
        grid = patch_grid(index, reflection, size)
        a, b, c, d = grid[:-1, :-1], grid[1:, :-1], grid[1:, 1:], grid[:-1, 1:]
        area += np.linalg.norm(np.cross(b - a, c - a), axis=-1).sum() / 2
        area += np.linalg.norm(np.cross(c - a, d - a), axis=-1).sum() / 2
    return float(area)

