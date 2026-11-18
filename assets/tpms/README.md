# Schoen signed-distance fields

The fields were sampled from the full cubic unit cells of Ken Brakke's
[Batwing genus 25](https://kenbrakke.com/evolver/examples/periodic/batwing.html)
and [Manta genus 19](https://kenbrakke.com/evolver/examples/periodic/periodic.html)
Surface Evolver models (`batwingadj.fe` and `mantaadj.fe`).

In Surface Evolver 2.70, run `gogo`, set the full-cell transform with
`transform_expr "efjdbcb"` (Batwing) or `transform_expr "hfebdbdbd"` (Manta),
then run `detorus` and export with `off.cmd`. Translate the exported cell
center `(0, 0, 1)` to the origin and divide coordinates by two. Orient the
triangles consistently, then sample the signed triangle distance (VTK
`vtkImplicitPolyDataDistance`) on the 65-point grid from 0 to 0.5 along
each axis, retaining the wedge with grid indices `i >= j >= k`. Choose
the sign so the distance at the origin is negative.

The NPZ stores one signed int16 array per surface, in C-order over the
retained samples. Distances are in unit-cell lengths scaled by 100,000
and rounded to the nearest integer. The runtime restores the octant via
cubic symmetry and evaluates the periodic field by trilinear interpolation.
