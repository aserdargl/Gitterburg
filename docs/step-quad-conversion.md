# Shared bounded quad STEP conversion

The production mesh STEP kernel now attempts bounded triangle pairing for all
mesh inputs. Desktop mesh/STEP output and browser STEP attachments both use the
same isolated worker and kernel. Exact imported CAD and native analytic primitives
continue to use their original CAD geometry. No UI layout or generator is changed.

## Geometry and acceptance

Neighbouring triangles may replace their common diagonal with a four-sided
bilinear B-spline surface. The four outer edges and vertices are unchanged;
explicit parameter curves attach those edges to each curved CAD face. Triangle
and quad construction share one indexed-edge helper and one reversible coordinate
normalization path. This avoids separate proximity-based sewing behaviour.

A candidate requires neighbouring face normals within 10 degrees and a strictly
convex projection onto its best-fit plane. Both the original two-triangle graph
and the bilinear graph cover that same projected polygon. Their heights are convex
combinations of corner heights, so their separation at any common projected point
is bounded by the range of those heights. This is the conservative per-patch
source-mesh distance envelope; the default limit is 0.001 mm.

Every source triangle is either paired once or retained. The planner cannot drop
nonzero geometry or fill holes. Invalid and non-manifold input fails the existing
mesh gate. Construction is centered and temporarily scaled before physical
coordinates are restored. Closed-component area and volume remain within the
existing 1e-5 relative integral limits; open surfaces must pass source area checks.
Physical bounds retain the existing tolerance checks. A component which cannot
pass these checks uses its original triangle CAD representation.

The complete file is actually reopened and CAD/topology/area/volume/bounds checked.
If a curved export fails exchange, original faceted geometry is retried. The
isolated parent process commits only a checked result and preserves existing
destinations on failure or cancellation. Completion reports the representation
actually committed: `native`, `spline` (possibly mixed with planar triangles), or
`faceted`, plus curved counts, retained source triangle counts and fallback reasons.
Counts describe conversion input faces and may differ from final coplanar CAD counts.

## Verification on 2026-09-14

The 46-case generated-model matrix covers all 19 catalogued TPMS structures in
Solid and Sheet at 30 percent density, four repeated-cell Solid examples, and
four Sheet examples at 15 or 70 percent density. Base settings: 2 mm cuboid,
2 mm cell, requested 0.4 mm mesh spacing; repeated cubes are 4 mm per side.
Models are produced through the application's actual `generate_model` path.
The matrix calls the shared CAD kernel directly; separate tests exercise the
real isolated worker, including progress, cancellation and atomic destinations.

After retrying failed exchanges with the final fallback path, 39 of 46 cases
pass actual STEP write/readback. Every TPMS structure has at least one successful
case, but this does not establish success for every morphology or parameter.
Detailed outcomes, face counts, representations and precise errors are stored
in `artifacts/step_quad_matrix/report.json`.

Remaining failures at the stated coarse settings:

| Structure | Morphology | Failure |
| --- | --- | --- |
| Gyroid | Sheet | Non-manifold source edges |
| S. Primitive | Solid | Original STEP readback invalid |
| Neovius | Sheet | Original STEP readback changed area |
| IWP | Sheet | Original STEP readback changed area |
| Split P | Solid | Original STEP readback invalid |
| Tubular P | Solid | Original STEP readback changed area |
| Schwarz CLP | Solid | Original STEP readback invalid |

S. Primitive Sheet at 70 percent density now passes via original faceted exchange
after the attempted spline exchange failed. The error cases are not converted
into successful solids by deleting faces or arbitrary filling.

Run the matrix using `python -m tools.run_step_quad_matrix`; refresh only failures
using `python -m tools.run_step_quad_matrix --retry-failed`.
Generated failing experiments may leave unchecked diagnostic STEP files in the
artifact directory because this runner calls the kernel directly. Only files
marked successful in the JSON report are verified outputs.

Verification also includes 43 passing existing STEP/truss/prototype regressions,
35 passing focused production/worker/source tests after exchange fallback was
added, and passing Ruff checks for all changed Python modules. The focused quad
tests additionally cover independent point distances, sharp folds, concave charts,
closed-solid volume, open surfaces, worker integration, and explicit construction
and exchange fallback. These runs overlap and are not a full-suite result.

## Limits

This generic triangle-pair method is different from the analytical S. Primitive
48-patch atlas prototype. That atlas's single-cell accuracy and file-size result
must not be generalized to this conversion. Bilinear patches are locally curved,
not a globally smooth NURBS reconstruction, and no G1 seam certificate is claimed.
Some inputs retain all triangles. Large models still need timing/memory benchmarks.
The envelope measures conversion from the committed mesh, not approximation error
relative to the original implicit equation. Exchange uses integral checks rather
than a global pointwise geometric certificate. Minimum wall thickness, arbitrary
CAD booleans and every parameter combination remain unverified.

