# Gyroid constrained-PIA experiment

Run `.venv\Scripts\python.exe -m tools.run_gyroid_cpia_experiment`.
Outputs are written under `artifacts/gyroid_cpia_experiment`.

This is a clean-room experiment derived from the method described in
arXiv:2405.07946. It does not copy TPMS2STEP source code or bundled sample
data. Two adjoining analytic graph patches of the Gyroid zero level are fitted
with float64 tensor-product cubic B-splines. The baseline fits each patch with
classical PIA. The constrained variant projects the three control rows next to
the shared boundary onto exact C0, C1, and C2 constraints after every PIA step.

Both variants are written as two-face STEP models and read back with Open
CASCADE. The report measures the implicit-equation residual, independently
sampled approximation error, STEP readback distance, and C0/C1/C2 seam
mismatch.

This experiment is not a reproduction of the paper's complete Gyroid
fundamental-patch atlas. It produces an open two-patch surface, not a thickened
or closed solid, and does not establish the paper's global `2 epsilon` bound.

