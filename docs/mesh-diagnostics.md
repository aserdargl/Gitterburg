# Surface mesh and STEP diagnostics

Full generation now records request values in `logs/generation_performance.jsonl`.
The session ID links these settings to `before_z_origin` and `after_z_origin`
reports in `logs/mesh_diagnostics`. Preview generation skips these mesh reports.
Chunked models are inspected per chunk without forcing consolidation; open chunk
boundaries are expected and do not establish that the assembled product is open.

Generation and STEP export use the same report writer. Reports contain array
shapes, dtypes, exact-array SHA-256 fingerprints, zero-area face IDs, boundary edge
counts, non-manifold edge counts, and example coordinates. Identical fingerprints
identify identical stored arrays, not merely geometrically equivalent meshes.
STEP success/failure records share an operation ID with the input report and
remain available after the temporary worker directory is removed.

Problematic or open meshes retain an exact NPZ snapshot, deduplicated by the
fingerprint. Snapshots are capped at 256 MiB of uncompressed input arrays; larger
inputs retain a report with an explicit omission notice. Open surfaces may be
intentional. These checks do not certify absence of self-intersections or valid
CAD Boolean operations. Logging failures do not abort generation or export.
Reports and distinct snapshots accumulate locally and are excluded from Git.

Restart the application from this checkout and regenerate an existing model to
use the correction. Already stored float32 geometry cannot recover lost digits.

## Reproduced correction

The measurements below document historical runs, including the retired tetrahedral preview path.

On 2026-09-14, Normal BCC and Gyroid, 4 mm cuboid, 2 mm cell, 30% density,
0.4 mm mesh, Solid/Phase A, both had zero degenerate triangles immediately after
generation. The previous float32 Z-centering operation introduced 8 and 6
zero-area faces respectively. Performing the translation in float64 preserves
the stored coordinates and introduces none in these cases. Both native welding
adapters now defer double inputs to the existing NumPy fallback so subsequent
chunk materialization cannot silently downcast them again.

The centered Gyroid completed a real STEP write/readback (one solid, no open
components) and adaptive tetra generation (3058 cells, target size 1.2 mm).
The full generation Result path also passed. All tetra volumes were positive
and their sum (17.67327570677468 mm^3) matched the closed surface volume.
The minimum cell volume was about 4.16e-16 mm^3: generation success is not an
FEM element-quality acceptance test, and very small elements remain present.
The BCC example already had five non-manifold edges before centering; this
separate topology defect is reported and has not been repaired by this change.
The user's original million-triangle model remains unverified until captured.

## Follow-up on the captured BCC model

The 18:50-18:51 local runs captured Normal BCC, 10 mm cuboid, 2 mm cell,
30% density, requested spacing 1/15 mm, centered Z. STEP and tetra inputs had
identical array fingerprints: zero degenerate faces, six boundary edges and
twelve non-manifold edges. These defects already existed before centering.

Replaying the recorded settings isolated the extraction failure: Flying Edges
produced 3148 exact zero-area faces. Removing them and welding equal coordinates
left the six boundary and twelve non-manifold edges. Recontouring the same
scalar image through a structured point set with double output produced
1307846 triangles with zero degenerate faces, zero boundary edges and zero
non-manifold edges. Merely casting existing image-contour output to double
does not perform this correction.

The shared solid extractor now retains its existing fast output when cleanup
preserves paired edges. If cleanup removes faces and leaves unpaired edges,
it reextracts from the scalar image using the precise contour path. This applies
to conventional, slab and partition extraction. It does not fill holes in
imported geometry or alter the dedicated open TPMS surface extractor. Restricting
the fallback preserves previously passing STEP inputs: switching every mesh to
the precise route exposed kernel failures on some coarse models.

On the captured large model, absolute volume changed from 301.83153445910176 to
301.8315254078079 mm^3 and area from 1921.9595254711367 to 1921.9594370369982 mm^2.
Maximum bidirectional nearest-vertex distance was 1.1471072402184617e-6 mm;
this is not a triangle-surface Hausdorff measurement. The production extractor
and Z-origin path reproduce the experimental corrected arrays exactly.

Adaptive tetra generation completed in 111.51 seconds with 2492260 cells.
All cell volumes were positive and their sum matched 301.8315254078079 mm^3.
Minimum scaled Jacobian was 1.93e-13; 56555 cells were below 0.01. Therefore
topology recovery is verified, but FEM element-quality acceptance is not.
The coarse 4 mm BCC / 0.4 mm spacing example still triggers TetGen's
self-intersection rejection after recontouring; no geometry is silently dropped
to bypass that rejection.

Evidence is under `artifacts/topology_investigation`: original settings, scalar
field, raw and cleaned extraction arrays, tetra mesh and quality measurements.
Earlier statements above describe the preceding centering-only correction.

## Large STEP exchange outcome

The corrected million-triangle BCC reached STEP writing: the candidate is
3363756154 bytes with 1301644 ADVANCED_FACE records and one solid/shell record.
These text counts are not validity evidence. The normal readback was explicitly
stopped during automatic shape healing for a controlled diagnostic comparison;
this was an agent interruption, not a spontaneous worker failure.

Disabling reader repair after loading the file completed the diagnostic readback
in 618.42 seconds, but BRepCheck reported invalid geometry. Its area was
1923.0582903328034 mm^2 and volume 301.8002097569732 mm^3, also different from the
source. This experimental policy caused five smaller truss roundtrips to fail
validity checks and was removed. Production keeps normal reader repair and all
existing roundtrip checks. No validation tolerances were relaxed.

The candidate remains `candidate_bcc_unverified.step`; it is not an accepted
export. Full-scale STEP exchange, downstream Boolean operations, and FEM element
quality remain unresolved. The extraction correction establishes a closed mesh
and successful tetra generation, not those separate acceptance criteria.
`raw_readback_result.json`, `step_text_counts.json`, and `step_run_status.json`
retain the diagnostic evidence. No experimental worker is left running.
