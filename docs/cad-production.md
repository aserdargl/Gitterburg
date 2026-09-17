# Native CAD production

## Implemented scope

Select **Model > CAD (B-Rep)** to require a B-Rep product for generated geometry.
Normal BCC, FCC, Octet Truss and Cubic Strut lattices with cubic unit cells use
native construction before display tessellation; STEP export retains the
original B-Rep snapshot.

- Partial cells are generated and clipped at the requested sample boundary.
- Cuboid, cylindrical and spherical boundaries use analytic CAD primitives.
- Sandwich panels extend outward on the selected X, Y or Z axis. Positive
  rounding applies contact-edge fillets and checks that original material was
  not removed. Kernel failures are reported rather than dropping the fillet.
- Boundary layers honor the selected sides, thickness and inward/outward
  direction. A layer that fills the entire interior becomes the boundary solid.
- Negative geometry complements the completed structure inside its boundary,
  using the same modifier order as mesh production.
- An unchanged imported STEP/IGES solid can act as a clipping boundary. Its
  native snapshot and display surface use the same uniform fit transformation.
- Padding and sandwich dimensions participate in the final coordinate frame,
  including Z centering, model bounds and volume statistics.

The 512 source-strut limit remains. Invalid, empty or non-volumetric kernel
results fail explicitly. These capabilities do not imply every parameter
combination will succeed, or that a multi-body result is connected.

## User tolerance and remaining TPMS work

**Model > TPMS tolerance (mm)** accepts a user-entered sampled deviation target
and passes it in the shared request as `cad_surface_tolerance_mm`. No tolerance
is assumed when the field is empty. The setting is held for the current session.

The first native TPMS route supports Normal **S. Primitive**, **Solid**, 50%
relative density, Phase A or Phase B, a cubic unit cell and a cuboid boundary.
It evaluates the analytic equation atlas directly, fits 48 compatible B-spline
patches per source cell and tessellates only after the CAD solid is complete.
Up to 27 repeated cells and partial boundary cells are accepted. Other TPMS
structures, Sheet morphology, nonzero level sets and modifiers use the same
existing mesh generator and are converted afterward into checked spline or
faceted B-Rep. The original mesh mode remains the default and is not modified.

## Universal B-Rep fallback

Every generated surface selected through **CAD (B-Rep)** first attempts native
analytic construction. If the native policy or kernel rejects that exact request,
the existing mesh producer runs unchanged and its committed triangles are converted
to a B-Rep. Compatible manifold components use the shared bounded quad/spline path.
If source topology is non-manifold, each representable triangle becomes an
independent planar B-Rep face; the result is reported as a faceted surface compound,
never as a solid or NURBS model. A nonzero triangle below OCCT's practical modeling
resolution is retained by its boundary vertices, while its count and total omitted
area are reported explicitly. The complete output must still preserve source area
and bounds within the shared validation tolerances. Empty, non-finite or wholly
degenerate source geometry fails.

The model retains a fingerprinted B-Rep snapshot. STEP export uses that snapshot
only while the displayed surface is unchanged, reopens the written file and checks
face/solid counts, area, volume and bounds. Export reports `native`, `spline` or
`faceted`; these labels must not be treated as equivalent geometric quality.

The reported tolerance is an independently sampled analytic-to-spline distance,
not a global Hausdorff certificate. STEP export retains the native B-rep and its
display triangles are not used to reconstruct CAD.

Remaining sequence:

1. Add error-bounded atlases for the other authoritative TPMS equations.
2. Support nonzero level sets and Sheet morphology with topology-change checks.
3. Add global/bidirectional deviation certification and seam-continuity checks.
4. Extend the verified surface construction to special equations, core/wall
   layers, variable cells, twist and the other generation modes.

Imported-boundary padding, preserved shell thickness and added boundary layers
are currently rejected for native imported clipping. Mesh-only imports and
modified imported displays cannot reuse an old native snapshot.

## Verification

Focused tests cover native generation and STEP exchange, all sandwich axes,
the previously rejected rounded-panel request, curved boundaries, partial
cells, negative-volume conservation, selected boundary layers, imported
clipping and stale-source rejection, centered coordinates, and shared UI
tolerance collection. UI captures cover the normal and custom-field screens
at standard and minimum sizes, plus the open production menu.
