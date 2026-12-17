# Re-Entrant and TPMS Morph

Build the current gitterburg_accel Rust extension and enable Rust acceleration.
In Morph, choose Re-Entrant for Material 1 and a TPMS for Material 2.
Use Fixed blend at 0% for the truss, 100% for the sheet, or a value between
them for a uniform hybrid. Graded transition varies the same weight along
the selected axis using the existing smootherstep curve.

## Geometry

Vertical struts of length H form staggered columns on a square grid.
Inclined struts of length L descend at angle A from horizontal along X and Y.
The horizontal pitch is a = L cos(A) and the drop is s = L sin(A).
Use 0 < A < 90 degrees and H > 2s. The rectangular repeat dimensions are
2a, 2a, 2(H-s). The origin is the midpoint of a vertical strut.
The default 25 degrees, L = 5 mm and H = 8 mm give approximately
9.0631 x 9.0631 x 11.7738 mm. The truss dimensions are independent of the
TPMS unit-cell size.

Select independent XYZ periods to override the second material's cell size.
In Normal mode each angle is 2 pi (coordinate / period + phase percent / 100).
The additional phase modulation in other modes uses the shared cell size.
Fixed shifts and modulation apply to the TPMS in hybrid mode.

## Field and thickness

For a fixed wall thickness t and strut diameter d, the solid is F <= 0.

    R = nearest distance to a periodic strut segment - d/2
    S = abs(T) / max(norm(physical gradient of T), epsilon) - t/2
    F = (1 - weight) R + weight S

The gradient includes the axis frequencies and any spatial phase derivative.
S is a first-order approximation in mm. A 50% blend gives equal field weights.
Volume fraction depends on geometry and phase.

With density matching enabled, the entered diameter is the diameter for a
1 mm reference wall. The mesh-volume solver scales both dimensions together.
The cached field divides the weighted center distances by the weighted
diameter-to-thickness ratio so the same zero set can be extracted at each trial.
Disable density matching to keep the entered diameter and wall thickness.

Hybrid generation preserves disconnected parts. Check the component count,
repeat with finer mesh spacing and inspect narrow connections before using
a mesh for simulation or printing. Geometry alone does not establish a
negative Poisson ratio.
