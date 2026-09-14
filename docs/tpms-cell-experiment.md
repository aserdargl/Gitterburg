# Full Schwarz P nodal cell: spline STEP experiment

Run `.venv\Scripts\python.exe -m tools.run_tpms_cell_experiment`.
The isolated runner creates `artifacts/tpms_cell_experiment/primitive_cell_solid.step`
and `report.json`. No production export routing or UI is modified.

## Construction

The equation is the repository's S. Primitive nodal approximation,
`cos(X) + cos(Y) + cos(Z) = 0`, with a 2 mm period in a 2 mm cube.
In cosine coordinates each octant's interface is a hexagon. Six four-sided
sectors per octant, reflected across all eight octants, cover the full cell.
Regular parameter grids use sine-squared grading near octant boundaries;
uniform tensor B-spline interpolation keeps shared edge curves compatible.
Each of the 48 surfaces is fitted from a 17 by 17 sample grid.

Sewing joins the 48 faces into one valid interface shell. Its six closed
boundary loops lie on the cube's exterior planes. Those six loops are capped
with planar faces. Caps are rejected if sampled boundary points are not on
a cube plane; incomplete atlases and unresolved boundary chains also fail.
The resulting solid occupies the negative-cosine-sum phase and has 54 faces.
This is a 50 percent zero-level solid phase, not a sheet of prescribed thickness.

## Measured results, 2026-09-14

- Actual STEP export and reimport: one valid solid, one shell, 54 faces,
  including 48 B-spline interface faces.
- Capped source shell: zero free edges and zero multiply used edges.
- STEP volume: 4.0000007031 cubic mm; exact nodal phase reference: 4 cubic mm.
  The reference follows from the sign-reversing half-period translation,
  which exchanges the two equal-volume phases in a complete periodic cell.
- 76,800 independent paired analytic surface samples before and after STEP:
  maximum distance about 0.0000022422 mm, below the 0.001 mm threshold.
  Paired distances are upper bounds on closest-point distances at those samples.
- Curved interface area: 9.410268264 square mm. A separate 81 by 81 analytic
  triangulation per sector estimates 9.410345613 square mm; this is a numerical
  reference, not an exact area certificate. Total CAD area also includes caps.
- STEP file: 1,924,107 bytes. Initial run: about 8.7 seconds, including validation;
  timing is a single local run, not a scaling benchmark.
- Five focused tests passed across the patch and full-cell experiments.
  Tests cover the nodal equation, full-cell bounds, closed CAD topology,
  actual STEP readback, sampled accuracy, phase volume, centre/corner membership,
  and refusal of an incomplete atlas.

## Limits and next work

This analytic atlas does not convert an arbitrary existing triangle mesh.
It is specific to S. Primitive's zero level; Gyroid, other levels, sheet
morphology and prescribed density require their own validated coverage.
It does not reconstruct an exact mathematical minimal surface or certify G1
tangent continuity between independently fitted patches, global Hausdorff
distance, minimum thickness, or downstream boolean-operation robustness.
Valid CAD topology and sampled agreement are the claims demonstrated here.

Before sharing this path with application exports, extend the experiment to
repeated cells and the requested morphology and parameters, and compare it
against the committed model. Passing one symmetric single-cell experiment
does not validate general TPMS STEP export.

