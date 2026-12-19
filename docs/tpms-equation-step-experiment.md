# General TPMS equation-to-STEP experiment

Run `.venv\Scripts\python.exe -m tools.run_tpms_equation_step_experiment`
(options: `--structures` (names or ASCII slugs), `--cells N N N`, `--resolutions`, `--samples`, `--level`,
`--fit approximate|interpolate` (default approximate), `--tag`).
Outputs (STEP files, `report_*.json`) go to
`D:/Temp_Test/Gitterburg_test/temp_test/test_x/gitterburg_x/tpms_equation_step_x`.
No production export routing or UI is modified.

## Method

No triangle mesh is converted. Every point comes from the TPMS equation in `core.libraries.TPMS_FUNCTIONS`.

1. A surface-nets grid over the box (plus a two-cell margin) gives a quad layout;
   every quad corner is Newton-projected onto `f = level`, then relaxed and re-projected.
2. Each quad is sampled bilinearly (7x7 or 9x9) and every sample is projected onto the equation.
   Edge rows are computed once from the lower vertex id so neighbouring patches share them.
3. Each grid becomes one clamped cubic B-spline surface: either exact interpolation (`--fit interpolate`)
   or the fewest-pole least-squares fit (chord-length parameters) whose sample residual and dense
   equation distance both stay within 0.00025 mm (`--fit approximate`). Patches are sewn into one interface
   (sewing tolerance 1e-5 mm for interpolation, 1e-3 mm for approximation).
4. The cuboid sample box is split by the interface (`BRepAlgoAPI_Splitter`);
   each piece is classified by the equation sign at interior points; the `f < level` phase is kept.
5. STEP is written and read back; validity, topology, area and volume are compared.

Pass criteria: manifold quad layout, sampled spline-to-equation distance <= 0.001 mm,
valid split with no unclassified piece, solid volume within 0.3 % of box volume of a
240^3 midpoint-grid reference, and STEP readback with identical topology and area/volume within 2e-5 relative.
Resolutions are tried in order (8, 12, 16, 24 quads per cell by default) until one passes.

## Measured results, 2026-12-10: exact interpolation (one 10 mm cell, level 0 unless noted)

| Structure | Result | Quads/cell | Max dev. (mm) | Volume error / box | B-spline faces | STEP MB | Time (s) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Gyroid | pass | 8 | 4.7e-5 | 6.7e-9 | 402 | 5.7 | 19 |
| S. Primitive | pass | 8 | 6.8e-5 | 3.5e-6 | 300 | 4.1 | 15 |
| S. Diamond | pass | 8 | 8.7e-5 | 1.0e-9 | 480 | 7.0 | 22 |
| S. Diamond Surface | pass | 8 | 4.8e-5 | 1.1e-4 | 534 | 9.2 | 27 |
| IWP | pass | 8 | 7.8e-4 | 2.4e-5 | 366 | 5.5 | 18 |
| KP Minimal | pass | 12 | 7.4e-5 | 2.8e-9 | 810 | 11.0 | 42 |
| Lonsdaleite | pass | 12 | 1.9e-5 | 3.5e-5 | 714 | 9.0 | 34 |
| Manta (genus 19) | pass | 12 | 1.3e-4 | 2.0e-8 | 1260 | 17.3 | 58 |
| Tubular G | pass (2 bodies) | 12 | 5.3e-5 | 4.7e-9 | 825 | 10.8 | 39 |
| Tubular P | pass | 12 | 2.4e-4 | 1.3e-8 | 612 | 7.8 | 30 |
| Batwing (genus 25) | pass | 16 | 3.5e-4 | 2.5e-9 | 1974 | 25.1 | 96 |
| FRD | pass | 16 | 3.0e-4 | 4.8e-5 | 1878 | 23.9 | 90 |
| Fischer Koch S | pass | 16 | 5.8e-5 | 1.7e-6 | 2349 | 30.3 | 106 |
| Neovius | pass | 16 | 4.8e-5 | 8.1e-9 | 1410 | 18.0 | 71 |
| Schwarz CLP | pass | 16 | 1.4e-4 | 1.5e-5 | 1434 | 18.5 | 66 |
| Split P | pass | 24 | 3.7e-5 | 6.6e-5 | 4893 | 61.2 | 231 |
| C(I2-Y**) (PNS) | pass | 24 | 2.0e-5 | 8.2e-5 | 5583 | 69.6 | 270 |
| Octo | pass at level 0.1 | 24 | 7.2e-5 | 9.8e-5 | 2898 | 35.2 | 142 |
| Schwarz H | pass at level 0.1 | 8 | 6.6e-4 | 4.3e-5 | 312 | 4.6 | 15 |
| PMY | pass, 9x9 samples | 32 | 9.4e-6 | 8.3e-5 | 8595 | 141.2 | 574 |
| Lidinoid | pass (3 bodies), 9x9 | 32 | 3.3e-5 | 2.3e-4 | 9990 | 163.3 | 694 |
| Fischer Koch Y | pass (2 bodies), 9x9 | 48 | 3.9e-6 | 3.4e-4 | 20700 | 339.3 | 1416 |

Every listed STEP file read back valid with unchanged solid/face counts and area change below 1e-12.
Fischer Koch Y first failed only the readback volume check, which compared two different
OCCT volume integrators. With like-for-like comparison the recheck passed: volume change 2.1e-13.

## Findings and limits

- Octo and Schwarz H have true singular points on the zero level
  (Octo at (pi/2, pi/2, pi/2), Schwarz H at (pi, pi, pi): f = 0 and grad f = 0).
  Their zero-level surfaces touch themselves; no spline layout can fix that.
  At a shifted level (0.1) both pass. Production must use a non-singular level.
- PMY, Lidinoid and Fischer Koch Y have narrow necks (small |grad f| near f = 0)
  and need 32-48 quads per cell. For Fischer Koch Y and PMY the split pieces' volumes add up to
  slightly more than the box (by 0.016 % and 0.003 %), so their booleans are less clean than the others.
- File size is the main practical limit (see the size reduction section below).
  Repeated cells multiply it.
- Only Solid morphology, one level, one cuboid cell, phase `f < level` are covered.
  Sheet morphology, density-calibrated levels, repeated cells and other boundaries are not yet tested.
- Patches are C0 (shared boundary curves). Tangent continuity across patches is not enforced or certified.
- Deviation is the first-order estimate |f| / |grad f| on 13x13 samples per patch, not a global Hausdorff bound.

## Size reduction, 2026-12-11

Points (CARTESIAN_POINT) were 75 % of the Gyroid file; reducing control points is what shrinks STEP.

**Merging quads into larger patches did not work with this quad layout.** Greedy rectangular
blocks of up to 6x6 quads needed more poles than single quads (Gyroid: 24,000 vs 13,000 at
0.00025 mm), because block sides follow kinked quad-edge chains. Heavier mesh smoothing did not help.
Removing T-junctions so smoothed sides could be shared split every block back to a single quad:
surface-nets layouts have too many irregular vertices. Large patches need a different, more regular
quad layout (for example field-aligned or symmetry-based); that is future work. The merge code was removed.

**Fewest-pole least squares per quad works.** All 22 structures pass with `--fit approximate`:

| Structure | Quads/cell | Poles | STEP MB | Interpolated MB | Ratio | Time (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Gyroid | 8 | 13,062 | 3.3 | 5.7 | 0.58 | 9 |
| S. Primitive | 8 | 9,246 | 2.3 | 4.1 | 0.56 | 6 |
| S. Diamond | 8 | 21,531 | 4.5 | 7.0 | 0.65 | 10 |
| S. Diamond Surface | 8 | 19,380 | 6.0 | 9.2 | 0.65 | 12 |
| IWP | 8 | 17,130 | 3.9 | 5.5 | 0.69 | 9 |
| KP Minimal | 12 | 22,086 | 5.9 | 11.0 | 0.54 | 17 |
| Lonsdaleite | 12 | 14,331 | 4.5 | 9.0 | 0.50 | 15 |
| Manta (genus 19) | 12 | 35,442 | 9.6 | 17.3 | 0.56 | 29 |
| Tubular G | 8 | 15,915 | 3.6 | 10.8 (r12) | 0.33 | 10 |
| Tubular P | 8 | 9,420 | 2.3 | 7.8 (r12) | 0.29 | 6 |
| Batwing (genus 25) | 16 | 47,280 | 13.8 | 25.1 | 0.55 | 42 |
| FRD | 16 | 47,616 | 12.9 | 23.9 | 0.54 | 39 |
| Fischer Koch S | 16 | 51,657 | 16.7 | 30.3 | 0.55 | 44 |
| Neovius | 16 | 29,124 | 10.3 | 18.0 | 0.57 | 49 |
| Schwarz CLP | 16 | 30,360 | 10.0 | 18.5 | 0.54 | 28 |
| Split P | 16 | 52,599 | 16.0 | 61.2 (r24) | 0.26 | 50 |
| C(I2-Y**) (PNS) | 24 | 105,657 | 38.5 | 69.6 | 0.55 | 111 |
| Octo (level 0.1) | 24 | 51,702 | 17.7 | 35.2 | 0.50 | 50 |
| Schwarz H (level 0.1) | 8 | 9,813 | 2.7 | 4.6 | 0.59 | 7 |
| PMY (9x9) | 32 | 153,204 | 54.8 | 141.2 | 0.39 | 137 |
| Lidinoid (9x9) | 48 | 374,184 | 131.6 | 163.3 (r32) | 0.81 | 542 |
| Fischer Koch Y (9x9) | 32 | 172,521 | 62.7 | 339.3 (r48) | 0.18 | 172 |

Maximum sampled equation distance is 0.00025 mm for most structures (0.00058 mm worst, Split P);
volume error at most 2.3e-4 of the box (Lidinoid). Typical files are 45 % smaller and about twice
as fast; structures that now pass at a coarser grid gain more. Lidinoid at 32 quads/cell failed only the readback
check (2.5e-5 relative area/volume change against the 2e-5 limit) and passed at 48.
Readback changes of 1e-7 to 2e-5 come from the 1e-3 mm sewing tolerance in OCCT integrals;
topology and validity are always unchanged. Fischer Koch Y's split pieces now add up to the
box volume within 0.0005 %.
