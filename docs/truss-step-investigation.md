# Truss STEP investigation

## Confirmed input failure

The supplied report has 653,328 vertices and 1,309,292 faces. It identifies
3,484 faces with coincident coordinates and 2 with distinct collinear points.
These are zero-area faces in the stored mesh, not float32 norm underflow.
The correction and regression matrix are independent of one saved model.

## Reproduction and implemented correction

Normal generation, 4 mm cuboid, 2 mm cell, 30% density, 0.4 mm mesh,
Solid/Phase A, without modifiers:

| Structure | Original zero-area faces | After generation cleanup |
| --- | ---: | ---: |
| BCC | 166 | 0 |
| Cubic | 66 | 0 |
| Octet Truss | 102 | 0 |

`tests/test_generated_mesh_cleanup.py` reproduces these through generate_model,
compares cleanup enabled/disabled, verifies unchanged bounds, and checks surface
area and signed volume with relative tolerance 1e-12. This is not a guarantee
of manifoldness or CAD validity.

The shared generation cleanup removes only exact zero-cross-product faces.
When cleanup is needed, it merges exactly equal coordinates and compacts unused
vertices without moving any retained coordinates. It does not use proximity
welding, area thresholds, or removal of nonzero duplicate faces.
Solid, partitioned, open TPMS, and native/NumPy streamed stitching paths share it.
Imported meshes still pass through strict STEP validation without this repair.

Float64 triangle arithmetic is shared by generation and STEP diagnostics.
The conventional export-array path no longer forcibly downcasts stored double
coordinates. This is not a conversion of every generation/Rust/GPU path to double.
Existing generated models must be regenerated to benefit from extraction cleanup.

## Precision and repair experiments

- Installed VTK Flying Edges produced float32 point arrays from both float32
  and float64 scalar input. Its documentation explicitly permits degenerate
  output: https://vtk.org/doc/nightly/html/classvtkFlyingEdges3D.html
- Requesting double output from VTK ContourFilter still produced float point
  arrays for image input in the installed runtime. Casting these arrays to
  double afterward did not restore lost coordinate precision.
- Lewiner marching cubes with allow_degenerate=False did not eliminate all
  downstream topology problems in the tested models. It was not adopted.
- Proximity stitching could alter connectivity. Global tolerance welding was
  not added to conventional meshes.

## Shared CAD topology

Zero-area cleanup alone was insufficient: separate triangle face construction
and tolerance-based sewing also failed on valid, closed meshes. The final
implementation constructs shared indexed CAD vertices and edges directly and
supplies each triangle's plane explicitly to BRepBuilderAPI_MakeFace. Connected
components are processed separately and the existing nested-shell assembly
retains cavities. The generic MakeShapeOnMesh converter was also tested, but it
silently omitted two nonzero thin triangles in a dense FCC regression; the
explicit plane construction preserves them.

Coordinates are centered and temporarily scaled by 1e6 during CAD construction
to avoid the kernel's absolute tolerances erasing short triangle edges. The
inverse transform restores physical size and placement before export. This does
not move, snap, or simplify input points in physical coordinates.

STEP validation now welds only exactly equal vertices rather than relying on
trimesh's default decimal rounding. Optional coplanar optimization is accepted
only if the resulting solid is valid and its area, volume and bounds agree with
the unoptimized solid. Exported files are then reopened and validated.

The normal Cubic, BCC and Octet Truss cases which failed with sewing have now
completed actual STEP write/readback with the indexed implementation.
The regression matrix also covers FCC, Diamond Truss, cavities, different
resolutions, thin solids, translated coordinates, cancellation and destination
preservation.

Final focused verification: 87 tests passed. Ten production-model STEP
round-trips cover Cubic, BCC, Octet Truss and Diamond Truss in 2 mm cuboids,
and FCC in a 4 mm cuboid, each at 0.4 and 0.2 mm mesh spacing, with a 2 mm cell
and 30% density. Exported area, signed solid volume and bounds are compared
with the source mesh; nested shells are counted separately from solids.

## Deliberate limits

A separate experiment used absolute 1e-6 mm point merging and removed all
coincident duplicate triangles. All three then built CAD solids, but Cubic's
surface area changed by about 1.46939 square mm. That repair was rejected and
is not part of production code.

Non-manifold inputs (including a tested coarse FCC model) are rejected before
CAD construction with edge counts and coordinates. They are not reported as
successful solid exports or repaired by silently dropping nonzero geometry.
A 1e-9 mm thick test solid builds valid CAD geometry, but STEP readback in the
installed kernel loses one third of its volume. Integral checks now use relative
tolerance without a fixed absolute allowance that could swallow the entire
small volume. This lossy exchange is rejected without overwriting the destination.
The 1e-6 mm thin-solid exchange passes.

The user's 1.3-million-triangle model has not been used for a full export timing
or memory benchmark. Existing in-memory models must be regenerated for the
production cleanup to take effect.
