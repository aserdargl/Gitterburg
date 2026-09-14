# STEP geometry export

Use **Output > STEP** for the current committed product. The shared mesh
export remains available under **Output > Surface**.

- Unmodified imported STEP/IGES geometry retains its original CAD faces.
- Box, cylinder and sphere primitives use analytic CAD geometry.
- Generated TPMS, truss, porous, fusion and edited triangle-based products
  share bounded quad conversion. Suitable adjacent triangles become
  bilinear B-spline patches; sharp, concave or out-of-tolerance pairs retain
  their triangles. The mesh-distance envelope is at most 0.001 mm per patch.
  Source area, closed-component volume and bounds must still pass the existing
  strict validation limits. Unsuitable or CAD-invalid components use the
  original faceted path. A failed spline STEP exchange retries the original
  faceted geometry before reporting failure. Coplanar closed-body faces are merged
  on the original faceted path.
- Open components are exported as surfaces rather than given arbitrary
  thickness. Closed components become solids; mixed products retain both.
- Enclosed, oppositely oriented shells are interpreted as void boundaries.
  Same-orientation nested bodies remain separate solids.
- Texture exports use the committed edited mesh, not the original generator
  mesh or an unapplied texture preview.

Native geometry is associated with a fingerprint of its mesh. Editing that
mesh invalidates native reuse and selects faceted export. Imported CAD is
captured when loaded; export does not reread a possibly changed source file.

The isolated export worker reopens the STEP file and checks CAD validity,
solid/face counts, surface area, volume and bounding extents before atomically
replacing the destination. STEP may wrap standalone faces in shells. Invalid
input or cancellation preserves an existing destination. Completion reports
the actual native/spline/faceted representation, topology, accepted curved-patch
counts, conservative source-mesh distance envelope and component fallback reasons.

## Limits

This implementation does not reconstruct a globally smooth compact NURBS network
from a general implicit body. Bilinear quad patches preserve straight outer edges
and are only position-continuous across neighbours; G1 tangent continuity is not
guaranteed. Triangle pairing reduces local face counts but is not a full quad
remesher or nTop's proprietary surface reconstruction. Source mesh discretization
error is not included in the 0.001 mm conversion envelope. Large curved meshes
can still produce large, slow STEP files. Integral exchange checks are not a
pointwise STEP-readback, minimum-wall,
self-intersection or downstream CAD boolean-operation certificate. Invalid
geometry is reported rather than silently filled or discarded.

Focused regression coverage is in `tests/test_step_geometry_export.py`,
`tests/test_step_export_process.py` and `tests/test_geometry_export_source.py`.
Quad coverage is in `tests/test_step_quad_conversion.py`; the generated TPMS
matrix and remaining failure cases are documented in `docs/step-quad-conversion.md`.

