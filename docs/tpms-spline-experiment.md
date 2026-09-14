# Schwarz P spline STEP experiment

Run `.venv\Scripts\python.exe -m tools.run_tpms_spline_experiment`.
Outputs are under `artifacts/tpms_spline_experiment`: quad OBJ networks,
spline and faceted STEP files, and measured `report.json`.

This is a deliberately limited open patch of the repository's nodal
`S. Primitive` equation, `cos(X) + cos(Y) + cos(Z) = 0`, at zero level.
The nominal cell period is 2 mm; the patch spans only about 0.223 mm in
each horizontal direction. Analytic regular sampling supplies the quads.
This does not quadrangulate an existing generated triangle mesh, reproduce
nTop's proprietary conversion algorithm, or reconstruct an exact minimal surface.

The CAD kernel interpolates the grid as a cubic C2 B-spline surface.
Both representations are actually written to STEP and read back through
the existing validity, face-count, area and bounding-box checks.
An independent 30 by 30 analytic grid is projected onto both the fitted
surface and the reimported spline surface. These are sampled one-way
distances, not a global or bidirectional error certificate.

Measured results on 2026-09-14:

| Grid | Faceted faces | Spline faces | Faceted bytes | Spline bytes | Maximum readback sampled distance (mm) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 7 by 7 | 72 | 1 | 160401 | 14442 | 1.428e-6 |
| 11 by 11 | 200 | 1 | 442313 | 23400 | 2.030e-5 |
| 17 by 17 | 512 | 1 | 1160793 | 41894 | 2.272e-7 |

All cases pass the experiment's 0.001 mm sampled-error threshold.
The nonmonotonic sampled errors show why each fit must be measured rather
than assuming that increasing the grid always improves accuracy.
The faceted reference joins analytic nodes with planar triangles; its
surface area is not exactly the spline's area. No equivalence is claimed.

There are zero solids. The spline is an open surface, so neither volume
preservation nor closed-body validity has been demonstrated. Next work
requires a patch network covering an entire cell, compatible boundary curves,
sewing, chosen morphology/thickness and domain caps, followed by closed-solid
and independent geometric-error validation. General generated-model export
remains unchanged until that work succeeds.

Focused regression: `tests/test_tpms_spline_experiment.py`, two tests passed.

