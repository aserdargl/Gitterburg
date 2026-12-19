"""Coarse quad layout: one projected bilinear chart per quad, adaptively split in parameter space.

A quad's chart is ``project(bilinear(corners)(s, t))``. Its edges are projections of straight
segments, so they are smooth curves shared exactly by both neighbours; splitting a chart's
parameter square keeps those curves, so adaptive refinement never creates geometric gaps.
"""

import numpy as np

from tools.tpms_equation_step_fitting import fit_block

FOLD_SAMPLES = 17
JUMP_FRACTION = 0.5


def chart_grid(field, corners, size, window=(0.0, 1.0, 0.0, 1.0)):
    """Projected samples of one quad chart over a parameter sub-window (s0, s1, t0, t1)."""
    s0, s1, t0, t1 = window
    s = np.linspace(s0, s1, size)[:, None, None]
    t = np.linspace(t0, t1, size)[None, :, None]
    c00, c10, c11, c01 = corners
    bilinear = (1 - s) * (1 - t) * c00 + s * (1 - t) * c10 + s * t * c11 + (1 - s) * t * c01
    return bilinear, field.project(bilinear)


def chart_problems(field, vertices, quads, size=FOLD_SAMPLES):
    """Count charts that fold, jump to another sheet, or degenerate."""
    folded = jumped = 0
    for quad in quads:
        corners = vertices[quad]
        bilinear, grid = chart_grid(field, corners, size)
        scale = max(np.linalg.norm(corners[2] - corners[0]), np.linalg.norm(corners[3] - corners[1]))
        if np.linalg.norm(grid - bilinear, axis=-1).max() > JUMP_FRACTION * scale:
            jumped += 1
            continue
        normals = np.cross(np.diff(grid, axis=0)[:, :-1], np.diff(grid, axis=1)[:-1, :])
        orientation = np.einsum("ijk,ijk->ij", normals, field.gradient(grid[:-1, :-1]))
        if not (np.all(orientation > 0) or np.all(orientation < 0)):
            folded += 1
    return dict(folded_charts=folded, jumped_charts=jumped)


def fit_chart(field, corners, tolerance, samples, max_poles, depth=0, max_depth=3, window=(0.0, 1.0, 0.0, 1.0)):
    """Fit a chart; split its parameter window 2x2 while it needs too many poles."""
    _, grid = chart_grid(field, corners, samples, window)
    surface, error = fit_block(field, grid, tolerance)
    poles = surface.NbUPoles() * surface.NbVPoles()
    if (error <= tolerance and poles <= max_poles) or depth >= max_depth:
        return [(surface, error)]
    s0, s1, t0, t1 = window
    sm, tm = (s0 + s1) / 2, (t0 + t1) / 2
    parts = []
    for sub in ((s0, sm, t0, tm), (sm, s1, t0, tm), (s0, sm, tm, t1), (sm, s1, tm, t1)):
        parts.extend(fit_chart(field, corners, tolerance, samples, max_poles, depth + 1, max_depth, sub))
    return parts
